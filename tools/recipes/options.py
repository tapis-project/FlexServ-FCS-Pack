"""Separate planner-owned options from engine settings."""

import re

MANAGED = {  # options the planner owns, per engine: name -> fact, or None to drop
    "vllm": {
        "--port": None,
        "--host": None,
        "--tensor-parallel-size": "tp",
        "--pipeline-parallel-size": "pp",
        "--data-parallel-size": "dp",
        "--nnodes": "nodes",
        "--node-rank": None,
        "--master-addr": None,
        "--master-port": None,
    },
    "sglang": {
        "--model-path": None,
        "--model": None,
        "--host": None,
        "--port": None,
        "--node-rank": None,
        "--dist-init-addr": None,
        "--nnodes": "nodes",
        "--tp": "tp",
        "--tp-size": "tp",
        "--tensor-parallel-size": "tp",
        "--pp-size": "pp",
        "--pipeline-parallel-size": "pp",
        "--dp": "dp",
        "--dp-size": "dp",
        "--data-parallel-size": "dp",
        "--ep": "ep",
        "--ep-size": "ep",
        "--expert-parallel-size": "ep",
        "--attn-dp-size": "attention_dp",
    },
}
FEATURE = [
    ("tool_calling", re.compile(r"--tool-call-parser$|--enable-auto-tool-choice$")),
    ("reasoning", re.compile(r"--reasoning-parser$")),
    ("spec_decoding", re.compile(r"--speculative[-.]")),
    ("lora", re.compile(r"--(enable-)?lora")),
]


def groups(tokens: list[str]) -> list[list[str]]:
    """[--a, 1, 2, --b] -> [[--a, 1, 2], [--b]]"""
    out = []
    for token in map(str, tokens):
        if token.startswith("--"):
            name, eq, value = token.partition("=")
            out.append([name, value] if eq else [name])
        elif out:
            out[-1].append(token)
        elif token.startswith("-"):
            out.append([token])
        else:
            raise ValueError(f"value without an option: {token}")
    return out


def split(engine: str, tokens: list[str]) -> tuple[dict, list[list[str]]]:
    facts, args = {}, []
    for group in groups(tokens):
        if group[0] in MANAGED[engine]:
            fact = MANAGED[engine][group[0]]
            if fact and len(group) > 1 and group[1].isdigit():
                facts[fact] = int(group[1])
        else:
            args.append(group)
    return facts, args
