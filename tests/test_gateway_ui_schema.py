"""Validate pack-owned gateway descriptions against the editor schema."""

import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "docs/schemas/gateway-ui-v1.schema.json"


class GatewayUiSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = json.loads(SCHEMA.read_text())
        Draft202012Validator.check_schema(schema)
        cls.validator = Draft202012Validator(schema)

    def test_published_workbenches_match_schema(self):
        manifests = [
            path
            for root in (ROOT / "packs", ROOT / "examples")
            for path in root.rglob(".skills/gateway-ui/workbench.json")
        ]
        self.assertTrue(manifests, "No gateway manifests found")
        for path in manifests:
            with self.subTest(path=path.relative_to(ROOT)):
                self.validator.validate(json.loads(path.read_text()))

    def test_reject_invalid_descriptions(self):
        view = {"id": "notes", "label": "Notes", "icon": "info", "region": "right", "component": "document"}
        for change in (
            {"id": "io.namespace:notes"},
            {"label": "   "},
            {"label": "test\n"},
            {"icon": "file:///icon.svg"},
            {"open": "popup"},
            {"order": 10000},
            {"component": "models", "body": []},
            {"body": [{"type": "open", "label": "Open"}]},
            {"body": [{"type": "text", "text": "ok", "script": "run"}]},
            {"body": [{"type": "tool", "label": "Read", "tool": "test.read", "arguments": []}]},
        ):
            with self.subTest(change=change):
                self.assertFalse(self.validator.is_valid({"version": 1, "views": [view | change]}))

    def test_field_defaults_follow_the_declared_type(self):
        block = {"type": "tool", "label": "Run", "tool": "org.example.calculate"}
        view = {"id": "run", "label": "Calculate", "icon": "code", "region": "center", "component": "document"}
        field = {"name": "a", "label": "First operand", "type": "number"}
        for changes, valid in [
            ({"default": 10}, True),
            ({"default": "10"}, False),
            ({"type": "boolean", "default": False}, True),
            ({"name": "__proto__"}, False),
            ({"type": "string", "default": "a" * 2049}, False),
        ]:
            with self.subTest(changes=changes):
                tool = block | {"fields": [field | changes]}
                self.assertEqual(self.validator.is_valid({"version": 1, "views": [view | {"body": [tool]}]}), valid)
