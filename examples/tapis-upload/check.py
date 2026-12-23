#!/usr/bin/env python3
"""Check the Tapis upload example through authenticated MCP and a loopback provider."""

import argparse
import asyncio
from collections import deque
from contextlib import asynccontextmanager
from email import policy as mail_policy
from email.parser import BytesParser
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

import yaml

EXAMPLE = Path(__file__).resolve().parent
ROOT = EXAMPLE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from package_pack import check, namespace_dir, package
from qualify_packs import test_signer
from qualify_runtime import ToolFailure, mcp_call, mcp_request

TOOL = "io.flexserv.example.tapis_upload.reports.upload_via_tapis"
PACKS = (EXAMPLE / "pack", ROOT / "packs/tapis")
ROUTE = "/v3/files/ops/demo-system/tutorial-uploads"
KEYWORD = "333"
EXISTING_LINES = ("[FlexServ] 333 first", "[FlexServ] 333 café")
STEPS = ("generate_source", "grep_markdown", "number_lines", "save", "stream", "upload")
DENIED = 2001
OUT_OF_SCOPE = 2003
NOT_FOUND = 1002
PROCESS_FAILED = 4002


class TapisFixture(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        encoded_headers = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
        message = BytesParser(policy=mail_policy.default).parsebytes(encoded_headers + body)
        parts = [
            (part.get_param("name", header="Content-Disposition"), part.get_filename(),
             part.get_payload(decode=True))
            for part in message.iter_parts()
        ]
        self.server.requests.append((self.path, self.headers.get("X-Tapis-Token"), parts))
        status = 403 if parts and parts[0][1] == "rejected.txt" else 200
        reply = json.dumps({"status": "error" if status == 403 else "success"}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *_):
        pass


def site_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FCS_", "FLEXSERV_", "MCP_"))
           and k != "PACK_TO_LOAD"}
    env.update(FLEXSERV_SITE_ID="Local", FLEXSERV_SYSTEM_ID="MacOS" if sys.platform == "darwin" else "Linux",
               SLURM_JOB_PARTITION="local")
    return env


def write_site(site, source, origin, languages=("bash", "python"), public_key=None):
    document = yaml.safe_load((EXAMPLE / "site/Local_site.yaml").read_text())
    config = document["site"]
    config["resources"]["sets"]["@upload_source"]["value"] = [str(source / "**")]
    config["policies"]["bashkit"]["languages"] = list(languages)
    if public_key:
        approvals = config["pack_trust"]
        approvals["trusted_publishers"]["FlexServ tutorial"]["ed25519"] = public_key
        inventory = PACKS[0] / namespace_dir(PACKS[0]) / "pack.yaml"
        approvals["approved_packs"][0]["sha256"] = hashlib.sha256(inventory.read_bytes()).hexdigest()
    else:
        # Loopback serves only the explicitly supplied unsigned source trees.
        config["pack_trust"] = {}
    if origin:
        connections = config["connections"]["connections"]
        tapis = connections["tapis"]
        tapis.update(base_url=origin, allow=[origin + ROUTE],
                     allow_private=["127.0.0.1/32"], allow_insecure_loopback_credentials=True)
        tapis["delegation"]["scopes"] = [origin + ROUTE]
        # Another connection captures the incoming header so the Tapis
        # connection must enforce its own vault-only decision.
        connections["capture_fixture"] = {
            **tapis,
            "delegation": {**tapis["delegation"], "allow-passthrough": True},
        }
    site.write_text(yaml.safe_dump(document, sort_keys=False))


