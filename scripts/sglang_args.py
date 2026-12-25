"""Export the installed SGLang CLI and model classes to a version file."""

import argparse
import importlib.metadata
import json
import os
import sys
from vllm_args import parser_spec
from version_export import snapshot, sglang_classes


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expect-version", required=True)
    args = cli.parse_args()
    version = importlib.metadata.version("sglang")
    if version != args.expect_version:
        cli.error(f"Expected SGLang {args.expect_version} but found {version}.")
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as destination:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        from sglang.srt.server_args import ServerArgs
        from sglang.srt.models.registry import ModelRegistry

        parser = argparse.ArgumentParser()
        ServerArgs.add_cli_args(parser)
        models = sglang_classes(ModelRegistry.models)
        if not models:
            raise ValueError("The model registry could not be inspected.")
        record = snapshot(parser_spec(parser, version), models)
        import torch
        record["made_on"] += f", torch {torch.__version__}"
        json.dump(record, destination, sort_keys=True, indent=2)
        print(file=destination)


if __name__ == "__main__":
    main()
