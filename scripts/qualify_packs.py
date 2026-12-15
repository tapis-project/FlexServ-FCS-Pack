#!/usr/bin/env python3
"""Load official packs from source and archive, then verify signed releases against a test site."""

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
from zipfile import ZipFile

import yaml

from package_pack import PACK_FILE, archive_name, check, namespace_dir, package, released_extras


REPOSITORY = Path(__file__).resolve().parents[1]
FIXTURE_SITE = REPOSITORY / "tests/fixtures/qualification-site"
WORKBENCH_PACKS = ("cluster", "inference", "tools")
PACK_ROOTS = ("model", "sglang", "tapis", "vllm", *("workbench-" + group for group in WORKBENCH_PACKS))
MODEL = "Qwen/Qwen3-4B"


def released(archives, name):
    """The release archive of pack root `name`: a `.vsix` when the pack has an extension."""
    return archives / archive_name(REPOSITORY / "packs" / name)


def member(archive, path):
    """The name of pack file `path` inside `archive`; a `.vsix` keeps the pack under `extension/fcs/`."""
    return ("extension/fcs/" if archive.suffix == ".vsix" else "") + path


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
        archive = temp / archive_name(root)
        package(root, archive)
        archives.append(archive)
        expected.append({
            ".".join(path.relative_to(root).parent.parts)
            for path in (root / namespace).glob("*/*/tool.yaml")
            if yaml.safe_load(path.read_bytes()).get("metadata")
        })
    by_root = {root.name: index for index, root in enumerate(roots)}
    model_engine_pairs = ([by_root["model"], by_root[engine]] for engine in ("sglang", "vllm"))
    for indexes in (range(len(roots)), *([i] for i in range(len(roots))), *model_engine_pairs):
        pins = [digests[i] for i in indexes]
        tools = set().union(*(expected[i] for i in indexes))
        paths = [roots[i] for i in indexes]
        source = registry(fcs, paths, pins)
        archive = registry(fcs, [archives[i] for i in indexes], pins)
        selection = ", ".join(roots[i].name for i in indexes)
        if source != archive:
            raise ValueError(f"The directory and ZIP manifests differ for {selection}: {source} != {archive}")
        if tools != pack_tool_ids(fcs, paths):
            raise ValueError(f"The server's registry disagrees with the official pack tool ids for {selection}")
        print(f"{selection}: {len(tools)} pack tools, {source}")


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
    connections = {"apiVersion": "fcs.flexserv.tacc/v2", "kind": "Connections", "connections": {}}
    (live_site / "connections.yaml").write_text(yaml.safe_dump(connections))
    actor = "pack-qualification"
    put = "io.tapis.artifacts.put"
    observe = "io.flexserv.backend.vllm.deploy.observe_rank"
    config = "io.flexserv.model.catalog.config"
    search = "io.flexserv.model.catalog.search"
    sglang_list = "io.flexserv.backend.sglang.recipes.list"
    sglang_get = "io.flexserv.backend.sglang.recipes.get"
    vllm_get = "io.flexserv.backend.vllm.recipes.get"
    policy = temp / "local-policy.yaml"
    policy.write_text(yaml.safe_dump({
        "apiVersion": "fcs.flexserv.tacc/v2",
        "kind": "Policy",
        "bindings": {actor: "operator"},
        "tools": {put: {"allow": True, "where": f"request.agent == '{actor}'"}},
    }))
    call, token = standalone_calls(fcs, temp, actor, policy)
    payload = b"signed Tapis ZIP qualification\n"
    cases = [
        (released(archives, "tapis"), put, {"base64": base64.b64encode(payload).decode()}),
        (released(archives, "vllm"), observe, {}),
        (released(archives, "model"), config, {}),
        (released(archives, "model"), search, {"models": [MODEL], "limit": 1}),
        (released(archives, "sglang"), sglang_list, {"query": "Qwen/Qwen3", "limit": 1}),
        (released(archives, "sglang"), sglang_get, {"model": MODEL}),
        (released(archives, "vllm"), vllm_get, {"model": MODEL}),
    ]

    workbench_tools = {}
    for group in WORKBENCH_PACKS:
        archive = released(archives, f"workbench-{group}")
        namespace = f"io.flexserv.ui.{group}"
        name = f"{namespace}.catalog.views"
        cases.append((archive, name, {}))
        with ZipFile(archive) as packed:
            manifest = json.loads(packed.read(member(archive, namespace.replace(".", "/") + "/.skills/gateway-ui/workbench.json")))
            workbench_tools[name] = [view["label"] for view in manifest["views"]]

    rejected_site = temp / "different-publisher"
    shutil.copytree(live_site, rejected_site)
    trust = yaml.safe_load((rejected_site / "packs.yaml").read_bytes())
    _, wrong_publisher = test_signer()
    trust["trusted_publishers"]["TACC"]["ed25519"] = wrong_publisher
    (rejected_site / "packs.yaml").write_text(yaml.safe_dump(trust))

    pins = {pack["id"]: pack for pack in trust["packs"]}
    rejection_checked = set()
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
        elif name in workbench_tools:
            if result != {"views": workbench_tools[name]}:
                raise ValueError(f"{name} did not describe the signed workbench views")
        elif name == observe:
            required = {"cpu", "memory", "platform", "timestamp_ms"}
            for field in ("info", "metrics"):
                if not isinstance(result.get(field), dict) or not required <= result[field].keys():
                    raise ValueError(f"{name} omitted required fields from {field}")
            if result["info"]["platform"] != result["metrics"]["platform"]:
                raise ValueError(f"{name} returned inconsistent rank observations")
        else:
            owner = name.rsplit(".", 2)[0]
            if result.get("pack_digest") != pins[owner]["sha256"] or result.get("pack_version") != pins[owner]["version"]:
                raise ValueError(f"{name} returned the wrong pack provenance")
            if name == config and result["config"]["engine_model_index"]["schema_version"] != 2:
                raise ValueError("Model catalog config points to the wrong discovery schema")
            if name == search:
                [item] = result["items"]
                if item["model_id"] != MODEL or any(
                        item["engines"][engine] != {"recipe_id": MODEL} for engine in ("vllm", "sglang")):
                    raise ValueError("Model-only query lost an engine reference")
            if name == sglang_list and (len(result["items"]) != 1 or result["next_cursor"] != 1):
                raise ValueError("SGLang recipe query did not paginate")
            if name in (sglang_get, vllm_get):
                asset = owner.replace(".", "/") + "/recipes/conf/recipes.json"
                with ZipFile(archive) as payload:
                    commit = json.loads(payload.read(member(archive, asset)))["source"]["commit"]
                if (result["model_id"] != MODEL or not result["model"]["recipes"]
                        or result.get("source_commit") != commit
                        or not all("source" in recipe and "variants" in recipe for recipe in result["model"]["recipes"])):
                    raise ValueError(f"{name} lost recipe details or upstream provenance")
        print(f"{archive.name}: {name} passed authenticated MCP")
        if archive not in rejection_checked:
            bad_identity = call(archive, name, args, live_site, secrets.token_urlsafe(32))
            if bad_identity.returncode == 0 or "Standalone MCP request refused (401" not in bad_identity.stderr:
                raise ValueError(f"{name} did not reject the unknown bearer at ingress")
            untrusted = call(archive, name, args, rejected_site, token)
            if untrusted.returncode == 0 or "signature verification failed" not in untrusted.stderr:
                raise ValueError(f"{name} did not reject the signed archive under the other publisher key")
            rejection_checked.add(archive)
            print(f"{archive.name}: rejected unknown bearer and publisher")
    missing = call(released(archives, "model"), sglang_get, {"model": MODEL}, live_site, token)
    if missing.returncode == 0 or "Unknown" not in missing.stderr:
        raise ValueError("Model-only pack unexpectedly served a parsed engine recipe")
    native = call(released(archives, "model"), "io.flexserv.model.assets.query", {}, live_site, token)
    if native.returncode == 0:
        raise ValueError("Public MCP called the internal pack asset reader directly")
    second_page = call(released(archives, "sglang"), sglang_list,
                       {"query": "Qwen/Qwen3", "limit": 1, "cursor": 1}, live_site, token)
    if second_page.returncode or not json.loads(second_page.stdout)["items"]:
        raise ValueError("SGLang next cursor did not lead to another recipe row")
    unknown_model = call(released(archives, "sglang"), sglang_get,
                         {"model": "example/unknown-model"}, live_site, token)
    if unknown_model.returncode or json.loads(unknown_model.stdout)["model"] is not None:
        raise ValueError("SGLang recipe lookup did not return null for an unknown model")
    signed = released(archives, "model")
    corrupted = temp / ("altered-" + signed.name)
    asset = member(signed, "io/flexserv/model/catalog/conf/engine_model_index.json")
    with ZipFile(signed) as original, ZipFile(corrupted, "w") as copy:
        for entry in original.infolist():
            data = original.read(entry)
            copy.writestr(entry, data + b"\n" if entry.filename == asset else data)
    rejected = call(corrupted, search, {"models": [MODEL]}, live_site, token)
    if rejected.returncode == 0 or "Digest mismatch" not in rejected.stderr:
        raise ValueError("Signed ZIP verification accepted an altered model index")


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
        archive = released(archives, root.name)
        report = json.loads(subprocess.check_output([str(fcs), "pack", "lint", str(archive), "--site", str(site)]))
        [resolved] = report["packs"]
        if resolved["trust"] != "site-approved-signature":
            raise ValueError(f"{archive.name} did not load with an approved signature")
    call_signed_archives(fcs, archives, site, temp)
    selections = [str((released(archives, root.name)).resolve()) for root in roots]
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
    approvals["packs"] = [pack for pack in approvals["packs"] if pack["id"] != "io.flexserv.model"]
    (missing_site / "packs.yaml").write_text(yaml.safe_dump(approvals))
    rejected, staged_directory = prepare(missing_site, "unapproved-prepare")
    if rejected.returncode == 0 or any(staged_directory.iterdir()):
        raise ValueError("Preparation published files without approval for every archive")
    archive = released(archives, "tapis")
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
        str(fcs), "pack", "lint", str(released(archives, "tapis")), "--site", str(bad_site),
    ], capture_output=True, text=True)
    if unhealthy.returncode == 0 or "Token-routed Tapis REST" not in unhealthy.stderr:
        raise ValueError(f"pack lint did not diagnose the invalid tenant route: {unhealthy.stderr}")
    args = [str(fcs), "tools", "list", "--format", "json", "--site", str(site)]
    for root in roots:
        args.extend(["--pack", str(released(archives, root.name))])
    tools = json.loads(subprocess.check_output(args))
    if not isinstance(tools, list) or not tools or any(
            not {"id", "version", "input", "output"} <= t.keys() for t in tools):
        raise ValueError("Missing typed release contracts")
    by_name = {tool["id"]: tool for tool in tools}
    for planner in ("resources", "strategies", "compose"):
        tool = by_name[f"io.flexserv.backend.vllm.plan.{planner}"]
        if tool["requires"]:
            raise ValueError(f"{tool['id']} requires primitive authority: {tool['requires']}")
    if export_contracts:
        export_contracts.write_text(json.dumps(tools, indent=2, sort_keys=True) + "\n")



