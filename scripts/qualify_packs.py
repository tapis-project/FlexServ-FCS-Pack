#!/usr/bin/env python3
"""Load both official packs from source and ZIP, then verify signed releases against a test site."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from uuid import UUID

import yaml

from package_pack import PACK_FILE, check, namespace_dir, package


REPOSITORY = Path(__file__).resolve().parents[1]
FIXTURE_SITE = REPOSITORY / "tests/fixtures/qualification-site"


def registry(fcs, paths, digests):
    args = [str(fcs), "pack", "lint", *map(str, paths)]
    report = json.loads(subprocess.check_output(args))
    if sorted(p["digest"] for p in report["packs"]) != sorted(digests):
        raise ValueError("FCS resolved a different pack inventory")
    return report["manifest_hash"]


def pack_tool_ids(fcs, paths):
    args = [str(fcs), "tools", "list", "--format", "json"]
    for path in paths:
        args.extend(["--pack", str(path)])
    tools = json.loads(subprocess.check_output(args))
    return {tool["id"] for tool in tools if "pack" in tool["source"]}


def qualify(fcs, roots, temp):
    archives = []
    digests = []
    expected = []
    for root in roots:
        check(root)
        namespace = namespace_dir(root)
        inventory = root / namespace / PACK_FILE
        digests.append(hashlib.sha256(inventory.read_bytes()).hexdigest())
        archive = temp / (root.name + "-pack.zip")
        package(root, archive)
        archives.append(archive)
        expected.append({
            ".".join(path.relative_to(root).parent.parts)
            for path in (root / namespace).glob("*/*/tool.yaml")
            if yaml.safe_load(path.read_bytes()).get("metadata")
        })
    for indexes in (range(len(roots)), *([i] for i in range(len(roots)))):
        pins = [digests[i] for i in indexes]
        tools = set().union(*(expected[i] for i in indexes))
        paths = [roots[i] for i in indexes]
        source = registry(fcs, paths, pins)
        archive = registry(fcs, [archives[i] for i in indexes], pins)
        if source != archive:
            raise ValueError("The directory and ZIP manifests differ")
        if tools != pack_tool_ids(fcs, paths):
            raise ValueError("The server's registry disagrees with the official pack tool ids")
        print(f"{', '.join(roots[i].name for i in indexes)}: {len(tools)} pack tools, {source}")


def test_signer():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return key, base64.urlsafe_b64encode(public).decode().rstrip("=")


def standalone_calls(fcs, temp, actor, policy):
    """Return an authenticated in-process MCP caller with a private synthetic identity."""
    token = secrets.token_urlsafe(32)
    identities = temp / "local-identities.json"
    with identities.open("x", encoding="utf-8") as stream:
        identities.chmod(0o600)
        json.dump([{"principal": actor, "token_env": "PACK_FIXTURE_BEARER"}], stream)
    env = {
        "PATH": os.defpath,
        "HOME": str(temp),
        "TMPDIR": str(temp),
        "SCRATCH": str(temp),
        "OUTPUT_LOG_ROOT": str(temp / "logs"),
        "PACK_FIXTURE_BEARER": token,
    }
    def call(archive, name, args, directory, bearer):
        command = [
            str(fcs), "call", name, json.dumps(args), "--pack", str(archive.resolve()),
            "--site", str(directory), "--identities", str(identities), "--policy", str(policy),
            "--network-state", str(temp / "network"),
        ]
        return subprocess.run(command, cwd=temp, env=dict(env, FCS_BEARER_TOKEN=bearer),
                              text=True, capture_output=True, timeout=45)

    return call, token


def call_signed_archives(fcs, archives, site, temp):
    """Dispatch through the production MCP router using only each approved archive."""
    live_site = temp / "standalone-site"
    shutil.copytree(site, live_site)
    # These two local operations need an artifact store and host inventory. An
    # empty connection catalog starts the store without any outbound authority.
    connections = {"apiVersion": "fcs.flexserv.tacc/v1", "kind": "Connections", "connections": {}}
    (live_site / "connections.yaml").write_text(yaml.safe_dump(connections))
    actor = "pack-qualification"
    put = "io.tapis.artifacts.put"
    observe = "edu.utexas.tacc.deployment.vllm.deploy.observe_rank"
    policy = temp / "local-policy.yaml"
    policy.write_text(yaml.safe_dump({
        "apiVersion": "fcs.flexserv.tacc/v1",
        "kind": "Policy",
        "bindings": {actor: "operator"},
        "tools": {put: {"allow": True, "where": f"request.agent == '{actor}'"}},
    }))
    call, token = standalone_calls(fcs, temp, actor, policy)
    payload = b"signed Tapis ZIP qualification\n"
    cases = [
        (archives / "tapis-pack.zip", put, {"base64": base64.b64encode(payload).decode()}),
        (archives / "vllm-pack.zip", observe, {}),
    ]

    rejected_site = temp / "different-publisher"
    shutil.copytree(live_site, rejected_site)
    trust = yaml.safe_load((rejected_site / "packs.yaml").read_bytes())
    _, wrong_publisher = test_signer()
    trust["trusted_publishers"]["TACC"]["ed25519"] = wrong_publisher
    (rejected_site / "packs.yaml").write_text(yaml.safe_dump(trust))

    for archive, name, args in cases:
        approved = call(archive, name, args, live_site, token)
        if approved.returncode:
            diagnostic = approved.stderr.replace(token, "[redacted]")[-600:]
            raise ValueError(f"Signed archive could not run {name}: {diagnostic}")
        result = json.loads(approved.stdout)
        if name == put:
            if (result.get("bytes") != len(payload)
                    or result.get("sha256") != hashlib.sha256(payload).hexdigest()
                    or UUID(result["artifact_id"]).version != 4):
                raise ValueError(f"{name} returned an invalid fixture artifact receipt")
        else:
            required = {"cpu", "memory", "platform", "timestamp_ms"}
            for field in ("info", "metrics"):
                if not isinstance(result.get(field), dict) or not required <= result[field].keys():
                    raise ValueError(f"{name} omitted required fields from {field}")
            if result["info"]["platform"] != result["metrics"]["platform"]:
                raise ValueError(f"{name} returned inconsistent rank observations")
        bad_identity = call(archive, name, args, live_site, secrets.token_urlsafe(32))
        if bad_identity.returncode == 0 or "Standalone MCP request refused (401" not in bad_identity.stderr:
            raise ValueError(f"{name} did not reject the unknown bearer at ingress")
        untrusted = call(archive, name, args, rejected_site, token)
        if untrusted.returncode == 0 or "signature verification failed" not in untrusted.stderr:
            raise ValueError(f"{name} did not reject the signed archive under the other publisher key")
        print(f"{archive.name}: {name} passed authenticated MCP, rejected unknown bearer and publisher")


def qualify_signed(fcs, roots, archives, publisher_key, temp, export_contracts=None):
    site = temp / "site"
    shutil.copytree(FIXTURE_SITE, site)
    ceilings = yaml.safe_load((site / "pack-ceilings.yaml").read_text())
    approved = []
    publishers = set()
    for root in roots:
        manifest = root / namespace_dir(root) / PACK_FILE
        document = check(root)
        publishers.add(document["publisher"])
        approved.append({
            "id": document["id"], "version": document["version"],
            "sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "publisher": document["publisher"], "ceiling": ceilings[document["id"]],
        })
    if publishers != {"TACC"}:
        raise ValueError(f"Unexpected official pack publishers: {publishers}")
    (site / "packs.yaml").write_text(yaml.safe_dump({
        "trusted_publishers": {"TACC": {"ed25519": publisher_key}},
        "packs": approved,
    }, sort_keys=False))
    for root in roots:
        archive = archives / (root.name + "-pack.zip")
        subprocess.run([str(fcs), "pack", "lint", str(archive), "--site", str(site)], check=True)
    call_signed_archives(fcs, archives, site, temp)
    selections = [str((archives / (root.name + "-pack.zip")).resolve()) for root in roots]
    def prepare(directory, label):
        output = temp / (label + "-out")
        output.mkdir(mode=0o700)
        request = temp / (label + ".json")
        request.write_text(json.dumps({"release_tag":"pack-v1","selections":selections,"output_dir":str(output.resolve())}))
        request.chmod(0o600)
        run = subprocess.run([str(fcs), "pack", "prepare", str(request), "--site", str(directory)],
                             capture_output=True, text=True)
        return run, output

    prepared, _ = prepare(site, "approved-prepare")
    if prepared.returncode:
        raise ValueError("Site-approved package preparation failed: " + prepared.stderr)
    staged = json.loads(prepared.stdout)["packs"]
    expected = {p["id"]: {"id":p["id"],"version":p["version"],"sha256":p["sha256"],"publisher_pub":publisher_key}
                for p in approved}
    if len(staged) != len(expected) or {p["pin"]["id"]:p["pin"] for p in staged} != expected:
        raise ValueError("Prepared archives differ from approved bootstrap pins")
    for item, source in zip(staged, selections):
        if Path(item["path"]).read_bytes() != Path(source).read_bytes():
            raise ValueError("Pack preparation changed a signed archive")
    missing_site = temp / "missing-approval"
    shutil.copytree(site, missing_site)
    approvals = yaml.safe_load((missing_site / "packs.yaml").read_text())
    approvals["packs"].pop()
    (missing_site / "packs.yaml").write_text(yaml.safe_dump(approvals))
    rejected, staged_directory = prepare(missing_site, "unapproved-prepare")
    if rejected.returncode == 0 or any(staged_directory.iterdir()):
        raise ValueError("Preparation published files without approval for both archives")
    archive = archives / "tapis-pack.zip"
    def fingerprint(directory):
        report = subprocess.check_output([str(fcs), "pack", "lint", str(archive), "--site", str(directory)])
        return json.loads(report)["policy_hash"]

    second = temp / "different-connection-origin"
    shutil.copytree(site, second)
    authority = yaml.safe_load((second / "connections.yaml").read_text())
    authority["connections"]["hf"].update(base_url="https://relay.example", allow=["https://relay.example/"])
    (second / "connections.yaml").write_text(yaml.safe_dump(authority))
    if fingerprint(site) == fingerprint(second):
        raise ValueError("Site policy hash did not bind the changed connection origin")
    bad_site = temp / "invalid-tenant-route"
    shutil.copytree(site, bad_site)
    policy = yaml.safe_load((bad_site / "connections.yaml").read_text())
    policy["connections"]["tapis"]["redirects"] = "same_origin"
    (bad_site / "connections.yaml").write_text(yaml.safe_dump(policy))
    unhealthy = subprocess.run([
        str(fcs), "pack", "lint", str(archives / "tapis-pack.zip"), "--site", str(bad_site),
    ], capture_output=True, text=True)
    if unhealthy.returncode == 0 or "Token-routed Tapis REST" not in unhealthy.stderr:
        raise ValueError(f"pack lint did not diagnose the invalid tenant route: {unhealthy.stderr}")
    args = [str(fcs), "tools", "list", "--format", "json", "--site", str(site)]
    for root in roots:
        args.extend(["--pack", str(archives / (root.name + "-pack.zip"))])
    tools = json.loads(subprocess.check_output(args))
    if not isinstance(tools, list) or not tools or any(
            not {"id", "version", "input", "output"} <= t.keys() for t in tools):
        raise ValueError("Missing typed release contracts")
    by_name = {tool["id"]: tool for tool in tools}
    for planner in ("resources", "strategies", "compose"):
        tool = by_name[f"edu.utexas.tacc.deployment.vllm.plan.{planner}"]
        if tool["requires"]:
            raise ValueError(f"{tool['id']} requires primitive authority: {tool['requires']}")
    # The server verifies transparent wrappers structurally before assigning the
    # reserved task-control admission lane. Check the generated wire contracts.
    for group in ("io.tapis.workflows", "edu.utexas.tacc.deployment.vllm.tasks"):
        for operation in ("status", "result", "cancel"):
            wrapper = by_name[f"{group}.{operation}"]
            native = by_name[f"task.{operation}"]
            if any(wrapper[key] != native[key] for key in ("input", "output")):
                raise ValueError(f"{wrapper['id']} differs from the registered {native['id']} contract")
    if export_contracts:
        export_contracts.write_text(json.dumps(tools, indent=2, sort_keys=True) + "\n")



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fcs", required=True, type=Path, help="Public fcs executable for lint, discovery and calls")
    parser.add_argument("--source", type=Path, default=REPOSITORY / "packs")
    parser.add_argument("--signed-archives", type=Path, help="directory containing signed release ZIPs")
    parser.add_argument("--publisher-key", help="approved base64url raw Ed25519 public key")
    parser.add_argument("--export-contracts", type=Path, help="export signed canonical tool contracts for release comparison")
    args = parser.parse_args()
    if bool(args.signed_archives) != bool(args.publisher_key):
        parser.error("published archives require --signed-archives and --publisher-key together")
    roots = [args.source / name for name in ("tapis", "vllm")]
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory).resolve()
        fcs = args.fcs.resolve()
        qualify(fcs, roots, temp)
        archives, publisher_key = args.signed_archives, args.publisher_key
        if not archives:
            key, publisher_key = test_signer()
            archives = temp / "qualification-signed"
            archives.mkdir()
            for root in roots:
                package(root, archives / (root.name + "-pack.zip"), signing_key=key)
        qualify_signed(fcs, roots, archives, publisher_key, temp, args.export_contracts)


if __name__ == "__main__":
    main()
