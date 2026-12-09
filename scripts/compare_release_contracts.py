#!/usr/bin/env python3
"""Check a signed release's FCS tool schemas and installed program argument spec against its predecessor."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def prior_release(releases, current, published_at=None):
    """Choose the newest earlier contract release, including prereleases and excluding drafts."""
    prior = [r for r in releases if not r["draft"] and r["tag_name"].startswith("pack-v")
             and r["tag_name"] != current and (published_at is None or r["published_at"] < published_at)
             and any(a["name"] == "tool-contracts.json" for a in r["assets"])]
    return max(prior, key=lambda r: (r["published_at"], r["id"]), default=None)


def baseline(repo, release, name, directory):
    asset = next(a for a in release["assets"] if a["name"] == name)
    digest = asset.get("digest", "")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError(f"missing GitHub asset digest for {name}")
    path = directory / name
    with path.open("wb") as stream:
        subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                        f"repos/{repo}/releases/assets/{int(asset['id'])}"], stdout=stream, check=True)
    if "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"earlier {name} disagrees with its release digest")
    return path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fcs", type=Path, required=True)
    cli.add_argument("--assets", type=Path, required=True)
    cli.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"), required=False)
    cli.add_argument("--tag", default=os.environ.get("GITHUB_REF_NAME"), required=False)
    args = cli.parse_args()
    if not args.repo or not args.tag:
        cli.error("missing target repository or tag")
    pages = json.loads(subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", f"repos/{args.repo}/releases?per_page=100"]))
    releases = [r for page in pages for r in page]
    current = next((r for r in releases if r["tag_name"] == args.tag and not r["draft"]), {})
    prev = prior_release(releases, args.tag, current.get("published_at"))
    spec = json.loads((args.assets / "vllm-args.json").read_bytes())
    current_contracts = args.assets / "tool-contracts.json"
    contracts = json.loads(current_contracts.read_bytes())
    if not contracts or not spec["options"]:
        raise ValueError("empty release contract")
    report = {"previous_release": prev["tag_name"] if prev else None, "vllm_version": spec["version"]}
    if prev:
        with tempfile.TemporaryDirectory() as tmp:
            earlier = Path(tmp)
            contract = baseline(args.repo, prev, "tool-contracts.json", earlier)
            subprocess.run([str(args.fcs), "schema", "diff", str(contract), str(current_contracts)], check=True)
            prior_spec = json.loads(baseline(args.repo, prev, "vllm-args.json", earlier).read_bytes())
            if prior_spec["version"] == spec["version"] and prior_spec != spec:
                raise ValueError("vLLM argument spec changed for the same installed version")
    (args.assets / "contract-diff.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
