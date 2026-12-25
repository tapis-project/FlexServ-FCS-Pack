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

from package_pack import PACK_FILE, archive_name, check, namespace_dir, package, refresh, released_extras


REPOSITORY = Path(__file__).resolve().parents[1]
FIXTURE_SITE = REPOSITORY / "tests/fixtures/qualification-site"
WORKBENCH_PACKS = ("cluster", "inference", "tools")
PACK_ROOTS = ("model", "backend", "tapis", *("workbench-" + group for group in WORKBENCH_PACKS))
MODEL = "Qwen/Qwen3.8-27B"


def released(archives, name):
    return archives / archive_name(REPOSITORY / "packs" / name)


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


def reject_cross_engine_workflow(fcs, backend, temp):
    """Refresh the altered inventory so scope is the only invalid property."""
    root = temp / "wrong-engine"
    shutil.copytree(backend, root)
    workflow = root / "io/flexserv/backend/vllm/.skills/deploy-vllm/workflow.yaml"
    workflow.write_text(workflow.read_text().replace("vllm.observe@2", "sglang.observe@2", 1))
    refresh(root)
    result = subprocess.run([str(fcs), "pack", "lint", str(root)], capture_output=True, text=True)
    if not result.returncode or "outside the visible scope" not in result.stderr:
        raise ValueError(f"FCS did not reject a cross-engine workflow for its scope. {result.stderr}")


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
    model_engine_pairs = ([by_root["model"], by_root["backend"]],)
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


SELECTION = {"FLEXSERV_SITE_ID": "Test", "FLEXSERV_SYSTEM_ID": "CPU", "SLURM_JOB_PARTITION": "local"}


def write_site(destination, trust):
    document = yaml.safe_load((FIXTURE_SITE / "Test_site.yaml").read_text())
    document["site"]["pack_trust"] = trust
    destination.write_text(yaml.safe_dump(document, sort_keys=False))


def standalone_calls(fcs, temp, actor, policy=None):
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
        **SELECTION,
    }
    def call(archive, name, args, directory, bearer):
        command = [
            str(fcs), "call", name, json.dumps(args), "--pack", str(archive.resolve()),
            "--site", str(directory), "--identities", str(identities),
            *(["--policy", str(policy)] if policy is not None else []),
            "--network-state", str(temp / "network"),
        ]
        return subprocess.run(command, cwd=temp, env=dict(env, FCS_BEARER_TOKEN=bearer),
                              text=True, capture_output=True, timeout=45)

    return call, token


def call_signed_archives(fcs, archives, site, temp):
    """Dispatch through the production MCP router using only each approved archive."""
    live_site = temp / "standalone-site"
    local = yaml.safe_load(site.read_bytes())
    local["site"]["connections"] = {"connections": {}}
    live_site.write_text(yaml.safe_dump(local))
    actor = "pack-qualification"
    put = "io.tapis.artifacts.put"
    observe = "io.flexserv.backend.vllm.observe"
    config = "io.flexserv.model.catalog.config"
    search = "io.flexserv.model.catalog.search"
    sglang_list = "io.flexserv.backend.sglang.recipes_list"
    sglang_get = "io.flexserv.backend.sglang.recipe_get"
    vllm_get = "io.flexserv.backend.vllm.recipe_get"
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
        (released(archives, "backend"), observe, {}),
        (released(archives, "model"), config, {}),
        (released(archives, "model"), search, {"models": [MODEL], "limit": 1}),
        (released(archives, "backend"), sglang_list, {"query": "Qwen/Qwen3", "limit": 1}),
        (released(archives, "backend"), sglang_get, {"recipe": MODEL}),
        (released(archives, "backend"), vllm_get, {"recipe": MODEL}),
    ]

    workbench_tools = {}
    for group in WORKBENCH_PACKS:
        archive = released(archives, f"workbench-{group}")
        namespace = f"io.flexserv.ui.{group}"
        name = f"{namespace}.catalog.views"
        cases.append((archive, name, {}))
        with ZipFile(archive) as packed:
            manifest = json.loads(packed.read(namespace.replace(".", "/") + "/.skills/gateway-ui/workbench.json"))
            workbench_tools[name] = [view["label"] for view in manifest["views"]]

    rejected_site = temp / "different-publisher"
    trust = local["site"]["pack_trust"]
    _, wrong_publisher = test_signer()
    trust["trusted_publishers"]["TACC"]["ed25519"] = wrong_publisher
    rejected_site.write_text(yaml.safe_dump(local))
    pins = {pack["id"]: pack for pack in trust["approved_packs"]}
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
                engine = name.split(".")[-2]
                asset = owner.replace(".", "/") + f"/{engine}/conf/index.json"
                with ZipFile(archive) as payload:
                    commit = json.loads(payload.read(asset))["source"]["commit"]
                recipe = result["recipe"]
                if (recipe["id"] != MODEL or recipe["engine"] != engine or not recipe["rows"]
                        or result.get("source_commit") != commit or not recipe["source"]
                        or not recipe["variants"] or result["matches"] != [MODEL]):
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
    missing = call(released(archives, "model"), sglang_get, {"recipe": MODEL}, live_site, token)
    if missing.returncode == 0 or "Unknown" not in missing.stderr:
        raise ValueError("Model-only pack unexpectedly served a parsed engine recipe")
    native = call(released(archives, "model"), "io.flexserv.model.assets.query", {}, live_site, token)
    if native.returncode == 0:
        raise ValueError("Public MCP called the internal pack asset reader directly")
    second_page = call(released(archives, "backend"), sglang_list,
                       {"query": "Qwen/Qwen3", "limit": 1, "cursor": 1}, live_site, token)
    if second_page.returncode or not json.loads(second_page.stdout)["items"]:
        raise ValueError("SGLang next cursor did not lead to another recipe row")
    unknown_model = call(released(archives, "backend"), sglang_get,
                         {"recipe": "example/unknown-model"}, live_site, token)
    if not unknown_model.returncode or "no recipe" not in unknown_model.stderr:
        raise ValueError("SGLang recipe lookup did not reject an unknown model with a clear reason")
    signed = released(archives, "model")
    corrupted = temp / ("altered-" + signed.name)
    asset = "io/flexserv/model/catalog/conf/engine_model_index.json"
    with ZipFile(signed) as original, ZipFile(corrupted, "w") as copy:
        for entry in original.infolist():
            data = original.read(entry)
            copy.writestr(entry, data + b"\n" if entry.filename == asset else data)
    rejected = call(corrupted, search, {"models": [MODEL]}, live_site, token)
    if rejected.returncode == 0 or "Digest mismatch" not in rejected.stderr:
        raise ValueError("Signed ZIP verification accepted an altered model index")


