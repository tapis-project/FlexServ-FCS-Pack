"""The generated form may only expose actual flags from the installed parser."""
import json
from pathlib import Path
import unittest

import yaml

PACK = Path(__file__).resolve().parents[1] / "packs/backend/io/flexserv/backend"


class EngineSettings(unittest.TestCase):
    def test_all_fields_have_supported_options_and_explanations(self):
        for engine in ("vllm", "sglang"):
            with self.subTest(engine=engine):
                conf = PACK / engine / "conf"
                latest = max((conf / "versions").glob("*.json"),
                             key=lambda path: tuple(map(int, path.stem.split("."))))
                flags = json.loads(latest.read_bytes())["arguments"]["options"]
                fields = yaml.safe_load((conf / "settings.yaml").read_bytes())
                self.assertEqual(len(fields), len({field["flag"] for field in fields}))
                groups = {field["group"] for field in fields}
                self.assertTrue({"context", "cache", "loading", "lora", "tools", "speculative"} <= groups)
                for field in fields:
                    self.assertIn(field["flag"], flags)
                    self.assertTrue(field["label"].strip())
                    self.assertTrue(field["help"].strip())
                    for conflict in field.get("never_with", []):
                        self.assertIn(conflict, flags)

    def test_cache_and_expert_groups_cover_both_engines(self):
        expected = {
            "vllm": {
                "cache_outside": {"--kv-offloading-size", "--kv-offloading-backend"},
                "expert_exchange": {"--all2all-backend", "--enable-eplb",
                                    "--prefill-context-parallel-size", "--decode-context-parallel-size"},
            },
            "sglang": {
                "cache_outside": {"--enable-hierarchical-cache", "--hicache-size",
                                  "--hicache-storage-backend"},
                "expert_exchange": {"--moe-a2a-backend", "--enable-eplb", "--attn-cp-size"},
            },
        }
        for engine, groups in expected.items():
            settings = yaml.safe_load((PACK / engine / "conf/settings.yaml").read_bytes())
            for group, required in groups.items():
                flags = {field["flag"] for field in settings if field["group"] == group}
                self.assertEqual(required, flags, engine)
            if engine == "vllm":
                size = next(field for field in settings if field["flag"] == "--kv-offloading-size")
                self.assertIn("--kv-transfer-config", size["never_with"])
