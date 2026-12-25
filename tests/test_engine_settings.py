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
