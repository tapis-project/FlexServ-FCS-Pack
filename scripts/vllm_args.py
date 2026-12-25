#!/usr/bin/env python3
"""Export the installed vLLM serve parser's argument types and canonical aliases."""

import argparse
import dataclasses
import importlib.metadata
import inspect
import json
import os
import sys
import warnings


def json_parser(converter, visited=None):
    if not converter:
        return False
    if converter is json.loads or converter is dict or dataclasses.is_dataclass(converter):
        return True
    if not inspect.isfunction(converter):
        return False
    visited = set() if visited is None else visited
    if converter in visited:
        return False
    visited.add(converter)
    code = converter.__code__
    if "json" in code.co_names and "loads" in code.co_names:
        return True
    closure = inspect.getclosurevars(converter)
    bound = list(closure.nonlocals.values()) + list(converter.__defaults__ or ())
    return any(json_parser(value, visited) for value in bound if callable(value))


def parser_spec(parser, version):
    options = {}
    aliases = {}
    for action in parser._actions:
        # vLLM hides some accepted negative spellings from help.
        names = list(action.option_strings)
        for hidden in sorted(getattr(action, "negative_option_strings", ())):
            if hidden not in names and parser._option_string_actions.get(hidden) is action:
                names.append(hidden)
        if not names:
            continue
        long = [n for n in names if n.startswith("--")]
        canonical = (long or names)[0]
        if action.nargs == 0:
            kind = "flag"
        elif action.nargs in ("*", "+") or isinstance(action, argparse._AppendAction):
            kind = "repeatable"
        elif json_parser(action.type):
            kind = "json"
        else:
            kind = "scalar"
        options[canonical] = kind
        for name in names:
            if name == canonical:
                continue
            if kind == "flag" and name.startswith(("--no-", "--disable-")):
                options[name] = kind
            else:
                aliases[name] = canonical
    return separate_inverse_flags({"version": version, "options": options, "aliases": aliases})


def separate_inverse_flags(spec: dict) -> dict:
    """An enable flag must never resolve to the option that disables the same feature."""
    for name, canonical in list(spec["aliases"].items()):
        if (name.startswith("--enable-") and canonical == name.replace("--enable-", "--disable-", 1)
                and spec["options"].get(canonical) == "flag"):
            spec["options"][name] = "flag"
            del spec["aliases"][name]
    return spec


def speculative_schema():
    """Use the installed model's input schema only when Pydantic can describe it in full."""
    from pydantic import TypeAdapter
    from pydantic.errors import PydanticInvalidForJsonSchema
    from pydantic.json_schema import PydanticJsonSchemaWarning
    from vllm.config.speculative import SpeculativeConfig

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", PydanticJsonSchemaWarning)
            return TypeAdapter(SpeculativeConfig).json_schema(mode="validation")
    except (PydanticInvalidForJsonSchema, PydanticJsonSchemaWarning):
        print("The installed SpeculativeConfig cannot export a complete validation JSON Schema. "
              "The argument snapshot omits speculative_config.", file=sys.stderr)
        return None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expect-version", required=True)
    cli.add_argument("--engine-version", action="store_true", help="Include model capabilities and platform.")
    args = cli.parse_args()
    version = importlib.metadata.version("vllm")
    if version != args.expect_version:
        cli.error(f"installed vLLM {version} differs from the approved version {args.expect_version}")
    # vLLM and native platform plugins can log to stdout, even during import.
    # Preserve a separate output stream for the machine-readable release asset.
    sys.stdout.flush()
    destination = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    from vllm.entrypoints.cli.serve import ServeSubcommand
    from vllm.utils.argparse_utils import FlexibleArgumentParser

    parser = FlexibleArgumentParser()
    serve = ServeSubcommand().subparser_init(parser.add_subparsers())
    spec = parser_spec(serve, version)
    # FlexibleArgumentParser rewrites this compact spelling before argparse
    # sees it, so it does not occur in the declared action's option_strings.
    canonical = serve.parse_args(["--optimization-level", "3"]).optimization_level
    if (canonical == serve.parse_args(["--optimization-level", "0"]).optimization_level
            or canonical != serve.parse_args(["-O3"]).optimization_level
            or canonical != serve.parse_args(["-O", "3"]).optimization_level):
        cli.error("installed vLLM does not resolve -O3 to --optimization-level 3")
    spec["aliases"]["-O"] = "--optimization-level"
    required = {"--speculative-config": "json", "--host": "scalar", "--port": "scalar",
                "--headless": "flag", "--tensor-parallel-size": "scalar"}
    for name, expected in required.items():
        if spec["options"].get(name) != expected:
            cli.error(f"unexpected {name} arity or missing vLLM serve argument")
    schema = speculative_schema()
    if schema is not None:
        spec["schemas"] = {"speculative_config": schema}
    if args.engine_version:
        from version_export import snapshot, vllm_classes
        spec["version"] = version.split("+", 1)[0]
        spec = snapshot(spec, vllm_classes())
        spec["made_on"] += ", vLLM " + version
    with destination:
        json.dump(spec, destination, sort_keys=True, indent=2)
        print(file=destination)


if __name__ == "__main__":
    main()
