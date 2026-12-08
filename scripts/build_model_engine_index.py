"""Build the model catalog's discovery index and each engine's recipe data."""

import argparse
from collections import defaultdict
import hashlib
from itertools import islice, product
import json
from pathlib import Path
import re
import shlex
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path("packs/model/io/flexserv/model/catalog/conf/model_catalog_config.json")
VLLM_INDEX = Path("packs/vllm/io/flexserv/backend/vllm/deploy/recipe_index/conf/vllm/index.json")
ENGINE_ASSETS = {
    engine: Path(f"packs/{engine}/io/flexserv/backend/{engine}/recipes/conf/recipes.json")
    for engine in ("vllm", "sglang")
}
DISCOVERY_SCHEMA = 2
# The format of both engines' recipes.json; see docs/developer/FORMAT.md.
RECIPE_SCHEMA = 2
VLLM_VARIANT_FIELDS = {
    "label": "label", "precision": "precision", "supported_hardware": "supported_hardware",
    "min_vllm_version": "min_engine_version",
}
SGLANG_REVISION = "297e54fd105e974cdf401e5b4d20253a22c16f90"
REPO_ID = re.compile(r"\w(?:[\w.-]*\w)?/\w(?:[\w.-]*\w)?", re.ASCII)
HF_LINK = re.compile(r"https://huggingface\.co/([\w.-]+/[\w.-]+)(?=[/#?\s)\"'<]|$)", re.ASCII)
HF_DOWNLOAD = re.compile(r"\b(?:hf|huggingface-cli)\s+download\s+['\"]?([\w.-]+/[\w.-]+)", re.ASCII)
SUPPORT_MODEL = re.compile(r"(?:^|[-_/])(?:eagle\d*|speculator|dflash|draft)(?=$|[-_/.])|lora(?:s)?(?=$|[-_/.])", re.I)
SERVE_EXAMPLE = re.compile(r"\b(?:sglang (?:serve|generate)|sglang\.launch_server|sglang_omni\.cli\.cli serve)\b")
QUANT_SUFFIX = re.compile(r"[-_.](?:bf16|fp16|fp8|fp4|nvfp4|mxfp4|mxfp8|gguf|awq|gptq|int[348]|w[48]a\d+)(?:[-_.].*)?$", re.I)
FLAG_KIND = re.compile(r"^--(?:reasoning-parser|tool-call-parser|enable-auto-tool-choice|speculative(?:[-.][\w.-]+)|(?:enable|disable)-lora|lora(?:-[\w-]+)?)$")
MODEL_FLAGS = {"--model", "--model-path"}
HUB_NON_MODELS = {"api", "collections", "datasets", "spaces", "organizations", "models"}

# These names depend on correlated selections in the pinned snippets.
# Keep reviewed tuples instead of expanding all independent branches.
REVIEWED_MODELS = {
    "autoregressive/nemotron3-nano-deployment.jsx": (69, [
        f"nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B-{precision}" for precision in ("BF16", "FP8", "NVFP4")
    ]),
    "configs/OpenMOSS/mova.jsx": (2, ["OpenMOSS-Team/MOVA-360p", "OpenMOSS-Team/MOVA-720p"]),
    "autoregressive/qwen3-deployment.jsx": (295, [
        *(f"Qwen/Qwen3-{size}" for size in ("0.6B", "1.7B", "4B", "8B", "14B", "32B", "30B-A3B", "235B-A22B")),
        *(f"Qwen/Qwen3-{size}-{mode}-2507" for size in ("4B", "30B-A3B", "235B-A22B") for mode in ("Instruct", "Thinking")),
    ]),
    "autoregressive/qwen3-vl-deployment.jsx": (188, [
        f"Qwen/Qwen3-VL-{size}-{mode}" for size in ("2B", "4B", "8B", "32B", "30B-A3B", "235B-A22B")
        for mode in ("Instruct", "Thinking")
    ]),
}


def git(repo, *args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), *args], text=True
    )


def valid_repo(value):
    return (isinstance(value, str) and REPO_ID.fullmatch(value) is not None
            and value.split("/", 1)[0].lower() not in HUB_NON_MODELS)


def unique(rows):
    return list({json.dumps(row, sort_keys=True): row for row in rows}.values())


def read_flags(argv):
    """Read only the selected fields from already tokenized arguments."""
    flags = []
    for word in argv:
        if word.startswith("--"):
            name, eq, value = word.partition("=")
            flags.append((name, [value] if eq else []))
        elif flags:
            flags[-1][1].append(word)
    return flags