def example_ceilings():
    """The ceilings the examples' own sites grant their packs, by pack id."""
    ceilings = {}
    for site in sorted(REPOSITORY.glob("examples/*/site/packs.yaml")):
        ceilings.update({entry["id"]: entry["ceiling"] for entry in yaml.safe_load(site.read_text())["packs"]})
    return ceilings


def qualify_released_extras(fcs, roots, archives, publisher_key, temp):
    """Load each released example and tutorial in FCS beside the official packs `roots` (an
    example may call their tools): from its source and from its archive, and with an approved
    signature at a site that trusts its publisher with the release key."""
    ceilings = {**yaml.safe_load((FIXTURE_SITE / "pack-ceilings.yaml").read_text()), **example_ceilings()}
    official = [(root, check(root), hashlib.sha256((root / namespace_dir(root) / PACK_FILE).read_bytes()).hexdigest())
                for root in roots]
    official_archives = [released(archives, root.name) for root in roots]
    for group, root, filename in released_extras(REPOSITORY):
        document = check(root)
        digest = hashlib.sha256((root / namespace_dir(root) / PACK_FILE).read_bytes()).hexdigest()
        archive = archives / filename
        if not archive.is_file():
            raise ValueError(f"The release lacks {filename}")
        pins = [item[2] for item in official] + [digest]
        if registry(fcs, [*roots, root], pins) != registry(fcs, [*official_archives, archive], pins):
            raise ValueError(f"The directory and archive manifests differ for {filename}")
        site = temp / f"site-{document['id']}"
        shutil.copytree(FIXTURE_SITE, site)
        approved = [{"id": item["id"], "version": item["version"], "sha256": pin, "publisher": item["publisher"],
                     "ceiling": ceilings.get(item["id"], {})} for _, item, pin in official + [(root, document, digest)]]
        (site / "packs.yaml").write_text(yaml.safe_dump({
            "trusted_publishers": {name: {"ed25519": publisher_key} for name in {item["publisher"] for item in approved}},
            "packs": approved,
        }, sort_keys=False))
        report = json.loads(subprocess.check_output(
            [str(fcs), "pack", "lint", *map(str, official_archives), str(archive), "--site", str(site)]))
        resolved = next(pack for pack in report["packs"] if pack["id"] == document["id"])
        if resolved["trust"] != "site-approved-signature":
            raise ValueError(f"{filename} did not load with an approved signature")
        print(f"{group} {filename}: {document['id']} {document['version']}, signed by {document['publisher']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fcs", required=True, type=Path, help="Public fcs executable for lint, discovery and calls")
    parser.add_argument("--source", type=Path, default=REPOSITORY / "packs")
    parser.add_argument("--signed-archives", type=Path, help="directory containing signed release ZIPs")
    parser.add_argument("--publisher-key", help="approved base64url raw Ed25519 public key")
    parser.add_argument("--export-contracts", type=Path, help="export signed canonical tool contracts for release comparison")
    parser.add_argument("--tutorial-fcs", type=Path,
                        help="fcs built with --features arithmetic-tutorials, for the examples and tutorials: the "
                             "arithmetic tutorials call its tutorial natives. Default: --fcs")
    args = parser.parse_args()
    if bool(args.signed_archives) != bool(args.publisher_key):
        parser.error("published archives require --signed-archives and --publisher-key together")
    roots = [args.source / name for name in PACK_ROOTS]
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
                package(root, released(archives, root.name), signing_key=key)
            for _, root, filename in released_extras(REPOSITORY):
                package(root, archives / filename, signing_key=key)
        qualify_signed(fcs, roots, archives, publisher_key, temp, args.export_contracts)
        # The official packs load on a plain fcs, as a site runs it; the examples and tutorials on
        # one with the tutorial natives.
        qualify_released_extras((args.tutorial_fcs or args.fcs).resolve(), roots, archives, publisher_key, temp)


if __name__ == "__main__":
    main()