def qualify_signed(fcs, roots, archives, publisher_key, temp, export_contracts=None):
    site = temp / "site"
    ceilings = yaml.safe_load((FIXTURE_SITE / "pack-ceilings.yaml").read_text())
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
    write_site(site, {
        "trusted_publishers": {"TACC": {"ed25519": publisher_key}},
        "approved_packs": approved,
    })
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
    document = yaml.safe_load(site.read_text())
    trust = document["site"]["pack_trust"]
    trust["approved_packs"] = [pack for pack in trust["approved_packs"] if pack["id"] != "io.flexserv.model"]
    missing_site.write_text(yaml.safe_dump(document))
    rejected, staged_directory = prepare(missing_site, "unapproved-prepare")
    if rejected.returncode == 0 or any(staged_directory.iterdir()):
        raise ValueError("Preparation published files without approval for every archive")
    archive = released(archives, "tapis")
    def fingerprint(directory):
        report = subprocess.check_output([str(fcs), "pack", "lint", str(archive), "--site", str(directory)])
        return json.loads(report)["policy_hash"]

    second = temp / "different-connection-origin"
    authority = yaml.safe_load(site.read_text())
    authority["site"]["connections"]["connections"]["hf"].update(base_url="https://relay.example", allow=["https://relay.example/"])
    second.write_text(yaml.safe_dump(authority))
    if fingerprint(site) == fingerprint(second):
        raise ValueError("Site policy hash did not bind the changed connection origin")
    bad_site = temp / "invalid-tenant-route"
    policy = yaml.safe_load(site.read_text())
    policy["site"]["connections"]["connections"]["tapis"]["redirects"] = "same_origin"
    bad_site.write_text(yaml.safe_dump(policy))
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
    for planner in ("resources", "layouts", "options"):
        tool = by_name[f"io.flexserv.backend.planner.{planner}"]
        if tool["requires"]:
            raise ValueError(f"{tool['id']} requires primitive authority: {tool['requires']}")
    if export_contracts:
        export_contracts.write_text(json.dumps(tools, indent=2, sort_keys=True) + "\n")



def example_ceilings():
    """The ceilings the examples' own sites grant their packs, by pack id."""
    ceilings = {}
    for site in sorted(REPOSITORY.glob("examples/*/site/Local_site.yaml")):
        trust = yaml.safe_load(site.read_text())["site"]["pack_trust"]
        ceilings.update({entry["id"]: entry["ceiling"] for entry in trust["approved_packs"]})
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
        approved = [{"id": item["id"], "version": item["version"], "sha256": pin, "publisher": item["publisher"],
                     "ceiling": ceilings.get(item["id"], {})} for _, item, pin in official + [(root, document, digest)]]
        write_site(site, {
            "trusted_publishers": {name: {"ed25519": publisher_key} for name in {item["publisher"] for item in approved}},
            "approved_packs": approved,
        })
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
    for key in list(os.environ):
        if key.startswith("FLEXSERV_SITE_"):
            os.environ.pop(key)
    os.environ.update(SELECTION)
    if bool(args.signed_archives) != bool(args.publisher_key):
        parser.error("published archives require --signed-archives and --publisher-key together")
    roots = [args.source / name for name in PACK_ROOTS]
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory).resolve()
        fcs = args.fcs.resolve()
        qualify(fcs, roots, temp)
        reject_cross_engine_workflow(fcs, args.source / "backend", temp)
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
