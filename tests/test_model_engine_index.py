import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_model_engine_index import (
    CONFIG_PATH, ENGINE_ASSETS, cookbook_examples, model_group, referenced_checkpoints, review_options,
)


class ModelEngineIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = ROOT / CONFIG_PATH
        cls.config = json.loads(config.read_bytes())
        reference = cls.config["engine_model_index"]
        cls.index = json.loads(config.with_name(reference["file"]).read_bytes())
        cls.engines = {
            engine: json.loads((ROOT / path).read_bytes())
            for engine, path in ENGINE_ASSETS.items()
        }

    def test_catalog_reference_and_union(self):
        self.assertEqual(self.index["schema_version"], self.config["engine_model_index"]["schema_version"])
        models = self.index["models"]
        self.assertEqual(len(models), len({name.casefold() for name in models}))
        self.assertEqual(self.index["counts"], {
            "models": len(models),
            "vllm": sum(bool(row["vllm"]) for row in models.values()),
            "sglang": sum(bool(row["sglang"]) for row in models.values()),
            "both": sum(bool(row["vllm"] and row["sglang"]) for row in models.values()),
        })
        for model_id, row in models.items():
            self.assertTrue(row["vllm"] or row["sglang"])
            self.assertEqual(row["mistralrs"], {})
            self.assertEqual(row["llama.cpp"], {})
            for engine, document in self.engines.items():
                recipes = document["models"]
                self.assertEqual(row[engine], {"recipe_id": model_id} if model_id in recipes else {})
        for engine, document in self.engines.items():
            self.assertEqual(document["schema_version"], 1)
            self.assertEqual(document["engine"], engine)
            self.assertEqual(self.index["sources"][engine], {"commit": document["source"]["commit"]})
            self.assertEqual(len(document["models"]), self.index["counts"][engine])
            self.assertTrue(all(model["recipes"] for model in document["models"].values()))

    def test_two_engines_keep_their_parser_and_speculation_settings(self):
        model_id = "Qwen/Qwen3.5-397B-A17B"
        vllm = self.engines["vllm"]["models"][model_id]["recipes"][0]["options"]
        sglang = [
            opt for recipe in self.engines["sglang"]["models"][model_id]["recipes"]
            for opt in recipe["options"]
        ]
        self.assertTrue(any("RedHatAI/Qwen3.5-397B-A17B-speculator.dflash" in row.get("draft_model_ids", []) for row in vllm))
        self.assertTrue(any(
            flag == {"flag": "--speculative-algorithm", "values": ["NEXTN"]}
            for row in sglang for flag in row.get("speculative_decoding", [])
        ))
        self.assertIn("Qwen/Qwen3-0.6B", self.index["models"])
        self.assertNotIn("Qwen/Qwen3-0.6B-Thinking-2507", self.index["models"])

    def test_recipe_details_fit_the_fcs_json_response_budget(self):
        for engine in self.engines.values():
            for model_id, record in engine["models"].items():
                response = {
                    "pack_version": "1.0.0", "pack_digest": "0" * 64,
                    "source_commit": engine["source"]["commit"], "model_id": model_id, "model": record,
                }
                encoded = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode()
                self.assertLessEqual(len(encoded), 256 * 1024, model_id)

    def test_lora_and_draft_references_are_options(self):
        adapters = [
            adapter for recipe in self.engines["sglang"]["models"]["Lightricks/LTX-2.3"]["recipes"]
            for option in recipe["options"] for adapter in option.get("lora_adapters", [])
        ]
        self.assertIn({"flag": "--lora-path", "model_id": "valiantcat/LTX-2.3-Transition-LORA"}, adapters)
        self.assertNotIn("valiantcat/LTX-2.3-Transition-LORA", self.index["models"])
        self.assertNotIn("alibaba-pai/MiniMax-H3-Acc-LoRAs", self.index["models"])
        drafts, adapters = referenced_checkpoints(review_options([
            ("--speculative-config", ['{"model":"example/draft","num_speculative_tokens":3}']),
            ("--lora-modules", ["demo=example/adapter", "local=/models/adapter"]),
        ]))
        self.assertEqual(drafts, ["example/draft"])
        self.assertEqual(adapters, [{"flag": "--lora-modules", "model_id": "example/adapter", "name": "demo"}])

    def test_merges_exact_or_unique_variant_ids(self):
        parent = {"org/base": {}, "other/base": {}}
        aliases = {"org/variant": [{"recipe": "org/Base"}],
                   "org/shared": [{"recipe": "org/Base"}, {"recipe": "other/Base"}]}
        self.assertEqual(model_group("Org/Variant", set(), parent, aliases), "org/base")
        self.assertEqual(model_group("Org/Shared", set(), parent, aliases), "org/shared")
        self.assertEqual(model_group("Org/Base-FP8", set(), parent, aliases), "org/base")
        self.assertEqual(model_group("Third/Base-FP8", set(parent), parent, aliases), "third/base-fp8")

    def test_literal_cookbook_launches_and_publisher_reviews(self):
        source = "sglang serve --model-path 'Org/Model' --reasoning-parser example\n"
        [(checkpoint, options)] = cookbook_examples(source, "example.mdx")
        self.assertEqual(checkpoint["model_id"], "Org/Model")
        self.assertEqual(options[0]["reasoning"], [{"flag": "--reasoning-parser", "values": ["example"]}])
        self.assertTrue(self.index["models"]["fishaudio/s2-pro"]["sglang"])
        self.assertEqual([tab["id"] for tab in self.config["task_types"]],
                         ["llm_vlm", "pooling", "audio_recognition", "audio_generation", "yolo"])
        trusted = {publisher["id"].casefold() for publisher in self.config["trusted_publishers"]}
        self.assertTrue({"zai-org", "moonshotai", "minimaxai", "cloudflare"} <= trusted)
        self.assertFalse({"amd", "redhatai", "valiantcat"} & trusted)


if __name__ == "__main__":
    unittest.main()