@asynccontextmanager
async def serve(fcs, site, output):
    token = secrets.token_urlsafe(32)
    identities = output / "identities.json"
    identities.write_text(json.dumps([{
        "principal": "tapis-upload-reader", "token_env": "UPLOAD_FIXTURE_TOKEN", "vault_write": True,
    }]))
    identities.chmod(0o600)
    env = site_env()
    env.update(UPLOAD_FIXTURE_TOKEN=token, SCRATCH=str(output), OUTPUT_LOG_ROOT=str(output / "logs"))
    packs = [arg for pack in PACKS for arg in ("--pack", str(pack))]
    process = await asyncio.create_subprocess_exec(
        str(fcs), "serve", "--allow-unsigned", "--site", str(site), "--identities", str(identities),
        "--bind", "127.0.0.1:0", "--job-dir", str(output), "--network-state", str(output / "network"),
        *packs, cwd=output, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    notes = deque(maxlen=25)
    drain = None
    try:
        while line := await asyncio.wait_for(process.stderr.readline(), timeout=25):
            line = line.decode(errors="replace").strip().replace(token, "<redacted>")
            notes.append(line)
            if line.startswith("MCP endpoint: "):
                address = urlsplit(line.removeprefix("MCP endpoint: ")).netloc
                drain = asyncio.create_task(process.stderr.read())
                break
        else:
            raise RuntimeError("FCS exited before announcing its MCP endpoint")
        yield address, token
    except Exception:
        print("\n".join(notes), file=sys.stderr)
        raise
    finally:
        if process.returncode is None:
            process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=15)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            raise
        finally:
            if drain:
                await drain


def refused(call, arguments, *codes):
    try:
        call(TOOL, arguments)
    except ToolFailure as error:
        assert error.code in codes, str(error)
    else:
        raise AssertionError(f"Workflow accepted arguments that should return one of {codes}")


def numbered_report(lines):
    return "".join(f"{number}\t{line}\n" for number, line in enumerate(lines, 1)).encode()


def verify(address, bearer, fixture, source, output, outside):
    vault_token, inbound_token = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    headers = {"X-Tapis-Token": inbound_token}
    arguments = {"keyword": KEYWORD, "mount_at": "/source", "source_dir": str(source),
                 "system_id": "demo-system",
                 "tapis_path": "tutorial-uploads/matches.txt"}

    def call(tool, args):
        return mcp_call(address, bearer, tool, args, extra_headers=headers)

    def params(output_name, **overrides):
        return {**arguments, "output_file": str(output / output_name), **overrides}

    refused(call, params("missing-vault.txt"), DENIED, NOT_FOUND)
    assert not fixture.requests
    call("io.flexserv.base.fcs.vault.put", {"key": "tapis.access_token", "value": vault_token})
    hostname = call("io.flexserv.base.host.info", {})["hostname"]
    generated_lines = [f"{hostname}: {str(digit) * 15}" for digit in range(1, 6)]
    generated_matches = [line for line in generated_lines if KEYWORD in line]
    expected = numbered_report([*EXISTING_LINES, *generated_matches])
    previous_sources = set(output.rglob("hostname.md"))
    result = mcp_request(address, bearer, "tools/call", {
        "name": TOOL, "arguments": params("matches.txt"),
    }, extra_headers=headers)
    assert not result.get("isError"), result
    report = result["structuredContent"]
    assert report["success"], report
    new_sources = set(output.rglob("hostname.md")) - previous_sources
    assert len(new_sources) == 1, new_sources
    generated, = new_sources
    assert generated.read_bytes() == ("\n".join(generated_lines) + "\n").encode()
    events = [event for event in report["trace"]
              if event.get("kind") == "step" and event.get("tool") == TOOL]
    assert [(event["step_id"], event["phase"]) for event in events] == [
        (step, phase) for step in STEPS for phase in ("step_start", "step_end")
    ], events
    assert all(event["success"] for event in events if event["phase"] == "step_end"), events
    event_text = json.dumps(events)
    assert all(value not in event_text for value in (str(generated), generated_lines[2],
                                                     vault_token, inbound_token)), events
    receipt = report["output"]
    assert receipt == {
        "tapis_path": arguments["tapis_path"], "bytes": len(expected),
        "sha256": hashlib.sha256(expected).hexdigest(),
        "http_ok": True, "http_status": 200, "tapis_status": "success",
    }, receipt
    assert (output / "matches.txt").read_bytes() == expected
    assert fixture.requests == [(ROUTE, vault_token, [("file", "matches.txt", expected)])]

    refused(call, params("no-match.txt", keyword="no matching lines"), PROCESS_FAILED)
    assert not (output / "no-match.txt").exists()
    refused(call, params("wrong-mount.txt", mount_at="/elsewhere"), DENIED, OUT_OF_SCOPE)
    refused(call, params("wrong-source.txt", source_dir=str(outside)), OUT_OF_SCOPE)
    refused(call, params("wrong-output.txt", output_file=str(outside / "escape.txt")), OUT_OF_SCOPE)
    assert not (outside / "escape.txt").exists()
    refused(call, params("wrong-remote.txt", system_id="other-system"), DENIED, OUT_OF_SCOPE)
    refused(call, params("wrong-directory.txt", tapis_path="somewhere-else/file.txt"),
            DENIED, OUT_OF_SCOPE)
    assert len(fixture.requests) == 1
    # The literal keyword only matches the existing Markdown.
    rejected = call(TOOL, params("rejected.txt", keyword="[FlexServ]",
                                 tapis_path="tutorial-uploads/rejected.txt"))
    assert rejected["http_ok"] is False and rejected["http_status"] == 403, rejected
    assert rejected["tapis_status"] == "error", rejected
    existing_only = numbered_report(EXISTING_LINES)
    assert fixture.requests[-1] == (ROUTE, vault_token, [("file", "rejected.txt", existing_only)])
    assert (output / "rejected.txt").read_bytes() == existing_only


