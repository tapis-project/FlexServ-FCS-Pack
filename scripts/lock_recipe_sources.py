#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["PyYAML==6.0.3", "rfc8785==0.1.4"]
# ///
"""Pin the reviewed vllm-recipes Git blobs consumed by FCS's native recipe tools."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess

import yaml
import rfc8785


class RecipeLoader(yaml.SafeLoader):
    """YAML 1.2 core booleans and date strings, matching serde_yaml_ng's JSON values."""


RecipeLoader.yaml_implicit_resolvers = {
    key: [(tag, expression) for tag, expression in rules
          if tag not in ("tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:bool")]
    for key, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
RecipeLoader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))


def lock(repository, revision):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repository), *args])

    commit = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    if commit != revision:
        raise ValueError("supply the full reviewed commit SHA")
    paths = git("ls-tree", "-r", "--name-only", "-z", commit, "models", "strategies", "taxonomy.yaml")
    files, documents, models, aliases = {}, {}, {}, {}
    for raw in sorted(paths.split(b"\0")):
        path = raw.decode()
        if not path.endswith(".yaml"):
            continue
        data = git("show", commit + ":" + path)
        files[path] = hashlib.sha256(data).hexdigest()
        recipe = yaml.load(data, Loader=RecipeLoader)
        documents[path] = hashlib.sha256(rfc8785.dumps(recipe)).hexdigest()
        if path.startswith("models/"):
            name = path[len("models/"):-len(".yaml")]
            models[name] = path
            ids = {recipe.get("model", {}).get("model_id")}
            ids.update(v.get("model_id") for v in (recipe.get("variants") or {}).values() if isinstance(v, dict))
            for alias in ids - {None, name}:
                aliases.setdefault(alias, []).append(path)
    for alias, entries in aliases.items():
        if alias not in models and len(set(entries)) == 1:
            models[alias] = entries[0]
    return {"source_sha": commit, "files": files, "documents": documents, "models": models}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(lock(args.repository, args.revision), indent=2, sort_keys=True) + "\n")
