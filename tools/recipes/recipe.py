"""Schema 3 rows and stable JSON shared by the two converters."""

from dataclasses import asdict, dataclass, field
import json


@dataclass
class Variant:
    checkpoint: str
    precision: str | None = None
    min_gpu_memory_gb: int | None = None
    min_engine_version: str | None = None
    hardware: list[str] | None = None
    tp: int | dict | None = None
    min_gpu_memory_gb_by_hardware: dict | None = None
    needs_nightly: bool | None = None


@dataclass
class Feature:
    default: bool
    description: str | None = None
    modes: list[str] | None = None
    default_mode: str | None = None
    hardware: dict | None = None
    layouts: list[str] | None = None
    mode_hardware: dict | None = None


@dataclass
class Row:
    when: dict
    origin: str
    layout: dict | None = None
    args: list[str] | None = None
    env: dict | None = None
    feature_args: dict | None = None
    status: str | None = None


@dataclass
class Recipe:
    engine: str
    combine: str
    id: str
    source: dict
    variants: dict[str, Variant]
    features: dict[str, Feature] = field(default_factory=dict)
    rows: list[Row] = field(default_factory=list)
    schema_version: int = 3
    title: str | None = None
    tasks: list[str] | None = None
    architecture: str | None = None
    context_length: int | None = None
    layouts: list[str] | None = None
    layout_sizes: dict | None = None
    tested_hardware: dict | None = None
    layout_hardware: dict | None = None


def encode(data: object) -> bytes:
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def to_json(recipe: Recipe) -> bytes:
    def present(items: list) -> dict:
        return {"from" if k == "origin" else k: v for k, v in items if v is not None}

    return encode(asdict(recipe, dict_factory=present))
