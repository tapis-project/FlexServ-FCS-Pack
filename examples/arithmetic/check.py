#!/usr/bin/env python3
"""Package and run the arithmetic tutorials against a real FCS MCP server."""

import argparse
from collections import deque
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from queue import Empty, Queue
import secrets
from shutil import copytree, which
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlsplit

import yaml

from provider import LoopbackServer

TUTORIAL = Path(__file__).resolve().parent
sys.path.insert(0, str(TUTORIAL.parents[1] / "scripts"))
from package_pack import check, namespace_dir, package, refresh
from qualify_packs import test_signer
from qualify_runtime import ToolFailure, check_shipped_skills, mcp_call

SUM = "io.flexserv.tutorial.sum."
ARITHMETIC = "io.flexserv.example.composite.arithmetic."
JOB_POLICY = TUTORIAL / "site/job-policy.yaml"
OPERANDS = {"a": 2, "b": 3, "c": 10, "d": 4, "e": 2}
DENIED = 2001


def write_site(site, port, isolation, approval):
    site.mkdir()
    config = yaml.safe_load((TUTORIAL / "site/site_config.yaml").read_text())
    program = which("bc")
    if program is None:
        raise ValueError("Install the host bc program before running the tutorial")
    config["sets"]["@programs"]["value"]["bc"] = str(Path(program).resolve(strict=True))
    policy = yaml.safe_load((TUTORIAL / "site/policy.yaml").read_text())
    operator = policy["profiles"]["operator"]
    if isolation == "bwrap":
        bwrap = operator["exec"]["bc"]["sandbox"]["bwrap"]
        bwrap["symlinks"] = {str(path): str(path.resolve()) for name in ("/lib", "/lib64")
                             if (path := Path(name)).is_symlink()}
    else:
        operator.pop("files")
        config["sets"].pop("@system_ro")
        operator["exec"]["bc"]["sandbox"] = {"backend": "basic"}
    connections = (TUTORIAL / "site/connections.yaml").read_text().replace(":8765", f":{port}")
    (site / "connections.yaml").write_text(connections)
    for name, content in (("site_config.yaml", config), ("policy.yaml", policy)):
        (site / name).write_text(yaml.safe_dump(content, sort_keys=False))
    approved_site = site.parent / "approved-site"
    approved_site.mkdir()
    for name in ("connections.yaml", "site_config.yaml", "policy.yaml"):
        (approved_site / name).write_bytes((site / name).read_bytes())
    (approved_site / "packs.yaml").write_text(yaml.safe_dump(approval, sort_keys=False))
    return approved_site


def sign_archives(roots, output):
    key, public = test_signer()
    approval = yaml.safe_load((TUTORIAL / "site/packs.yaml").read_text())
    approval["trusted_publishers"]["FlexServ tutorial"]["ed25519"] = public
    entries = {entry["id"]: entry for entry in approval["packs"]}
    archives = []
    for root in roots:
        manifest = check(root)
        entry = entries[manifest["id"]]
        inventory = root / namespace_dir(root) / "pack.yaml"
        assert entry["publisher"] == manifest["publisher"]
        assert entry["version"] == manifest["version"]
        entry["sha256"] = hashlib.sha256(inventory.read_bytes()).hexdigest()
        archives.append(package(root, output / (root.name + ".zip"), key))
    return archives, approval


def lint(fcs, packs, site, unsigned):
    args = [str(fcs), "pack", "lint", *map(str, packs), "--site", str(site)]
    if unsigned:
        args.append("--allow-unsigned")
    return json.loads(subprocess.check_output(args, text=True, timeout=30))


