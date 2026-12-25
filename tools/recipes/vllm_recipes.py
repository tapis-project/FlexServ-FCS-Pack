"""Translate vLLM layers in source order, from broad to specific hardware."""

from pathlib import PurePosixPath
from .coverage import Coverage
from .options import split
from .recipe import Feature, Recipe, Row, Variant
from .vocabulary import UnknownWord, Vocabulary

# Explicitly enumerate both consumed and intentionally omitted source fields.
FIELDS = {
    "recipe": (
        "meta model variants compatible_strategies hardware_overrides features opt_in_features strategy_hardware strategy_overrides",
        "decode_context_parallel default_strategy dependencies guide hardware_notes hardware_opt_in_features kv_cache_strategy_hardware kv_offload_support notes presets strategy_min_gpus troubleshooting",
    ),
    "meta": (
        "title tasks hardware",
        "date_added date_updated default_hardware default_variant description difficulty performance_headline platforms provider related_recipes slug",
    ),
    "model": (
        "base_args base_env model_id min_vllm_version nightly_required architecture context_length",
        "active_parameters default_frontend docker_image flashinfer_autotune install parameter_count smg_grpc supports_dcp",
    ),
    "variant": (
        "extra_args extra_env hardware_overrides min_vllm_version model_id nightly_required precision supported_hardware tp vram_minimum_gb",
        "base_args default_modes description docker_image hub install label precision_hardware supported_features supported_frontends",
    ),
    "strategy": (
        "env extra_args extra_env hardware_overrides tp vllm_args",
        "decode prefill pool_modes router",
    ),
    "feature": (
        "args default_mode description env hardware hardware_overrides modes strategies",
        "companion label",
    ),
    "mode": ("args env hardware hardware_overrides variants", "description label"),
    "override": (
        "extra_args extra_env vram_minimum_gb",
        "install_note docker_entrypoint docker_image docker_run docker_serve_command install",
    ),
    "feature_override": ("args env", ""),
}


def check_fields(block: dict, kind: str, path: str, coverage: Coverage) -> None:
    used, omitted = FIELDS[kind]
    for name in block:
        if name in omitted.split():
            coverage.skip(kind + "." + name, path)
        elif name not in used.split():
            raise UnknownWord(path, name)


def specificity(word: str) -> tuple[int, str]:
    if word == "default":
        return 0, word
    if word in ("nvidia", "amd"):
        return 1, word
    if word in ("hopper", "blackwell", "rubin", "ada"):
        return 2, word
    if word.startswith("arch:"):
        return 3, word
    return 4, word


def layer(when: dict, args: list | None, env: dict | None, source: str) -> list[Row]:
    facts, groups = split("vllm", args or [])
    kept = [word for group in groups for word in group]
    values = {k: str(v) for k, v in (env or {}).items()}
    if not (values or facts or kept):
        return []
    return [Row(when, source, facts or None, kept or None, values or None)]


def variant(block: dict, model: dict) -> Variant:
    overrides = block.get("hardware_overrides") or {}
    sizes = {word: h["vram_minimum_gb"] for word, h in overrides.items() if h and "vram_minimum_gb" in h}
    return Variant(
        checkpoint=block.get("model_id", model["model_id"]),
        precision=block.get("precision"),
        min_gpu_memory_gb=block.get("vram_minimum_gb"),
        min_gpu_memory_gb_by_hardware=sizes or None,
        hardware=block.get("supported_hardware"),
        tp=block.get("tp"),
        min_engine_version=block.get("min_vllm_version", model.get("min_vllm_version")),
        needs_nightly=block.get("nightly_required", model.get("nightly_required")),
    )


def convert(raw: dict, path: str, words: Vocabulary, coverage: Coverage) -> Recipe:
    def check(block: dict, kind: str) -> None:
        check_fields(block, kind, path, coverage)
        for key in ("tp", "hardware", "hardware_overrides", "supported_hardware"):
            if isinstance(block.get(key), (list, dict)):
                words.check(block[key], path)

    def layout(key: str) -> str:
        return words.layout(key, path)

    def overrides(when: dict, block: dict, source: str, feature: bool = False) -> None:
        table = block.get("hardware_overrides") or {}
        for word in sorted(table, key=specificity):
            item = table[word] or {}
            check(item, "feature_override" if feature else "override")
            prefix = "" if feature else "extra_"
            recipe.rows.extend(
                layer(
                    {**when, "hardware": word},
                    item.get(prefix + "args"),
                    item.get(prefix + "env"),
                    f"{source}.{word}",
                )
            )

    check(raw, "recipe")
    model, meta = raw["model"], raw["meta"]
    check(model, "model")
    check(meta, "meta")
    name = str(PurePosixPath(path).relative_to("recipes/models").with_suffix(""))
    by_layout = {layout(k): v for k, v in (raw.get("strategy_hardware") or {}).items()}
    for table in by_layout.values():
        words.check(table, path)
    recipe = Recipe(
        "vllm",
        "layers",
        name,
        {"path": path},
        {},
        title=meta.get("title"),
        tasks=meta.get("tasks"),
        architecture=model.get("architecture"),
        context_length=model.get("context_length"),
        tested_hardware=meta.get("hardware") or {},
        layout_hardware=by_layout,
        layouts=[layout(s) for s in raw["compatible_strategies"]],
        layout_sizes={},
    )
    recipe.rows.extend(layer({}, model.get("base_args"), model.get("base_env"), "model"))
    overrides({}, raw, "hardware_overrides")
    for key, item in raw["variants"].items():
        check(item, "variant")
        recipe.variants[key] = variant(item, model)
        when = {"variant": key}
        recipe.rows.extend(layer(when, item.get("extra_args"), item.get("extra_env"), f"variants.{key}"))
        overrides(when, item, f"variants.{key}.hardware_overrides")
    for key, item in (raw.get("strategy_overrides") or {}).items():
        check(item, "strategy")
        when = {"layout": layout(key)}
        if key == "pd_cluster":
            coverage.skip("layout pd", path)
            continue
        if item.get("tp"):
            recipe.layout_sizes[layout(key)] = item["tp"]
        source = f"strategy_overrides.{key}"
        recipe.rows.extend(layer(when, item.get("vllm_args"), item.get("env"), source))
        recipe.rows.extend(layer(when, item.get("extra_args"), item.get("extra_env"), source))
        overrides(when, item, source + ".hardware_overrides")
    for key, item in (raw.get("features") or {}).items():
        check(item, "feature")
        modes = item.get("modes") or {}
        recipe.features[key] = Feature(
            default=key not in (raw.get("opt_in_features") or []),
            description=item.get("description"),
            modes=list(modes) or None,
            default_mode=item.get("default_mode"),
            hardware=item.get("hardware"),
            layouts=sorted({layout(s) for s in item.get("strategies") or []}) or None,
            mode_hardware={k: m["hardware"] for k, m in modes.items() if m.get("hardware")} or None,
        )
        when = {"feature": key}
        recipe.rows.extend(layer(when, item.get("args"), item.get("env"), f"features.{key}"))
        overrides(when, item, f"features.{key}.hardware_overrides", True)
        for mode, m in modes.items():
            check(m, "mode")
            condition = {**when, "mode": mode}
            if m.get("variants"):
                condition["variant"] = m["variants"]
            source = f"features.{key}.modes.{mode}"
            recipe.rows.extend(layer(condition, m.get("args"), m.get("env"), source))
            overrides(condition, m, source + ".hardware_overrides", True)
    return recipe
