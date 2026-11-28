#!/usr/bin/env python3
"""Build the hardware index and the model index for a vllm-recipes checkout.

Usage:
    python3 build_recipe_index.py --recipes ../../../vllm-recipes --out generated/

Writes:
    hardware.json      vendor -> architecture (sm / gfx+cdna / xe) -> recipe profiles,
                       concrete SKUs, recipe selector keys and how many recipes
                       reference each key.
    vllm/index.json    provider -> models, each with its checkpoints, variants,
                       YAML path and per-architecture strategy/profile eligibility
                       (format of DESIGN.md "Index and selection"), plus a
                       checkpoint_index multimap (checkpoint -> recipe/variant).

Eligibility is a static port of these vllm-recipes predicates
(src/lib/command-synthesis.js): isPrecisionCompatible, isHardwareSupported,
isVariantHardwareSupported, the restricted-profile gate (recipe-render.js),
effectiveCompatibleStrategies, isStrategySupportedOnHardware,
isStrategyReachable and fitsSingleNode. It reads models/**/*.yaml of the
given root only (not the assembled multi-source channel); point --recipes at
.content/latest after `node scripts/assemble-content.mjs` to index that.
The index says a recipe *declares* a combination; it does not render argv.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import yaml

MAX_NODES = 16  # command-synthesis.js MAX_NODES
PRECISION_CONSTRAINTS = {  # command-synthesis.js PRECISION_HARDWARE_CONSTRAINTS
    "nvfp4": {"brand": "NVIDIA", "generation": ["blackwell", "rubin"]},
    "fp4": {"brand": "NVIDIA", "generation": ["blackwell", "rubin"]},
}


# ---------------------------------------------------------------- source ---

def git_rev(root: Path) -> str | None:
    try:
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def load_yaml(path: Path):
    with path.open() as f:
        return yaml.safe_load(f)


# ----------------------------------------------------------- arch lookup ---

def build_arch_resolver(arch_map: dict, profiles: dict):
    """Return profile_id -> (vendor_key, arch_key, family)."""
    by_compute = {}
    for vkey, v in arch_map["vendors"].items():
        for akey, a in v["archs"].items():
            by_compute[(v["brand"], akey)] = (vkey, akey, a["family"])
    out = {}
    for pid, p in profiles.items():
        if pid in arch_map.get("profile_arch", {}):
            m = arch_map["profile_arch"][pid]
            a = arch_map["vendors"][m["vendor"]]["archs"][m["arch"]]
            out[pid] = (m["vendor"], m["arch"], a["family"])
        elif p.get("compute_arch") and (p["brand"], p["compute_arch"]) in by_compute:
            out[pid] = by_compute[(p["brand"], p["compute_arch"])]
        else:
            out[pid] = (p["brand"].lower(), f"unmapped:{p.get('compute_arch') or p.get('generation')}", None)
    return out


def index_key(vendor: str, arch: str, family: str | None) -> str:
    """Model-index architecture key: NVIDIA sm*, AMD cdna*/rdna*, Intel xe*, else scope."""
    return family if vendor == "amd" and family else arch


# ------------------------------------------------- renderer predicate port ---

def hw_keyed(m, prof, pid):
    if not isinstance(m, dict):
        return None
    gen = prof.get("generation")
    gen = gen[0] if isinstance(gen, list) else gen
    brand = (prof.get("brand") or "").lower()
    for k in (pid, gen, brand, "default"):
        if k and k in m and m[k] is not None:
            return m[k]
    return None


def precision_ok(prof, variant):
    c = variant.get("precision_hardware") or PRECISION_CONSTRAINTS.get(variant.get("precision"))
    if not c:
        return True
    if c.get("brand") and prof.get("brand") != c["brand"]:
        return False
    if c.get("generation"):
        gens = prof.get("generation")
        gens = gens if isinstance(gens, list) else [gens]
        want = c["generation"] if isinstance(c["generation"], list) else [c["generation"]]
        if not any(g in gens for g in want):
            return False
    return True


def variant_hw_ok(variant, pid, prof):
    sup = variant.get("supported_hardware")
    if not isinstance(sup, list) or not sup:
        return True
    return any(e == pid or (e.startswith("arch:") and prof.get("compute_arch") == e[5:]) for e in sup)


def effective_strategies(recipe):
    listed = list(recipe.get("compatible_strategies") or [])
    opt_ins = [s for s, m in (recipe.get("strategy_hardware") or {}).items()
               if s not in listed and isinstance(m, dict) and "supported" in m.values()]
    allv = listed + opt_ins
    if "pd_cluster" in allv and allv[-1] != "pd_cluster":
        allv = [s for s in allv if s != "pd_cluster"] + ["pd_cluster"]
    return allv


def strategy_on_hw(recipe, s, prof, pid):
    gate = hw_keyed((recipe.get("strategy_hardware") or {}).get(s), prof, pid)
    if gate is not None:
        return gate != "unsupported"
    return s in (recipe.get("compatible_strategies") or [])


def min_gpus(recipe, s, pid):
    cfg = recipe.get("strategy_min_gpus")
    if cfg is None:
        return 0
    if isinstance(cfg, (int, float)):
        return cfg

    def block(b):
        if isinstance(b, (int, float)):
            return b
        if isinstance(b, dict) and isinstance(b.get(s), (int, float)):
            return b[s]
        return 0
    return max(block(cfg), block(cfg.get(pid)) if pid else 0)


def reachable(recipe, s, deploy_type, prof, pid):
    per_node = prof.get("gpu_count") or 8
    nodes = MAX_NODES if deploy_type in ("multi_node", "pd_cluster") else 1
    return nodes * per_node >= min_gpus(recipe, s, pid)


def vram_min(variant, pid):
    o = ((variant.get("hardware_overrides") or {}).get(pid) or {}).get("vram_minimum_gb")
    return o if isinstance(o, (int, float)) and o > 0 else (variant.get("vram_minimum_gb") or 0)


def fits_single_node(prof, variant, pid):
    node, need = prof.get("vram_gb") or 0, vram_min(variant, pid)
    return need <= 0 or node <= 0 or need <= node


# ------------------------------------------------- hardware references ---

def hardware_refs(recipe):
    """Yield (key, field) for every hardware-keyed reference in a recipe."""
    meta = recipe.get("meta") or {}
    for k in meta.get("hardware") or {}:
        yield k, "meta.hardware"
    if meta.get("default_hardware"):
        yield meta["default_hardware"], "meta.default_hardware"
    for k in recipe.get("hardware_overrides") or {}:
        yield k, "hardware_overrides"
    for m in (recipe.get("strategy_hardware") or {}).values():
        for k in m or {}:
            yield k, "strategy_hardware"
    for so in (recipe.get("strategy_overrides") or {}).values():
        for k in (so or {}).get("hardware_overrides") or {}:
            yield k, "strategy_overrides.hardware_overrides"
    for v in (recipe.get("variants") or {}).values():
        for k in v.get("supported_hardware") or []:
            yield k, "variant.supported_hardware"
        for k in v.get("hardware_overrides") or {}:
            yield k, "variant.hardware_overrides"
        if isinstance(v.get("tp"), dict):
            for k in v["tp"]:
                yield k, "variant.tp"
    for p in (recipe.get("presets") or {}).values():
        if p.get("hardware"):
            yield p["hardware"], "presets"
    for sec in ("notes", "troubleshooting"):
        for n in recipe.get(sec) or []:
            for k in ((n.get("when") or {}).get("hardware") or []):
                yield k, sec
    for feat in (recipe.get("features") or {}).values():
        if not isinstance(feat, dict):
            continue
        for k in feat.get("hardware_overrides") or {}:
            yield k, "features.hardware_overrides"
        for mode in (feat.get("modes") or {}).values():
            for k in (mode or {}).get("hardware") or {}:
                yield k, "features.modes.hardware"


# ------------------------------------------------------------------ main ---

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recipes", required=True, type=Path, help="vllm-recipes root (holds taxonomy.yaml, strategies/, models/)")
    ap.add_argument("--arch-map", type=Path, default=Path(__file__).with_name("arch-map.yaml"))
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    root = args.recipes.resolve()
    taxonomy = load_yaml(root / "taxonomy.yaml")
    profiles = taxonomy["hardware_profiles"]
    arch_map = load_yaml(args.arch_map)
    strategies = {p.stem: load_yaml(p) for p in sorted((root / "strategies").glob("*.yaml"))}
    resolve = build_arch_resolver(arch_map, profiles)
    source = {"repository_root": str(root), "commit": git_rev(root),
              "arch_map_sha256": hashlib.sha256(args.arch_map.read_bytes()).hexdigest()}

    selector_keys = {"exact": set(profiles), "generation": {(p.get("generation")) for p in profiles.values()},
                     "brand": {p["brand"].lower() for p in profiles.values()}}
    ref_recipes = defaultdict(set)          # key -> recipe ids
    ref_fields = defaultdict(lambda: defaultdict(int))
    unknown_keys = defaultdict(set)
    id_mismatch = []
    providers = defaultdict(list)
    details = {}
    checkpoint_index = defaultdict(list)
    counts = defaultdict(int)

    for path in sorted((root / "models").glob("*/*.yaml")):
        rel = path.relative_to(root).as_posix()
        recipe = load_yaml(path)
        org, repo = path.parent.name, path.stem
        rid = f"{org}/{repo}"
        meta, model = recipe.get("meta") or {}, recipe.get("model") or {}
        if model.get("model_id") and model["model_id"] != rid:
            id_mismatch.append({"path_id": rid, "model_id": model["model_id"]})
        counts["recipes"] += 1

        for k, field in hardware_refs(recipe):
            ref_recipes[k].add(rid)
            ref_fields[k][field] += 1
            known = (k in selector_keys["exact"] or k in selector_keys["generation"] or k in selector_keys["brand"]
                     or k == "default" or (isinstance(k, str) and k.startswith("arch:")))
            if not known:
                unknown_keys[k].add(rid)

        variants = {}
        for vkey, v in (recipe.get("variants") or {}).items():
            ckpt = v.get("model_id") or model.get("model_id") or rid
            variants[vkey] = {k: val for k, val in {
                "checkpoint": ckpt, "label": v.get("label"), "precision": v.get("precision"),
                "vram_minimum_gb": v.get("vram_minimum_gb"),
                "min_vllm_version": v.get("min_vllm_version") or model.get("min_vllm_version"),
                "supported_hardware": v.get("supported_hardware"),
            }.items() if val is not None}
            checkpoint_index[ckpt.lower()].append({"recipe": rid, "variant": vkey})
            counts["variants"] += 1

        declared = meta.get("hardware") or {}
        offered = effective_strategies(recipe)
        hw_tree = defaultdict(lambda: defaultdict(lambda: {"strategies": defaultdict(list), "profiles": {}}))
        for pid, prof in profiles.items():
            if prof.get("restricted") and pid not in declared:
                continue
            vendor, arch, family = resolve[pid]
            node = hw_tree[vendor][index_key(vendor, arch, family)]
            status = declared.get(pid, "default")
            if status == "unsupported":
                node["profiles"][pid] = {"status": "unsupported"}
                continue
            ok_variants, single_fit = [], []
            for vkey, v in (recipe.get("variants") or {}).items():
                if precision_ok(prof, v) and variant_hw_ok(v, pid, prof):
                    ok_variants.append(vkey)
                    if fits_single_node(prof, v, pid):
                        single_fit.append(vkey)
            if not ok_variants:
                continue
            strat_ok = []
            for s in offered:
                dt = (strategies.get(s) or {}).get("deploy_type")
                if not strategy_on_hw(recipe, s, prof, pid) or not reachable(recipe, s, dt, prof, pid):
                    continue
                if dt == "single_node" and not single_fit and prof.get("scalable") is False:
                    continue
                strat_ok.append(s)
                node["strategies"][s].append(pid)
            node["profiles"][pid] = {"status": status, "variants": ok_variants,
                                     "single_node_fit": single_fit, "strategies": strat_ok}

        hardware = {}
        for vendor, archs in sorted(hw_tree.items()):
            for akey, node in sorted(archs.items()):
                if not node["profiles"]:
                    continue
                hardware.setdefault(vendor, {})[akey] = {
                    "strategies": [{"id": s, "profiles": node["strategies"][s]} for s in offered if s in node["strategies"]],
                    "profiles": node["profiles"],
                }
        detail_rel = f"vllm/models/{org}/{repo}.json"
        details[detail_rel] = {"id": rid, "recipe": rel, "variant_keys": variants,
                               "features": sorted((recipe.get("features") or {}).keys()),
                               "opt_in_features": recipe.get("opt_in_features") or [],
                               "hardware": hardware}
        providers[org].append({
            "id": rid,
            "display_name": meta.get("title"),
            "provider": meta.get("provider"),
            "recipe": rel,
            "tasks": meta.get("tasks"),
            "render_path": "omni" if recipe.get("omni") else "serve",
            "architecture": model.get("architecture"),
            "min_vllm_version": model.get("min_vllm_version"),
            "default_strategy": recipe.get("default_strategy"),
            "variants": sorted({v["checkpoint"] for v in variants.values()}),
            "variant_keys": sorted(variants),
            "strategies": offered,
            "detail": detail_rel,
            # Compact form of DESIGN.md: arch -> strategies with the profiles they apply to.
            "hardware": {vd: {ak: {"strategies": an["strategies"],
                                   **({"unsupported": u} if (u := sorted(p for p, x in an["profiles"].items() if x["status"] == "unsupported")) else {}),
                                   **({"verified": vf} if (vf := sorted(p for p, x in an["profiles"].items() if x["status"] == "verified")) else {})}
                              for ak, an in av.items()} for vd, av in hardware.items()},
        })

    # ------------------------------------------------------ hardware.json ---
    hw_out = {"schema_version": 1, "source": source, "selector_precedence":
              ["exact profile id", "arch:<compute_arch>", "generation", "brand", "default"], "vendors": {}}
    for vkey, v in arch_map["vendors"].items():
        vout = {"brand": v["brand"], "detect": v.get("detect"), "normalize": v.get("normalize"),
                "scope_only": v.get("scope_only", False), "notes": v.get("notes", []), "archs": {}}
        for akey, a in v["archs"].items():
            profs = {pid: {"display_name": p.get("display_name"), "gpus_per_node": p.get("gpu_count"),
                           "node_vram_gb": p.get("vram_gb"), "restricted": bool(p.get("restricted")),
                           "generation": p.get("generation"), "compute_arch": p.get("compute_arch"),
                           "referenced_by_recipes": len(ref_recipes.get(pid, ())),
                           "reference_fields": dict(ref_fields.get(pid, {}))}
                     for pid, p in profiles.items() if resolve[pid][:2] == (vkey, akey)}
            gen = a.get("recipe_generation")
            selectors = {"exact": sorted(profs), "generation": gen, "brand": v["brand"].lower(),
                         "arch": f"arch:{akey}" if vkey in ("nvidia", "amd") else None}
            vout["archs"][akey] = {k: val for k, val in {
                "family": a["family"], "codename": a.get("codename"), "index_key": index_key(vkey, akey, a["family"]),
                "recipe_selectors": selectors,
                "recipes_using_generation_key": len(ref_recipes.get(gen, ())) if gen else 0,
                "recipes_using_arch_selector": len(ref_recipes.get(f"arch:{akey}", ())),
                "recipe_profiles": profs, "other_skus": a.get("skus", []),
                "name_patterns": a.get("name_patterns"), "evidence": a.get("evidence"), "note": a.get("note"),
            }.items() if val not in (None, [])}
        hw_out["vendors"][vkey] = vout
    unmapped = sorted(pid for pid, r in resolve.items() if r[1].startswith("unmapped:"))
    hw_out["coverage"] = {"taxonomy_profiles": len(profiles), "unmapped_profiles": unmapped,
                          "unknown_hardware_keys": {k: sorted(v) for k, v in unknown_keys.items()},
                          "model_id_differs_from_path": id_mismatch}

    idx_out = {"schema_version": 1, "backend": "vllm", "source": source,
               "counts": {**counts, "checkpoints": len(checkpoint_index),
                          "ambiguous_checkpoints": sum(len({e["recipe"] for e in v}) > 1 for v in checkpoint_index.values())},
               "providers": dict(sorted(providers.items())),
               "checkpoint_index": dict(sorted(checkpoint_index.items()))}

    (args.out / "vllm").mkdir(parents=True, exist_ok=True)
    (args.out / "hardware.json").write_text(json.dumps(hw_out, indent=2) + "\n")
    (args.out / "vllm" / "index.json").write_text(json.dumps(idx_out, separators=(",", ":")) + "\n")
    for drel, d in details.items():
        dp = args.out / drel
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_text(json.dumps(d, indent=2) + "\n")
    print(f"recipes={counts['recipes']} variants={counts['variants']} checkpoints={len(checkpoint_index)} "
          f"ambiguous={idx_out['counts']['ambiguous_checkpoints']} unmapped_profiles={unmapped or 'none'} "
          f"unknown_keys={sorted(unknown_keys) or 'none'}", file=sys.stderr)


if __name__ == "__main__":
    main()