def review_options(flags):
    result = defaultdict(list)
    for flag, values in flags:
        if not FLAG_KIND.fullmatch(flag):
            continue
        if flag == "--reasoning-parser":
            kind = "reasoning"
        elif flag in ("--tool-call-parser", "--enable-auto-tool-choice"):
            kind = "tool_calling"
        else:
            kind = "speculative_decoding" if flag.startswith("--speculative") else "lora"
        if flag == "--speculative-config" and len(values) == 1:
            try:
                values = [json.loads(values[0])]
            except (ValueError, TypeError):
                pass
        result[kind].append({"flag": flag, "values": values})
    return dict(result)


def referenced_checkpoints(options):
    """Collect explicit draft and adapter repositories without mistaking paths for IDs."""
    drafts, adapters = set(), []
    for item in options.get("speculative_decoding", []):
        flag, values = item["flag"], item["values"]
        if flag == "--speculative-config":
            model_ids = [value.get("model") for value in values if isinstance(value, dict)]
        elif flag in ("--speculative-config.model", "--speculative-draft-model-path", "--speculative-model"):
            model_ids = values
        else:
            continue
        drafts.update(value for value in model_ids if valid_repo(value))
    for item in options.get("lora", []):
        flag = item["flag"]
        if flag not in ("--lora-modules", "--lora-path", "--lora-paths"):
            continue
        for value in item["values"]:
            name, separator, path = value.partition("=")
            if value.startswith("{"):
                try:
                    mapping = json.loads(value)
                    name, path = mapping.get("name"), mapping.get("path")
                    separator = "=" if name else ""
                except (ValueError, AttributeError):
                    continue
            elif not separator:
                path = value
            if valid_repo(path):
                adapters.append({"flag": flag, "model_id": path, **({"name": name} if separator else {})})
    return sorted(drafts), unique(adapters)


def option_record(features, conditions=None, evidence=None, effect=None):
    """One group of reviewed flags in the format both engines share."""
    drafts, adapters = referenced_checkpoints(features)
    return {
        "features": features,
        **({"conditions": conditions} if conditions else {}),
        **({"evidence": evidence} if evidence else {}),
        **({"effect": effect} if effect else {}),
        **({"draft_model_ids": drafts} if drafts else {}),
        **({"lora_adapters": adapters} if adapters else {}),
    }


def add_options(target, flags, conditions=None, evidence=None, effect=None):
    features = review_options(flags)
    if features:
        target.append(option_record(features, conditions, evidence, effect))


def yaml_options(value, path=()):
    """Keep argument groups at the recipe field where each one is declared."""
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from yaml_options(item, (*path, str(index)))
        return
    if not isinstance(value, dict):
        return
    for key, item in value.items():
        scope = (*path, str(key))
        if key in ("args", "base_args", "extra_args", "append_args", "add_args", "remove_args") and isinstance(item, list):
            if all(isinstance(word, str) for word in item):
                flags = read_flags(item)
                if any(FLAG_KIND.fullmatch(flag) for flag, _ in flags):
                    conditions = {field: value[field] for field in ("variants", "hardware", "supported_hardware", "when", "select")
                                  if isinstance(value.get(field), (list, dict))}
                    yield flags, ".".join(scope), conditions
        elif isinstance(item, (dict, list)):
            yield from yaml_options(item, scope)


def load_vllm(pack, repo):
    """Use the shipped recipe/variant index to locate each exact pinned YAML."""
    index_bytes = (pack / VLLM_INDEX).read_bytes()
    index = json.loads(index_bytes)
    commit = index["source"]["commit"]
    if git(repo, "rev-parse", "--verify", commit + "^{commit}").strip() != commit:
        raise ValueError("the Pack's vLLM index must name a full source commit")
    variants = defaultdict(dict)
    for checkpoint, entries in index["checkpoint_index"].items():
        for entry in entries:
            variants[entry["recipe"]][entry["variant"]] = checkpoint
    models = {}
    for recipes in index["providers"].values():
        for row in recipes:
            model_id = row["id"]
            text = git(repo, "show", f"{commit}:{row['recipe']}")
            recipe = yaml.safe_load(text)
            primary = recipe.get("model", {}).get("model_id", model_id)
            if model_id.casefold() in models or not valid_repo(model_id) or not valid_repo(primary):
                raise ValueError(f"unexpected base model id in vLLM index: {model_id}, {primary}")
            choices = []
            for key, item in sorted(recipe.get("variants", {}).items()):
                checkpoint = item.get("model_id", primary)
                if variants[model_id].get(key) != checkpoint.casefold():
                    raise ValueError(f"vLLM variant differs from published index: {model_id}:{key}")
                choices.append({"id": key, "model_id": checkpoint, **{
                    name: item[field] for field, name in VLLM_VARIANT_FIELDS.items() if field in item
                }})
            if {entry["id"] for entry in choices} != set(row["variant_keys"]):
                raise ValueError(f"vLLM variant set differs from published index: {model_id}")
            options = []
            for group, scope, conditions in yaml_options(recipe):
                add_options(options, group, conditions, {"field": scope},
                            "remove" if scope.endswith(".remove_args") else None)
            models[model_id.casefold()] = (model_id, {
                "source": row["recipe"], "pages": [], "label": row["display_name"], "tasks": row["tasks"],
                "default_model_id": primary, "variants": choices, "options": options,
            })
    if len(models) != index["counts"]["recipes"]:
        raise ValueError("vLLM model count differs from published index")
    return models, index["checkpoint_index"], {
        "commit": commit, "pack_index": VLLM_INDEX.as_posix(), "pack_index_sha256": hashlib.sha256(index_bytes).hexdigest(),
    }


