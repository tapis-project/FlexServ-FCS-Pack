"""Compare with exported argument lists, falling back to marked recipe fixtures."""

from collections.abc import Iterator
from .coverage import Coverage
from .options import groups
from .recipe import Recipe


def arguments(recipe: Recipe) -> Iterator[list[str]]:
    for row in recipe.rows:
        for tokens in [row.args or [], *(row.feature_args or {}).values()]:
            yield from groups(tokens)


def unknown_options(recipe: Recipe, spec: dict) -> list[str]:
    names = {g[0].split(".")[0].replace("_", "-") for g in arguments(recipe)}
    return sorted(names - spec["options"].keys() - spec.get("aliases", {}).keys())


def fixture(recipes: list[Recipe], version: str, engine: dict) -> dict:
    kinds = ["flag", "scalar", "repeatable", "json"]
    options = {}
    for recipe in recipes:
        for name, *values in arguments(recipe):
            key = name.split(".")[0].replace("_", "-")
            index = 3 if "." in name or (values and values[0].startswith("{")) else min(len(values), 2)
            options[key] = kinds[max(index, kinds.index(options.get(key, "flag")))]
    for field in ("host_option", "port_option", "context_option", "served_name_option", "model_option"):
        if field in engine:
            options[engine[field]] = "scalar"
    for item in [
        engine["across"],
        *engine["layouts"].values(),
        *(v["across"] for v in engine["layouts"].values() if "across" in v),
    ]:
        for field in ("options", "worker_options"):
            options.update(dict.fromkeys(item.get(field, {}), "scalar"))
        for field in ("flags", "worker_flags"):
            options.update(dict.fromkeys(item.get(field, []), "flag"))
    options.update(dict.fromkeys(engine.get("always_flags", []), "flag"))
    return {
        "schema_version": 1,
        "made_on": "recipes only",
        "arguments": {"version": version, "options": options, "aliases": {}},
        "models": {},
    }


def preset_options(block: object) -> set[str]:
    """Audit even optional presets that the planner cannot apply."""
    names = set()
    if isinstance(block, dict):
        for key, item in block.items():
            if key == "args" and isinstance(item, list):
                names.update(
                    word.partition("=")[0].partition(".")[0].replace("_", "-")
                    for word in item
                    if isinstance(word, str) and word.startswith("--")
                )
            else:
                names.update(preset_options(item))
    return names


def check_presets(documents: dict, spec: dict, coverage: Coverage) -> None:
    for name, document in documents.items():
        flags = preset_options(document.get("presets"))
        for flag in sorted(flags - spec["options"].keys() - spec.get("aliases", {}).keys()):
            coverage.skip("unknown preset option " + flag, name)