@contextmanager
def serve(fcs, packs, site, directory, unsigned, job_policy=None):
    directory.mkdir()
    token = secrets.token_urlsafe(32)
    ids = directory / "identities.json"
    with ids.open("x") as stream:
        ids.chmod(0o600)
        json.dump([{"principal": "arithmetic-reader", "token_env": "ARITHMETIC_TOKEN"}], stream)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FCS_", "FLEXSERV_", "MCP_"))}
    env.update(ARITHMETIC_TOKEN=token, SCRATCH=str(directory), OUTPUT_LOG_ROOT=str(directory / "logs"))
    args = [str(fcs), "serve", "--site", str(site), "--identities", str(ids),
            "--bind", "127.0.0.1:0", "--job-dir", str(directory),
            "--network-state", str(directory / "network")]
    for pack in packs:
        args.extend(("--pack", str(pack)))
    if unsigned:
        args.append("--allow-unsigned")
    if job_policy:
        args.extend(("--policy", str(job_policy)))
    with subprocess.Popen(args, env=env, cwd=directory, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as server:
        endpoint = Queue(maxsize=1)
        diagnostics = deque(maxlen=20)

        def read_stderr():
            ready = False
            for line in server.stderr:
                diagnostics.append(line.strip().replace(token, "<redacted>"))
                if not ready and line.startswith("MCP endpoint: "):
                    endpoint.put_nowait(urlsplit(line.partition(": ")[2].strip()).netloc)
                    ready = True
            if not ready:
                endpoint.put_nowait(None)

        reader = Thread(target=read_stderr, daemon=True)
        reader.start()
        try:
            try:
                address = endpoint.get(timeout=20)
            except Empty as exc:
                raise RuntimeError("FCS did not announce its MCP endpoint within 20 seconds") from exc
            if not address:
                raise RuntimeError("FCS exited before announcing its MCP endpoint")
            yield address, token
        except Exception:
            print("\n".join(diagnostics), file=sys.stderr)
            raise
        finally:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                raise
            finally:
                reader.join(timeout=1)


def wait_for_task(call, handle):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        state = call("io.flexserv.base.task.status", {"handle": handle})
        if state["done"]:
            return call("io.flexserv.base.task.result", {"handle": handle})["report"]
        sleep(0.025)
    raise TimeoutError("Arithmetic task did not complete")


def verify_cancellation(call, provider):
    provider.square_requested.clear()
    provider.resume_square.clear()
    try:
        handle = call(ARITHMETIC + "workflows.expression", OPERANDS)["handle"]
        assert provider.square_requested.wait(timeout=5), "The background call never reached square"
        result = call("io.flexserv.base.task.cancel", {"handle": handle})
        assert result["workflow_id"] == handle["id"]
    finally:
        provider.resume_square.set()
    report = wait_for_task(call, handle)
    assert not report["success"] and report["error"].startswith("Workflow cancelled"), report


def verify_trace(trace, parent):
    def sequence(tool, phase):
        return next(event["sequence"] for event in trace
                    if event.get("tool") == ARITHMETIC + tool and event.get("phase") == phase)

    pair = ("ops.add", "ops.subtract")
    assert max(sequence(tool, "enter") for tool in pair) < min(sequence(tool, "exit") for tool in pair)
    dependencies = (*pair, parent)
    for name in ("native.multiply", "ops.divide", "ops.square"):
        assert max(sequence(tool, "exit") for tool in dependencies) < sequence(name, "enter")
        dependencies = (name,)


def verify_mcp(address, token, restricted, provider):
    def call(name, params):
        return mcp_call(address, token, name, params)

    def task(name, params):
        accepted = call(ARITHMETIC + "workflows." + name, params)
        handle = accepted["handle"]
        assert handle["rank"] == 0 and handle["id"]
        report = wait_for_task(call, handle)
        assert report["success"], report
        return report

    for leaf in ("add_script", "add_bc", "add_mathjs", "add_remote"):
        assert call(SUM + leaf, {"a": 10, "b": 20}) == {"value": 30}
    for name in ("sum_all", "sum_parallel"):
        assert call(SUM + name, {"a": 10, "b": 20}) == {
            "total": 120, "parts": dict.fromkeys(("script", "bc", "mathjs", "remote"), 30)}
    for name in ("workflows.expression_steps", "rust.expression_native"):
        assert call(ARITHMETIC + name, OPERANDS) == {"value": 225}
    assert task("expression", OPERANDS)["output"] == {"value": 225}
    mixed = task("expression_mixed", OPERANDS)
    assert mixed["output"] == {"value": 225}
    verify_trace(mixed["trace"], "workflows.add_and_subtract")
    inputs = {"items": [OPERANDS, dict(OPERANDS, a=1)]}
    assert task("batch", inputs)["output"]["results"] == [{"value": 225}, {"value": 144}]
    parallel = task("parallel_batch", inputs)["output"]["results"]
    assert [result["value"] for result in parallel] == [{"value": 225}, {"value": 144}]
    assert task("iterate", dict(OPERANDS, iterations=2))["output"] == {
        "value": 467856, "results": [{"value": 225}, {"value": 467856}]}
    verify_cancellation(call, provider)
    name = ARITHMETIC + "ops.square_template"
    if restricted:
        try:
            call(name, {"value": 15})
        except ToolFailure as error:
            if error.code != DENIED:
                raise
        else:
            raise AssertionError("The job policy did not deny the template instance")
    else:
        assert call(name, {"value": 15}) == {"value": 225}
    check_shipped_skills(address, token, TUTORIAL / "composition")


def verify_skill_scope(fcs, root, invalid, site):
    copytree(root, invalid)
    workflow = invalid / namespace_dir(invalid) / ".skills/arithmetic/workflow.yaml"
    text = workflow.read_text()
    assert "call: workflows.expression_steps@2" in text
    workflow.write_text(text.replace("call: workflows.expression_steps@2", "call: io.flexserv.base.task.status@2"))
    refresh(invalid)
    args = [str(fcs), "pack", "lint", str(invalid), "--site", str(site), "--allow-unsigned"]
    result = subprocess.run(args, text=True, capture_output=True, timeout=30)
    assert result.returncode and "scope" in (result.stdout + result.stderr).lower(), (
        result.stdout + result.stderr)


def main(fcs, isolation):
    roots = [TUTORIAL / name for name in ("four-additions", "composition")]
    with TemporaryDirectory(prefix="fcs-arithmetic-tutorial-") as temp:
        base = Path(temp)
        archives, approval = sign_archives(roots, base)
        with LoopbackServer() as provider:
            tcp = Thread(target=provider.serve_forever, daemon=True)
            tcp.start()
            try:
                site = base / "site"
                approved = write_site(site, provider.server_port, isolation, approval)
                for source, signed in zip(roots, archives):
                    lint(fcs, [source], site, True)
                    lint(fcs, [signed], approved, False)
                lint(fcs, roots, site, True)
                lint(fcs, archives, approved, False)
                verify_skill_scope(fcs, roots[1], base / "invalid", site)
                with serve(fcs, roots, site, base / "source-run", True) as endpoint:
                    verify_mcp(*endpoint, restricted=False, provider=provider)
                print("Source roots passed live arithmetic, trace and skill checks")
                with serve(fcs, archives, approved, base / "archive-run", False, JOB_POLICY) as endpoint:
                    verify_mcp(*endpoint, restricted=True, provider=provider)
                print("Signed ZIPs passed live arithmetic, trace, skill and job policy checks")
            finally:
                provider.shutdown()
                tcp.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fcs", type=Path, required=True, help="FCS built with arithmetic-tutorials")
    parser.add_argument("--isolation", choices=("basic", "bwrap"), required=True)
    options = parser.parse_args()
    main(options.fcs.resolve(strict=True), options.isolation)