def shell_words(text):
    try:
        return shlex.split(re.sub(r"\\\s*\n", " ", text), comments=False)
    except ValueError:
        # Fragments can contain a surrounding quote; retain only individual
        # literal flag strings for which the lexer has a complete token.
        return []


def snippet_options(snippet):
    """Project finite alternatives as observations, never as a combined command."""
    options, model_flags = [], []
    for row in snippet["flag_groups"]:
        tokens = {token for value in row["literal_models"] for token in shell_words(value)}
        choices = (tokens or ["{{dynamic}}"] for tokens in row["tokens"])
        for alternative in islice(product(*choices), 64):
            flags = read_flags([word for token in alternative for word in shell_words(token)])
            for flag, values in flags:
                if flag in MODEL_FLAGS and values and valid_repo(values[0]):
                    model_id = values[0]
                    literal = model_id in tokens or f"{flag}={model_id}" in tokens
                    model_flags.append({"model_id": model_id, "line": row["line"], **({} if literal else {"derived": True})})
            add_options(options, flags, {"expression": row["when"]} if "when" in row else None, {"lines": [row["line"]]})
    # The same flags under the same condition are one option stated on several lines.
    by_options = {}
    for item in options:
        line = item.pop("evidence")["lines"][0]
        digest = json.dumps(item, sort_keys=True)
        by_options.setdefault(digest, (item, set()))[1].add(line)
    return [option_record(item["features"], item.get("conditions"), {"lines": sorted(lines)})
            for item, lines in by_options.values()], model_flags


def page_models(text, page, use_late_links=False):
    """Use model repository links and explicit Hub download commands."""
    # End at serving/benchmark sections. Later links often name draft models,
    # datasets, comparison baselines, or links to unrelated documentation.
    intro = re.split(r"(?im)^#{1,2}\s+(?:\d+\.\s*)?(?:deployment|installation|benchmark|usage|launch|performance|quick\s*start)\b", text, maxsplit=1)[0]
    links = text if use_late_links else intro
    return [{"model_id": match.group(1), "source": page, "line": text.count("\n", 0, match.start()) + 1}
            for matches in (HF_LINK.finditer(links), HF_DOWNLOAD.finditer(text)) for match in matches
            if valid_repo(match.group(1)) and not SUPPORT_MODEL.search(match.group(1))]


def cookbook_examples(text, page):
    """Extract contiguous, literal launch examples authored directly in MDX."""
    rows, pending = [], []
    start = 0
    for line, content in enumerate(text.splitlines(), 1):
        if not pending:
            if not SERVE_EXAMPLE.search(content) or content.lstrip().startswith(("#", "//")):
                continue
            start = line
        pending.append(content.rstrip().removesuffix("\\"))
        if content.rstrip().endswith("\\"):
            continue
        flags = read_flags(shell_words(" ".join(pending)))
        pending.clear()
        options = []
        add_options(options, flags, evidence={"lines": [start]})
        for flag, values in flags:
            if flag in MODEL_FLAGS and values and valid_repo(values[0]):
                rows.append(({"model_id": values[0], "source": page, "line": start}, options))
    return rows


