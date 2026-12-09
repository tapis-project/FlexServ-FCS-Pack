"""Verify the release baseline selection and installed argparse export offline."""
import argparse
import importlib.util
import json
from pathlib import Path
import unittest


def module(name):
    path = Path(__file__).resolve().parents[1] / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReleaseContracts(unittest.TestCase):
    def test_parser_reads_arity_aliases_and_json_converters(self):
        exporter = module("vllm_args")
        p = argparse.ArgumentParser()
        p.add_argument("--tensor-parallel-size", "-tp", type=int)
        p.add_argument("--speculative-config", type=json.loads)
        p.add_argument("--headless", action=argparse.BooleanOptionalAction)
        p.add_argument("--tags", nargs="+")
        result = exporter.parser_spec(p, "0.28.0")
        self.assertEqual(result["aliases"]["-tp"], "--tensor-parallel-size")
        self.assertEqual(result["options"]["--speculative-config"], "json")
        self.assertEqual(result["options"]["--no-headless"], "flag")
        self.assertEqual(result["options"]["--tags"], "repeatable")

    def test_first_contract_and_rerun_select_the_right_release(self):
        gate = module("compare_release_contracts")
        def release(n, *, draft=False, contract=True):
            return {"id": n, "tag_name": "pack-v" + str(n), "published_at": str(n),
                    "draft": draft, "assets": [{"name": "tool-contracts.json"}] if contract else []}
        releases = [release(1, contract=False), release(2), release(3, draft=True), release(4)]
        self.assertIsNone(gate.prior_release(releases[:1], "pack-v2"))
        self.assertEqual(gate.prior_release(releases, "pack-v4", "4")["id"], 2)
        self.assertEqual(gate.prior_release(releases, "pack-v5")["id"], 4)
