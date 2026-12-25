#!/usr/bin/env python3
"""Call released tools through FCS over loopback, using fixture Hub data and the packaged recipe index."""

import argparse
import asyncio
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import threading
from urllib.parse import urlsplit

import yaml

SOURCE = Path(__file__).resolve().parents[1]
NAMESPACE = "io.flexserv.backend.vllm."
MODEL_NAMESPACE = "io.flexserv.model."
PROMOTE = MODEL_NAMESPACE + "pools.promote"
MODEL = "meta-llama/Llama-3.1-8B-Instruct"
COMMIT = "a" * 40
FILE = json.dumps({"architectures":["LlamaForCausalLM"], "max_position_embeddings":131072,
                   "hidden_size":128, "num_attention_heads":4, "num_hidden_layers":1}).encode()
HEADER = json.dumps({"model.layers.0.test.weight": {"dtype": "F16", "shape": [2],
                     "data_offsets": [0, 4]}}).encode()
WEIGHTS = len(HEADER).to_bytes(8, "little") + HEADER + bytes(4)
CONTENTS = {"config.json": FILE, "model.safetensors": WEIGHTS}
FILES = [{"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
         for name, data in CONTENTS.items()]


class Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/models/"):
            siblings = [{"rfilename": item["path"], "size": item["size"],
                         "lfs": {"sha256": item["sha256"], "size": item["size"]}}
                        for item in FILES]
            body = json.dumps({"sha": COMMIT, "siblings": siblings}).encode()
        elif path in {f"/{MODEL}/resolve/{COMMIT}/{name}" for name in CONTENTS}:
            data = CONTENTS[path.rsplit("/", 1)[1]]
            raw = self.headers.get("Range")
            if raw:
                start, end = map(int, raw.removeprefix("bytes=").split("-"))
                if start < 0 or end >= len(data) or start > end:
                    self.send_error(416)
                    return
                body = data[start:end + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = data
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class ToolFailure(Exception):
    def __init__(self, tool, error):
        self.code = error.get("code")
        super().__init__(f"{tool} returned {self.code} {error.get('name', '')} {error.get('message', '')}")


def mcp_request(address, bearer, method, params, *, extra_headers=None):
    """Send an authenticated MCP request to the fixture's loopback endpoint."""
    parsed = urlsplit("http://" + address)
    if parsed.hostname != "127.0.0.1" or parsed.port is None:
        raise ValueError("fixture server must listen on loopback")
    version = "2026-07-28"
    meta = {"io.modelcontextprotocol/protocolVersion":version,
            "io.modelcontextprotocol/clientInfo":{"name":"pack-qualification","version":"1"},
            "io.modelcontextprotocol/clientCapabilities":{}}
    request = {"jsonrpc":"2.0","id":1,"method":method,"params":{**params, "_meta":meta}}
    headers = {"authorization":"Bearer " + bearer, "content-type":"application/json",
               "accept":"application/json, text/event-stream", "mcp-method":method, "mcp-protocol-version":version}
    if method == "tools/call":
        headers["mcp-name"] = params["name"]
    elif method == "resources/read":
        headers["mcp-name"] = params["uri"]
    if extra_headers:
        headers.update(extra_headers)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=30)
    try:
        conn.request("POST", "/mcp", body=json.dumps(request).encode(), headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Unexpected fixture transport status {response.status}")
        if response.getheader("Content-Type","").split(";")[0] == "text/event-stream":
            data = []
            for raw in response:
                line = raw.decode().rstrip("\r\n")
                if line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif not line and data:
                    message = json.loads("\n".join(data))
                    if message.get("id") == request["id"]:
                        break
                    data.clear()
            else:
                raise ValueError("Missing MCP response")
        else:
            message = json.load(response)
        if "error" in message:
            raise ToolFailure(params.get("name", method), message["error"])
        return message["result"]
    finally:
        conn.close()


def mcp_call(address, bearer, name, arguments, *, extra_headers=None):
    result = mcp_request(address, bearer, "tools/call", {"name":name, "arguments":arguments},
                         extra_headers=extra_headers)
    output = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    if result.get("isError"):
        raise ToolFailure(name, output)
    return output["output"] if isinstance(output, dict) and output.get("success") is True else output


def check_shipped_skills(address, bearer, packs):
    skills = mcp_request(address, bearer, "skills/list", {})["skills"]
    by_uri = {skill["uri"]: skill for skill in skills}
    assert len(by_uri) == len(skills), "Duplicate skill URI in MCP listing"
    checked = 0
    different_fields = []
    for inventory in sorted(packs.rglob("pack.yaml")):
        namespace = yaml.safe_load(inventory.read_bytes())["id"]
        for guide in sorted(inventory.parent.rglob("SKILL.md")):
            owner = guide.parent.relative_to(inventory.parent)
            uri = "skill://" + "/".join([namespace, *(p for p in owner.parts if p not in ("skills", ".skills"))])
            descriptor = mcp_request(address, bearer, "skills/get", {"uri": uri})
            assert by_uri.get(uri) == descriptor, f"Skill listing differs from skills/get for {uri}"
            header = yaml.safe_load(guide.read_text().split("---\n", 2)[1])
            for key, value in header.items():
                if descriptor.get(key) != value:
                    different_fields.append(f"{uri} ({key})")
            directory = mcp_request(address, bearer, "resources/directory/read", {"uri": uri})["entries"]
            assert directory == descriptor["files"], f"Skill directory differs from skills/get for {uri}"
            files = {f"{uri}/{p.relative_to(guide.parent).as_posix()}": p for p in guide.parent.rglob("*") if p.is_file()}
            assert len(directory) == len(files) and {entry["uri"] for entry in directory} == files.keys(), uri
            for entry in directory:
                file_uri = entry["uri"]
                expected = files[file_uri].read_bytes()
                contents = mcp_request(address, bearer, "resources/read", {"uri": file_uri})["contents"]
                assert len(contents) == 1 and contents[0]["uri"] == file_uri, file_uri
                assert contents[0]["text"].encode() == expected, file_uri
                assert entry["size"] == len(expected), file_uri
                assert entry["sha256"].removeprefix("sha256:") == hashlib.sha256(expected).hexdigest(), file_uri
            checked += 1
    assert checked, "Official packs contained no skills"
    assert not different_fields, f"Published fields differ from SKILL.md: {', '.join(different_fields)}"
    print(f"Authenticated MCP preserved frontmatter, inventories and file bytes for {checked} shipped skills")


async def main(args):
    with tempfile.TemporaryDirectory() as t, http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as provider:
        base = Path(t)
        thread = threading.Thread(target=provider.serve_forever, daemon=True)
        thread.start()
        try:
            await qualify(args, base, provider.server_port)
        finally:
            provider.shutdown()
            thread.join()


async def qualify(args, base, port):
    store = base / "flexserv/models"
    store.mkdir(parents=True)
    public_store = base / "public-models"
    public_store.mkdir()
    directory = store / MODEL / COMMIT
    directory.mkdir(parents=True)
    (directory / "config.json.partial").write_bytes(FILE[:7])
    document = yaml.safe_load((SOURCE / "tests/fixtures/qualification-site/Test_site.yaml").read_text())
    selected = document["site"]
    selected["variables"].update(flexserv_shared_resource_dir=str(base / "shared"),
                                 flexserv_user_resource_dir=str(base / "private"))
    site = selected["resources"]
    site["sets"]["model_store"]["value"] = [str(store / "**")]
    site["sets"]["private_models"]["value"] = [str(store / "**")]
    site["sets"]["public_models"]["value"] = [str(public_store / "**")]
    host = "http://127.0.0.1:" + str(port)
    endpoint = {"protocol": "rest", "base_url": host, "allow": [host + "/"], "methods": ["GET"],
                "allow_private": ["127.0.0.1/32"], "redirects": "none"}
    selected["connections"] = {"connections": {"hf": endpoint}}
    if args.program_spec:
        (base / "program-specs").mkdir()
        spec = json.loads(args.program_spec.read_bytes())
        (base / "program-specs/vllm.json").write_text(json.dumps(spec.get("arguments",spec)))
    token = secrets.token_urlsafe(32)
    other_token = secrets.token_urlsafe(32)
    observer = secrets.token_urlsafe(32)
    (base / "ids").write_text(json.dumps([
        {"principal": "qualification-owner", "token_env": "QUALIFICATION_TOKEN"},
        {"principal": "other-user", "token_env": "OTHER_TOKEN"},
        {"principal": "reader", "token_env": "OBSERVER_TOKEN"},
    ]))
    (base / "ids").chmod(0o600)
    selected["policies"] = {
        "bindings": {"qualification-owner": "operator", "other-user": "operator", "reader": "observer"},
        "tools": {
            "io.tapis.artifacts.put": "allow", "io.tapis.artifacts.delete": "allow",
            PROMOTE: {"allow": True, "where": "request.agent == 'qualification-owner'"},
        },
        "profiles": {"observer": {"host": "deny"},
                     "operator": {
            "host": "allow", "http": {"@hf": "read"},
            "files": {"@private_models": "write", "@public_models": "write"},
        }},
    }
    config = base / "Test_site.yaml"
    config.write_text(yaml.safe_dump(document))
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("FCS_", "FLEXSERV_", "MCP_")) and key != "PACK_TO_LOAD"}
    env.update(FLEXSERV_SITE_ID="Test", FLEXSERV_SYSTEM_ID="CPU", SLURM_JOB_PARTITION="local")
    env.update(SCRATCH=str(base), QUALIFICATION_TOKEN=token, OTHER_TOKEN=other_token, OBSERVER_TOKEN=observer,
               MCP_BIND_ADDR="127.0.0.1:0", OUTPUT_LOG_ROOT=str(base / "logs"))
    packs = [arg for pack in sorted(args.source.iterdir()) if pack.is_dir() for arg in ("--pack", str(pack.resolve()))]
    server = await asyncio.create_subprocess_exec(
        str(args.fcs.resolve()), "serve", "--allow-unsigned",
        *packs,
        "--site", str(config), "--identities", str(base / "ids"), "--job-dir", str(base),
        "--network-state", str(base / "network"), env=env,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    notes = []
    task = None
    try:
        while True:
            line = await asyncio.wait_for(server.stderr.readline(), 25)
            if not line:
                raise RuntimeError("FCS startup failed: " + "".join(notes))
            notes.append(line.decode(errors="replace"))
            if line.startswith(b"MCP endpoint: "):
                address = urlsplit(line.decode().split("MCP endpoint: ",1)[1].strip()).netloc
                break
        task = asyncio.create_task(server.stderr.read())
        await asyncio.to_thread(check_shipped_skills, address, token, args.source)
        async def call(tool, obj):
            if tool.startswith("io.flexserv.base.task."):
                name = tool
            elif tool.startswith("hf_hub."):
                name = MODEL_NAMESPACE + tool
            else:
                name = NAMESPACE + tool
            return await asyncio.to_thread(mcp_call, address, token, name, obj)
        async def artifact(bearer, operation, params):
            return await asyncio.to_thread(mcp_call, address, bearer, "io.tapis.artifacts." + operation, params)

        receipt = await artifact(token, "put", {"base64": "YWJjZA=="})
        handle = {"artifact_id": receipt["artifact_id"]}
        page = await artifact(token, "read", {**handle, "offset": 1, "max_bytes": 2})
        assert page["base64"] == "YmM=" and page["next_offset"] == 3, page
        for operation in ("read", "delete"):
            try:
                await artifact(other_token, operation, handle)
            except ToolFailure as error:
                assert error.code == 2001, error
            else:
                raise AssertionError(f"Different principal could {operation} an owned artifact")
        assert (await artifact(token, "read", handle))["base64"] == "YWJjZA=="
        await artifact(token, "delete", handle)
        try:
            await artifact(token, "read", handle)
        except ToolFailure as error:
            assert error.code == 2001, error
        else:
            raise AssertionError("Deleted artifact was still readable")
        print("Authenticated Tapis artifact calls preserved bounded reads and cross-agent ownership")
        try:
            await asyncio.to_thread(mcp_call, address, observer, NAMESPACE + "observe", {})
        except ToolFailure as error:
            assert error.code in (2001, 2003), error
        else:
            raise AssertionError("Host observation succeeded under a host-denied profile")
        try:
            await call("wait_ready", {"handle": {}, "timeout": 1})
        except ToolFailure as error:
            assert error.code in (1001, -32602), error
        else:
            raise AssertionError("Readiness accepted a task without a rank-qualified process handle")
        manifest = await call("hf_hub.list_files", {"repo_id": MODEL})
        assert manifest["commit"] == COMMIT and manifest["files"] == FILES, manifest
        capacity = await call("hf_hub.check_space", {"model_store": str(store), "repo_id": MODEL, "commit": COMMIT, "files": FILES})
        assert capacity["target_dir"] == str(directory), capacity
        transfer = await call("hf_hub.download_shard", {"repo_id": MODEL, "revision": COMMIT, "files": FILES, "target_dir": str(directory)})
        assert "handle" in transfer, ("expected background download handle", transfer)
        handle = transfer["handle"]
        assert handle["rank"] == 0 and len(handle["epoch"]) == 32 and handle["id"], transfer
        stale = dict(handle, epoch="f"*32 if handle["epoch"] != "f"*32 else "0"*32)
        try:
            await call("io.flexserv.base.task.result", {"handle":stale})
        except ToolFailure as error:
            assert error.code == 1002, error
        else:
            raise AssertionError("An obsolete task epoch was accepted")
        for attempt in range(60):
            result = await call("io.flexserv.base.task.result", {"handle":handle})
            if result.get("done"):
                assert result.get("report", {}).get("success") is True, result
                break
            await asyncio.sleep(0.1)
        else:
            raise ValueError("transfer did not finish")
        assert (await call("io.flexserv.base.task.result", {"handle":handle}))["done"]
        assert (directory / "config.json").read_bytes() == FILE and not (directory / "config.json.partial").exists()
        verified = await call("hf_hub.verify", {"dir": str(directory), "commit": COMMIT, "files": FILES})
        assert verified == {"ok":True,"missing":[],"mismatched":[]}, verified
        assert (directory / ".flexserv-complete").read_text().strip() == COMMIT
        # A completed verification call can report an incomplete model. A consumer
        # must check ok before it passes the directory to deployment.
        (directory / "config.json").write_bytes(b"x" * len(FILE))
        incomplete = await call("hf_hub.verify", {"dir": str(directory), "commit": COMMIT, "files": FILES})
        assert incomplete == {"ok": False, "missing": [], "mismatched": ["config.json"]}, incomplete
        assert not (directory / ".flexserv-complete").exists()
        (directory / "config.json").write_bytes(FILE)
        verified = await call("hf_hub.verify", {"dir": str(directory), "commit": COMMIT, "files": FILES})
        assert verified["ok"] and (directory / ".flexserv-complete").read_text().strip() == COMMIT
        selection = {"model_id": "FLEX:PRI:" + MODEL + "@" + COMMIT}
        try:
            await asyncio.to_thread(mcp_call, address, other_token, PROMOTE, selection)
        except ToolFailure as error:
            assert error.code in (2001, 2003), error
        else:
            raise AssertionError("An unauthorized principal could promote a private model")
        assert not any(public_store.iterdir())
        promoted = await asyncio.to_thread(mcp_call, address, token, PROMOTE, selection)
        public_dir = Path(promoted["target_dir"])
        assert public_dir.is_relative_to(public_store) and promoted["model_id"] == "FLEX:PUB:" + MODEL + "@" + COMMIT
        assert (public_dir / "config.json").read_bytes() == (directory / "config.json").read_bytes() == FILE
        assert (public_dir / ".flexserv-complete").read_text().strip() == COMMIT
        print("Authenticated MCP rejected unauthorized promotion and retained the verified private checkpoint")
        await check_planning(call, directory, args.source)
        print("Authenticated MCP resumed and verified a model and reviewed a launch from the source pack.")
    finally:
        if server.returncode is None:
            server.send_signal(signal.SIGTERM)
        await asyncio.wait_for(server.wait(), 15)
        if task:
            await task


async def check_planning(call, directory: Path, packs: Path) -> None:
    """Supply one synthetic GPU without launching a process or downloading weights."""
    config = packs / "backend/io/flexserv/backend/vllm/conf"
    source = json.loads((config / "index.json").read_bytes())["source"]
    bundle = await call("recipe_get", {"recipe": MODEL})
    assert bundle["source_commit"] == source["commit"] and bundle["recipe"]["id"] == MODEL
    observation = await call("observe", {})
    observation["info"]["accelerators"]["data"] = [
        {"id": "0", "index": 0, "name": "H100", "kind": "gpu",
         "memory_kind": "dedicated", "total_memory_bytes": 80 * 1024**3}]
    observation["metrics"]["accelerators"]["data"] = [
        {"id": "0", "index": 0, "used_memory_bytes": 0}]
    common = {"observations": [observation], "model_dir": str(directory), "recipe": MODEL,
              "choice": {}, "goals": {}}
    layouts = await call("plan_layouts", {**common,"prefer":[]})
    assert layouts["ids"] and layouts["automatic"], layouts
    request = {**common, "layout":layouts["automatic"][0], "extra":[],
               "draft_dirs":{}, "served_name":"test-model"}
    # No caller may substitute a modified recipe or an untrusted argument table.
    for changed in ({"recipe":dict(bundle["recipe"],unexpected_provenance_field=True)},
                    {"argument_spec":{"options":{}}}):
        try:
            refused = await call("plan_launch", {**request,**changed})
        except ToolFailure as error:
            assert error.code in (1001,-32602), error
        else:
            assert refused.get("code") == 1001, refused
    review = await call("plan_launch", request)
    assert not review["targets"] and review["confirm"] == ["start"]
    command = review["plan"]["commands"][0]
    assert command["values"]["--port"] == "${{fcs.port.api}}", command
    assert command["env"]["HF_HUB_OFFLINE"] == "1"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fcs", required=True, type=Path, help="Public fcs executable")
    p.add_argument("--program-spec", type=Path, help="Installed vLLM parser JSON for the target image")
    p.add_argument("--source", type=Path, default=SOURCE / "packs")
    asyncio.run(main(p.parse_args()))