def cookbook_reference_options(text, page):
    """Keep Hub IDs named alongside a draft flag or in a LoRA section."""
    options, lora_section = [], False
    for line, content in enumerate(text.splitlines(), 1):
        if re.match(r"^#{1,6}\s", content):
            lora_section = "lora" in content.lower()
        flag = next((name for name in ("--lora-paths", "--lora-path", "--speculative-draft-model-path")
                     if re.search(rf"{name}(?![\w-])", content)), None)
        for link in HF_LINK.finditer(content):
            model_id = link.group(1)
            if not valid_repo(model_id) or not SUPPORT_MODEL.search(model_id):
                continue
            model_flag = flag
            if not model_flag and lora_section and "lora" in model_id.lower() and page.startswith("docs/cookbook/diffusion/"):
                model_flag = "--lora-path"
            if model_flag:
                add_options(options, [(model_flag, [model_id])], evidence={"source": page, "lines": [line]})
    return options


def model_group(model_id, candidates, models, aliases):
    """Join exact IDs or explicit unambiguous recipe variants before quantized siblings."""
    key = model_id.casefold()
    if key in models:
        return key
    owners = {row["recipe"].casefold() for row in aliases.get(key, [])}
    if len(owners) == 1:
        return next(iter(owners))
    if owners:
        return key
    suffix = QUANT_SUFFIX.search(key.split("/", 1)[1])
    if suffix:
        owner, leaf = key.split("/", 1)
        repo = leaf[:suffix.start()]
        exact = f"{owner}/{repo}"
        if exact in models:
            return exact
        parents = [name for name in candidates if name.split("/", 1)[1] == repo]
        if len(parents) == 1:
            return model_group(parents[0], candidates, models, aliases)
    return key


def sglang_variant(row):
    """A cookbook model reference as a variant: its selector is its id, the rest is evidence."""
    evidence = {field: row[field] for field in ("source", "line", "derived", "reviewed_template") if field in row}
    return {
        "model_id": row["model_id"],
        **({"id": row["selector"]} if row.get("selector") else {}),
        **({"evidence": evidence} if evidence else {}),
    }


def load_sglang(repo, revision, models, aliases):
    if git(repo, "rev-parse", "--verify", revision + "^{commit}").strip() != revision:
        raise ValueError("the SGLang revision must be a full commit SHA")
    raw = json.loads(subprocess.check_output(
        ["node", str(ROOT / "scripts/read_sglang_cookbook.mjs"), str(repo), revision], text=True
    ))
    pages = {page: git(repo, "show", f"{revision}:{page}") for page in raw["cookbook_pages"]}
    examples = {page: cookbook_examples(text, page) for page, text in pages.items()}
    page_options = {page: cookbook_reference_options(text, page) for page, text in pages.items()}
    confirmed = set(models) | set(aliases)
    confirmed.update(row["model_id"].casefold() for records in examples.values() for row, _ in records)
    indexed, unresolved = defaultdict(list), []
    scanned = []
    for snippet in raw["rows"]:
        source = snippet["path"]
        options, flagged = snippet_options(snippet)
        options.extend(option for page in snippet["pages"] for option in page_options[page])
        direct = [row for row in [*snippet["candidates"], *flagged] if valid_repo(row["model_id"])]
        line, reviewed = REVIEWED_MODELS.get(source.removeprefix("docs/src/snippets/"), (0, []))
        direct.extend({"model_id": model_id, "line": line, "reviewed_template": True} for model_id in reviewed)
        has_literal = any(not row.get("derived") for row in direct)
        page_refs = [row for page in snippet["pages"]
                     for row in page_models(pages[page], page, not has_literal)]
        page_refs.extend(row for page in snippet["pages"] for row, _ in examples[page])
        confirmed.update(row["model_id"].casefold() for row in [*direct, *page_refs] if not row.get("derived"))
        scanned.append((snippet, options, direct, page_refs))
    for snippet, options, direct, page_refs in scanned:
        observed = {value.casefold() for option in options for value in option.get("draft_model_ids", [])}
        observed.update(row["model_id"].casefold() for option in options for row in option.get("lora_adapters", []))
        choices = {}
        for row in [*direct, *page_refs]:
            key = row["model_id"].casefold()
            if (row.get("derived") and (key not in confirmed or key in observed)
                    or row.get("source") and key in observed):
                continue
            choices.setdefault((key, row.get("selector")), row)
        by_id = {key for key, _ in choices}
        groups = defaultdict(list)
        for (key, _), row in choices.items():
            group = model_group(row["model_id"], by_id, models, aliases)
            if not row.get("selector") and any(candidate == key and selector for candidate, selector in choices):
                continue
            groups[group].append(row)
        for key, variants in groups.items():
            indexed[key].append({
                "source": snippet["path"], "pages": snippet["pages"],
                **({"supplementary": True} if snippet["supplementary"] else {}),
                "variants": [sglang_variant(row) for row in variants], "options": options,
            })
        if not groups and not snippet["supplementary"]:
            unresolved.append(snippet["path"])
    # A few cookbook pages provide only shell examples and have no JSX widget.
    snippet_pages = {page for snippet in raw["rows"] for page in snippet["pages"]}
    for page, records in examples.items():
        if page in snippet_pages or not records:
            continue
        ids = {row["model_id"].casefold() for row, _ in records}
        groups = defaultdict(list)
        for row, options in records:
            groups[model_group(row["model_id"], ids, models, aliases)].append((row, options))
        for key, selected in groups.items():
            variants = {row["model_id"].casefold(): row for row, _ in selected}
            indexed[key].append({"source": page, "pages": [],
                                 "variants": [sglang_variant(row) for row in variants.values()],
                                 "options": unique([option for _, opts in selected for option in opts] + page_options[page])})
    return indexed, {"commit": revision, "snippet_root": "docs/src/snippets",
                      "snippet_files": raw["snippet_files"], "recipe_sources_scanned": len(raw["rows"]),
                      "cookbook_pages_scanned": len(pages),
                      "unresolved_model_sources": unresolved}


