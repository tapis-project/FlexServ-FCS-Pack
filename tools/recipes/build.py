"""Rebuild the two engine namespaces from pinned commits, or compare without writing."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
from scripts.build_model_engine_index import discovery, CONFIG_PATH
from tools.recipes.vllm_source import UniqueLoader, json_value
from tools.recipes import sources, vocabulary, vllm_recipes, sglang_recipes, versions
from tools.recipes.coverage import Coverage
from tools.recipes.recipe import Recipe, encode, to_json

HERE = Path(__file__).resolve().parent
PACK = ROOT / "packs/backend/io/flexserv/backend"


def engine_files(recipes: list[Recipe], pin: dict, coverage: Coverage) -> dict[Path, bytes]:
    engine = recipes[0].engine
    folder = PACK / engine / "conf"
    path = folder / "versions" / (pin["version"] + ".json")
    version = json.loads(path.read_bytes()) if path.exists() else {}
    result = {}
    if version.get("made_on", "recipes only") == "recipes only":
        version = versions.fixture(
            recipes, pin["version"], yaml.safe_load((folder / "engine.yaml").read_bytes())
        )
        result[path] = encode(version)
    if version["arguments"]["version"] != pin["version"]:
        raise ValueError("The engine version differs from the pinned version.")
    index = {}
    for recipe in recipes:
        if not re.fullmatch(r"[\w-][\w.-]*(?:/[\w-][\w.-]*)*", recipe.id) or recipe.id in index:
            raise ValueError(f"Invalid or repeated recipe ID {recipe.id!r}.")
        index[recipe.id] = {
            "title": recipe.title or recipe.id,
            "checkpoints": sorted({v.checkpoint for v in recipe.variants.values()}),
        }
        result[folder / "recipes" / (recipe.id + ".json")] = to_json(recipe)
        for flag in versions.unknown_options(recipe, version["arguments"]):
            coverage.skip("unknown option " + flag, recipe.id)
    result[folder / "index.json"] = encode(
        {"schema_version": 3, "engine": engine, "source": {"commit": pin["commit"]}, "recipes": index}
    )
    print(engine, len(recipes), "recipes,", sum(len(r.rows) for r in recipes), "rows,", version["made_on"])
    return result


def generate(args: argparse.Namespace) -> dict[Path, bytes]:
    pins = yaml.safe_load((HERE / "sources.yaml").read_bytes())
    words = vocabulary.load(args.vocabulary)
    outputs = {PACK / "conf/hardware.json": encode(vocabulary.hardware_json(words))}
    reports = {}
    coverage = Coverage()
    recipes = []
    documents = {}
    for name, data in sorted(
        sources.read_tree(args.vllm, pins["vllm"]["commit"], "recipes/models").items()
    ):
        if not name.endswith(".yaml"):
            continue
        document = json_value(yaml.load(data, Loader=UniqueLoader))
        recipe = vllm_recipes.convert(document, name, words, coverage)
        documents[recipe.id] = document
        recipe.source["sha256"] = hashlib.sha256(data).hexdigest()
        recipes.append(recipe)
    outputs.update(engine_files(recipes, pins["vllm"], coverage))
    version_file = PACK / "vllm/conf/versions" / (pins["vllm"]["version"] + ".json")
    if version_file.is_file():
        exported = json.loads(version_file.read_bytes())
        if exported["made_on"] != "recipes only":
            versions.check_presets(documents, exported["arguments"], coverage)
    reports["vllm"] = {"counts": dict(coverage.counts), "examples": coverage.examples}
    coverage = Coverage()
    cells = sources.cells(args.sglang, pins["sglang"]["commit"])
    cookbook = sglang_recipes.convert(cells, words, coverage)
    outputs.update(engine_files(cookbook, pins["sglang"], coverage))
    reports["sglang"] = {"counts": dict(coverage.counts), "examples": coverage.examples}
    catalog, details = discovery(documents, args.sglang, pins)
    for engine, detail in details.items():
        outputs[PACK / engine / "conf/discovery.json"] = encode(detail)
    print("Discovery", catalog["counts"])
    outputs[(ROOT / CONFIG_PATH).with_name("engine_model_index.json")] = (
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    outputs[HERE / "coverage.json"] = encode(reports)
    return outputs


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vllm", type=Path, default=ROOT.parent / "vllm")
    parser.add_argument("--sglang", type=Path, default=ROOT.parent / "sglang")
    parser.add_argument("--vocabulary", type=Path, default=HERE / "vocabulary.yaml")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    outputs = generate(args)
    stale = set(PACK.glob("*/conf/recipes/**/*.json")) - outputs.keys()
    for path, data in outputs.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.add(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    from scripts.package_pack import refresh, check

    for root in (ROOT / "packs/backend",ROOT / "packs/model"):
        if args.check:
            check(root)
        else:
            refresh(root)
    for path in sorted(stale):
        print("Stale recipe asset:", path.relative_to(ROOT), file=sys.stderr)
    return int(bool(stale))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
