#!/usr/bin/env python3
"""Qualify one signed pack-owned program with the installed FCS binary."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile

import yaml

from package_pack import API_VERSION, package, refresh
from qualify_packs import REPOSITORY, SELECTION, standalone_calls, test_signer


TOOL = "qualification.bundle.inspect"
NEEDS = {"exec": {"@programs": ["bin/probe"]}}


def write(path, value):
    path.write_text(yaml.safe_dump(value, sort_keys=False))


def qualify(fcs, temp):
    (temp / "flexserv").mkdir()  # The rank's built-in scratch set resolves underneath SCRATCH.
    sentinel = temp / "flexserv/host-only"
    sentinel.write_text("The sandbox has no host bind mounts.")
    root = temp / "pack"
    namespace = root / "qualification"
    toolset = namespace / "bundle"
    tool = toolset / "inspect"
    (tool / "bin").mkdir(parents=True)
    (tool / "data").mkdir()
    nonce = secrets.token_hex(16)
    (tool / "data/nonce").write_text(nonce)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    *(["-static"] if sys.platform == "linux" else []),
                    str(REPOSITORY / "tests/fixtures/bundled-program/probe.c"),
                    "-o", str(tool / "bin/probe")], check=True)
    write(toolset / "toolset.yaml", {
        "apiVersion": API_VERSION, "kind": "Toolset",
        "metadata": {"version": "1.0.0", "description": "Bundled program qualification."},
        "spec": {"uses_sets": {"programs": "site"}},
        "runtime": {"requires": NEEDS},
    })
    fields = {"nonce": {"type": "string"}, "read_only": {"type": "boolean"},
              "verified_executable": {"type": "boolean"}, "host_scratch_hidden": {"type": "boolean"}}
    write(tool / "tool.yaml", {
        "apiVersion": API_VERSION, "kind": "Tool",
        "metadata": {"version": "1.0.0", "description": "Check the signed executable and assets."},
        "spec": {"input": {"type": "object", "properties": {}, "additionalProperties": False},
                 "output": {"type": "object", "properties": fields, "required": list(fields),
                            "additionalProperties": False}},
        "runtime": {"visible": True, "requires": NEEDS}, "program": "bin/probe", "args": [str(sentinel)],
        "output_parse": {"from": "stdout", "format": "json"},
    })
    digest = refresh(root, publisher="Qualification")
    key, public = test_signer()
    archive = package(root, temp / "signed.zip", signing_key=key)
    shutil.rmtree(root)  # The server can obtain this program and its nonce only from the ZIP.

    site = temp / "Test_site.yaml"
    actor = "bundle-qualification"
    sandbox = {"backend": "bwrap", "network": "none", "mounts": [], "devices": []}
    approved = {
        "approval": "digest",
        "trusted_publishers": {"Qualification": {"ed25519": public}},
        "approved_packs": [{
            "id": "qualification", "version": "1.0.0", "sha256": digest,
            "publisher": "Qualification", "ceiling": NEEDS,
        }],
    }
    document = {"schema_version": 6, "site": {
        "id": "Test",
        "systems": {"CPU": {"partitions": {"local": {}}}},
        "variables": {"flexserv_shared_resource_dir": str(temp / "shared"),
                      "flexserv_user_resource_dir": str(temp / "flexserv")},
        "resources": {"sets": {"programs": {
            "kind": "programs", "description": "No host programs.", "value": {},
        }}},
        "connections": {},
        "pack_trust": approved,
        "policies": {
            "bindings": {actor: "operator"},
            "profiles": {"operator": {"exec": {"bin/probe": {"sandbox": sandbox}}}},
        },
    }}
    write(site, document)
    call, token = standalone_calls(fcs, temp, actor)
    env = {k: v for k, v in os.environ.items() if not k.startswith("FLEXSERV_SITE_")}
    subprocess.run([str(fcs), "pack", "lint", str(archive), "--site", str(site)], check=True,
                   env={**env, **SELECTION}, stdout=subprocess.DEVNULL)
    executable = "qualification/bundle/inspect/bin/probe"
    altered = temp / "altered.zip"
    with zipfile.ZipFile(archive) as signed, zipfile.ZipFile(altered, "w") as changed:
        if (signed.getinfo(executable).external_attr >> 16) & 0o777 != 0o755:
            raise RuntimeError("Bundled program is missing its executable mode")
        for member in signed.infolist():
            content = signed.read(member)
            changed.writestr(member, content + b"changed" if member.filename == executable else content)
    tampered = call(altered, TOOL, {}, site, token)
    if tampered.returncode == 0 or f"Digest mismatch: {executable}" not in tampered.stderr:
        raise RuntimeError("Altered bundled program did not fail inventory verification: " + tampered.stderr)
    untrusted = temp / "untrusted.yaml"
    _, other_key = test_signer()
    approved["trusted_publishers"]["Qualification"]["ed25519"] = other_key
    write(untrusted, document)
    rejected = call(archive, TOOL, {}, untrusted, token)
    if rejected.returncode == 0 or "signature verification failed" not in rejected.stderr:
        raise RuntimeError("Substituted publisher unexpectedly accepted")
    print("Signed executable inventory verified. Altered payload and untrusted publisher rejected.")
    result = call(archive, TOOL, {}, site, token)
    if f"FCS tool {TOOL} unavailable on this rank" in result.stderr:
        raise RuntimeError(f"Signed bundled tool failed grant admission: {result.stderr[-820:]}")
    if sys.platform == "linux":
        if result.returncode:
            raise RuntimeError(f"Bundled executable call failed: {result.stderr}")
        expected = {"nonce": nonce, "read_only": True, "verified_executable": True, "host_scratch_hidden": True}
        if json.loads(result.stdout) != expected:
            raise RuntimeError("Pack process did not report the verified executable, mount and nonce")
        print("Authenticated FCS ran /fcs/tool/bin/probe with its signed asset on a read-only mount.")
    else:
        if result.returncode == 0:
            raise RuntimeError("Unsupported host executed the bundled program")
        error = json.loads(result.stderr.splitlines()[-1].removeprefix("Error: "))
        if not error.startswith("Tool call refused: "):
            raise RuntimeError(f"Expected an authenticated MCP tool refusal: {error}")
        refused = json.loads(error.removeprefix("Tool call refused: "))
        if refused.get("code") != 2001 or (refused.get("detail") or {}).get("rule") != "sandbox_unavailable":
            raise RuntimeError(f"Unsupported host did not deny the sandbox launch: {error}")
        print("macOS admitted the ZIP tool and denied its unavailable Linux sandbox (2001).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fcs", type=Path, required=True)
    parser.add_argument("--require-bwrap", action="store_true", help="Require successful Linux confined execution")
    args = parser.parse_args()
    if args.require_bwrap and sys.platform != "linux":
        parser.error("--require-bwrap requires Linux")
    if sys.platform not in ("linux", "darwin"):
        parser.error("This qualifier supports Linux and macOS")
    with tempfile.TemporaryDirectory() as directory:
        qualify(args.fcs.resolve(), Path(directory).resolve())


if __name__ == "__main__":
    main()