def with_auxiliary(recipe):
    """List once, after the variants, every draft model and LoRA adapter the options name."""
    named = [(value, "draft_model") for option in recipe["options"] for value in option.get("draft_model_ids", [])]
    named += [(row["model_id"], "lora_adapter") for option in recipe["options"] for row in option.get("lora_adapters", [])]
    auxiliary = [{"model_id": model_id, "role": role} for model_id, role in dict.fromkeys(named)]
    if not auxiliary:
        return recipe
    options = recipe.pop("options")
    return {**recipe, "auxiliary": auxiliary, "options": options}


def build(pack, vllm_source, sglang_source, sglang_rev):
    vllm, aliases, vllm_provenance = load_vllm(pack, vllm_source)
    sglang, sglang_provenance = load_sglang(sglang_source, sglang_rev, vllm, aliases)
    models, publisher_candidates = {}, set()
    sources = {"vllm": vllm_provenance, "sglang": sglang_provenance}
    engines = {
        engine: {"schema_version": RECIPE_SCHEMA, "engine": engine, "source": source, "models": {}}
        for engine, source in sources.items()
    }
    for key in sorted(vllm.keys() | sglang.keys()):
        sgl = sglang.get(key, [])
        canonical = vllm[key][0] if key in vllm else next(
            row["model_id"] for recipe in sgl for row in recipe["variants"] if row["model_id"].casefold() == key
        )
        recipes = {"vllm": [vllm[key][1]] if key in vllm else [], "sglang": sgl}
        models[canonical] = {
            engine: {"recipe_id": canonical} if rows else {} for engine, rows in recipes.items()
        } | {
            "mistralrs": {}, "llama.cpp": {},
        }
        for engine, rows in recipes.items():
            if rows:
                engines[engine]["models"][canonical] = {"recipes": [with_auxiliary(dict(row)) for row in rows]}
        if key in vllm or any(not recipe.get("supplementary") for recipe in sgl):
            publisher_candidates.add(canonical.split("/", 1)[0].casefold())
    catalog = {
        "schema_version": DISCOVERY_SCHEMA,
        "sources": {engine: {"commit": source["commit"]} for engine, source in sources.items()},
        "counts": {"models": len(models), "vllm": len(vllm), "sglang": len(sglang),
                   "both": len(vllm.keys() & sglang.keys())},
        "publisher_candidates": sorted(publisher_candidates), "models": models,
    }
    return catalog, engines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=ROOT, help="FlexServ-FCS-Pack checkout")
    parser.add_argument("--vllm-recipes", type=Path, default=ROOT.parent / "vllm-recipes")
    parser.add_argument("--sglang", type=Path, default=ROOT.parent / "sglang")
    parser.add_argument("--sglang-revision", default=SGLANG_REVISION)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = args.pack / CONFIG_PATH
    reference = json.loads(config.read_bytes())["engine_model_index"]
    if reference != {"file": "engine_model_index.json", "schema_version": DISCOVERY_SCHEMA}:
        raise SystemExit("Model Catalog's index schema reference does not match")
    catalog, engines = build(args.pack, args.vllm_recipes, args.sglang, args.sglang_revision)
    outputs = {config.with_name(reference["file"]): catalog}
    outputs.update({args.pack / path: engines[engine] for engine, path in ENGINE_ASSETS.items()})
    stale = []
    for path, document in outputs.items():
        data = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    if stale:
        raise SystemExit("Generated files are out of date:\n" + "\n".join(map(str, stale)))
    print(json.dumps(catalog["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
