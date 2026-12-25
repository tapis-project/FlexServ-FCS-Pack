"""Rules for converting pinned recipes to the planner's format."""

import argparse
import json
import unittest
from pathlib import Path

from tools.recipes.coverage import Coverage
from tools.recipes.vocabulary import load, UnknownWord
from tools.recipes import vllm_recipes, sglang_recipes
from tools.recipes.versions import unknown_options
from scripts.vllm_args import parser_spec

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "packs/backend/io/flexserv/backend"


class Recipes(unittest.TestCase):
    def setUp(self):
        self.words = load(ROOT / "tools/recipes/vocabulary.yaml")
        self.coverage = Coverage()
        self.source = {
            "model": {"model_id": "a/b"},
            "meta": {"tasks": ["text"]},
            "variants": {"default": {}},
            "compatible_strategies": ["single_node_tp"],
        }

    def convert(self):
        return vllm_recipes.convert(self.source, "recipes/models/a/b.yaml", self.words, self.coverage)

    def test_unknown_word_fails_with_location(self):
        for change in [
            {"surprise": True},
            {"compatible_strategies": ["guess"]},
            {"variants": {"default": {"supported_hardware": ["mystery"]}}},
            {"features": {"parser": {"modes": {"on": {"bad": 1}}}}},
        ]:
            with self.subTest(change=change), self.assertRaisesRegex(UnknownWord, "a/b"):
                self.source.update(change)
                self.convert()
            self.setUp()

    def test_modes_keep_their_gpu_limits_and_omissions_are_counted(self):
        self.source["features"] = {"test": {"modes": {"fast": {"hardware": {"amd": "unsupported"}}}}}
        self.source["model"]["docker_image"] = "example"
        self.source["strategy_overrides"] = {"pd_cluster": {}}
        recipe = self.convert()
        self.assertEqual(recipe.features["test"].mode_hardware["fast"], {"amd": "unsupported"})
        self.assertEqual(self.coverage.counts["model.docker_image"], 1)
        self.assertEqual(self.coverage.counts["layout pd"], 1)

    def test_placeholder_is_never_a_launch_option(self):
        cell = dict(
            config="demo",
            pages=["docs/cookbook/autoregressive/demo"],
            hw="h100",
            pd=False,
            command="sglang serve --model-path a/b --flag <missing>",
        )
        self.assertEqual(sglang_recipes.convert([cell], self.words, self.coverage), [])
        self.assertEqual(self.coverage.counts["placeholder left"], 1)

    def test_unknown_options_are_named_even_with_aliases(self):
        parser = argparse.ArgumentParser()
        parser.add_argument("-x", "--example", action="store_true")
        self.source["model"]["base_args"] = ["--example", "--unavailable"]
        self.assertEqual(unknown_options(self.convert(), parser_spec(parser, "test")), ["--unavailable"])

    def test_exact_inventory_includes_nested_checkpoint(self):
        for engine, total in [("vllm", 208), ("sglang", 185)]:
            conf = PACK / engine / "conf"
            entries = json.loads((conf / "index.json").read_bytes())["recipes"]
            self.assertEqual(len(entries), total)
            self.assertEqual(
                set(entries),
                {
                    str(p.relative_to(conf / "recipes").with_suffix(""))
                    for p in (conf / "recipes").rglob("*.json")
                },
            )
        self.assertTrue(any(name.startswith("meta-models/Muse-Glimmer-30B-GGUF/") for name in entries))

    def test_discovery_contains_the_pinned_union_and_every_reference(self):
        catalog = json.loads((ROOT / "packs/model/io/flexserv/model/catalog/conf/engine_model_index.json").read_bytes())
        self.assertEqual(catalog["counts"], {"models": 380, "vllm": 208, "sglang": 326, "both": 154})
        for engine in ("vllm", "sglang"):
            data = json.loads((PACK / engine / "conf/discovery.json").read_bytes())
            self.assertEqual(data["source"]["commit"], catalog["sources"][engine]["commit"])
            self.assertEqual(
                set(data["models"]), {key for key, item in catalog["models"].items() if item[engine]}
            )

    def test_ignored_presets_still_report_unknown_engine_options(self):
        from tools.recipes.versions import check_presets

        self.source["presets"] = {"test": {"args": ["--example", "--missing", "1"]}}
        check_presets({"a/b": self.source}, {"options": {"--example": "flag"}}, self.coverage)
        self.assertEqual(self.coverage.examples["unknown preset option --missing"], "a/b")

    def test_pipeline_parallelism_requires_a_proxy_argument(self):
        from scripts.version_export import sglang_classes

        class Ordinary:
            def forward(self, tokens):
                return tokens

        class Pipeline:
            def forward(self, tokens, pp_proxy_tensors=None):
                return tokens

        classes = sglang_classes({"ordinary": Ordinary, "pipeline": Pipeline, "MistralLarge4": Pipeline})
        self.assertFalse(classes["ordinary"]["pp"])
        self.assertTrue(classes["pipeline"]["pp"])
        self.assertFalse(classes["MistralLarge4"]["pp"])

    def test_enable_and_disable_are_distinct_even_if_disable_is_first(self):
        parser = argparse.ArgumentParser()
        parser.add_argument("--disable-feature", "--enable-feature", action="store_true")
        spec = parser_spec(parser, "test")
        self.assertEqual(spec["options"]["--enable-feature"], "flag")
        self.assertNotIn("--enable-feature", spec["aliases"])