async def qualify(fcs, base, fixture):
    allowed = base / "markdown"
    source = allowed / "chosen"
    output = base / "output"
    outside = base / "outside"
    source.mkdir(parents=True)
    outside.mkdir()
    output.mkdir()
    (source / "agenda.md").write_text(EXISTING_LINES[0] + "\nwrong line\n", encoding="utf-8")
    (source / "notes.md").write_text(EXISTING_LINES[1] + "\n", encoding="utf-8")
    (source / "private.txt").write_text("[FlexServ] 333 excluded text\n")
    (source / "linked.md").symlink_to("private.txt")
    (source / "nested").mkdir()
    (source / "nested/excluded.md").write_text("[FlexServ] 333 nested file\n")
    (allowed / "unselected.md").write_text("[FlexServ] 333 wrong directory\n")

    live = base / "Local_site.yaml"
    key, public = test_signer()
    archive = package(PACKS[0], base / "tapis-upload.zip", key)
    write_site(live, allowed, origin=None, public_key=public)
    for example in (PACKS[0], archive):
        subprocess.run([str(fcs), "pack", "lint", str(example), str(PACKS[1]), "--site", str(live)], check=True, stdout=subprocess.DEVNULL, timeout=30,
                       env={**site_env(), "FLEXSERV_JOB_DIR": str(output)})
    origin = f"http://127.0.0.1:{fixture.server_port}"
    site = base / "fixture-site.yaml"
    write_site(site, allowed, origin)
    async with serve(fcs, site, output) as (address, bearer):
        await asyncio.to_thread(verify, address, bearer, fixture, source, output, outside)
    shell_site = base / "shell-site.yaml"
    write_site(shell_site, allowed, origin, languages=("bash",))
    async with serve(fcs, shell_site, output) as (address, bearer):
        await asyncio.to_thread(
            mcp_call, address, bearer, "io.flexserv.base.fcs.vault.put",
            {"key": "tapis.access_token", "value": secrets.token_urlsafe(24)},
        )
        await asyncio.to_thread(
            refused, lambda name, args: mcp_call(address, bearer, name, args),
            {"keyword": "[FlexServ]", "mount_at": "/source", "source_dir": str(source),
             "output_file": str(output / "shell-only.txt"),
             "system_id": "demo-system", "tapis_path": "tutorial-uploads/matches.txt"},
            DENIED, OUT_OF_SCOPE,
        )
    assert not (output / "shell-only.txt").exists()
    assert len(fixture.requests) == 2


def main(fcs):
    check(PACKS[0])
    with TemporaryDirectory(prefix="fcs-tapis-upload-") as directory, \
            ThreadingHTTPServer(("127.0.0.1", 0), TapisFixture) as fixture:
        fixture.requests = []
        thread = Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            asyncio.run(qualify(fcs.resolve(), Path(directory).resolve(), fixture))
        finally:
            fixture.shutdown()
            thread.join()
    print("Tapis upload tutorial passed authenticated MCP and multipart qualification")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fcs", type=Path, required=True)
    main(parser.parse_args().fcs)
