"""Convert complete cookbook commands and account for every option in order."""

import re
import shlex
from .coverage import Coverage
from .options import groups, FEATURE, MANAGED, split
from .recipe import Feature, Recipe, Row, Variant
from .vocabulary import Vocabulary, UnknownWord


def command(cell: dict, coverage: Coverage) -> tuple[list[str], dict] | None:
    source = cell["config"]
    if (
        not cell["pages"][0].startswith("docs/cookbook/autoregressive/")
        or cell.get("redirect")
        or not cell.get("command")
    ):
        coverage.skip("other page or banner", source)
        return None
    text = re.sub(r"(?m)^#.*$", "", cell["command"]).replace("\\\n", " ")
    if cell["pd"] or "--disaggregation-mode" in text:
        coverage.skip("layout pd", source)
        return None
    head, sep, tail = text.partition("sglang serve")
    if not sep:
        head, sep, tail = text.partition("python3 -m sglang.launch_server")
    if not sep:
        raise UnknownWord(source, "command")
    environment = dict(w.split("=", 1) for w in shlex.split(head) if "=" in w)
    return shlex.split(tail), environment


def partition(tokens: list[str]) -> tuple[dict, list[str], dict]:
    """Use the original positions to verify reconstruction even for repeated options."""
    facts, kept = split("sglang", tokens)
    plain = []
    features = {}
    grouped = groups(tokens)
    positions = {}
    original = []
    for group in grouped:
        name = group[0]
        target = "managed" if name in MANAGED["sglang"] else "plain"
        if target == "plain":
            for feature, pattern in FEATURE:
                if pattern.match(name):
                    target = feature
                    break
        positions.setdefault(target, []).append(len(original))
        original.append(group)
        if target == "plain":
            plain.extend(group)
        elif target != "managed":
            features.setdefault(target, []).extend(group)
    removed = [g for g in grouped if g[0] in MANAGED["sglang"]]
    pieces = {
        "managed": removed,
        "plain": groups(plain),
        **{key: groups(value) for key, value in features.items()},
    }
    ordered = [
        (i, g) for key, indices in positions.items() for i, g in zip(indices, pieces[key], strict=True)
    ]
    if [g for _, g in sorted(ordered)] != original or [
        g for g in original if g[0] not in MANAGED["sglang"]
    ] != kept:
        raise ValueError("The recipe did not preserve all the original command options.")
    return facts, plain, features


def convert(cells: list[dict], words: Vocabulary, coverage: Coverage) -> list[Recipe]:
    models = {}
    for cell in cells:
        for key in set(cell) - set(
            "config pages match hw model nodes verified pd redirect command".split()
        ):
            raise UnknownWord(cell["config"], key)
        parsed = command(cell, coverage)
        if not parsed:
            continue
        tokens, environment = parsed
        facts, plain, features = partition(tokens)
        if any(re.search(r"<[\w-]+>|{{", t) for g in [plain, *features.values()] for t in g) or any(
            "<" in v for v in environment.values()
        ):
            coverage.skip("placeholder left", cell["config"])
            continue
        words.check([cell["hw"]], cell["config"])
        name = cell["model"]
        model = models.setdefault(
            name, Recipe("sglang", "one", name, {"pages": []}, {"default": Variant(name)})
        )
        model.source["pages"] = sorted(set(model.source["pages"]) | {cell["pages"][0]})
        for key in features:
            model.features.setdefault(key, Feature(key in ("tool_calling", "reasoning")))
        match = cell["match"]
        condition = {"hardware": cell["hw"]}
        if match.get("strategy"):
            condition["goal"] = match["strategy"]
        source = cell["config"] + "#" + "&".join(f"{k}={v}" for k, v in match.items())
        model.rows.append(
            Row(
                condition,
                source,
                {**facts, "nodes": cell["nodes"]},
                plain,
                environment or None,
                features or None,
                cell["verified"],
            )
        )
    return list(models.values())
