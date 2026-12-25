"""Check which native calls receive each optional deployment input."""
from pathlib import Path
import unittest

import jsonschema
import yaml


BACKEND = Path(__file__).resolve().parents[1] / "packs/backend/io/flexserv/backend"


class PlannerInputs(unittest.TestCase):
    def assert_forwarded(self, tool, field, calls, default="null"):
        for engine in ("vllm", "sglang"):
            path = BACKEND / engine / tool / "tool.yaml"
            document = yaml.safe_load(path.read_bytes())
            inputs = document["spec"]["input"]
            self.assertNotIn(field, inputs["required"])
            values = {step["id"]: step["input"][field]
                      for step in document["steps"] if field in step["input"]}
            expression = "${{default(params." + field + ", " + default + ")}}"
            self.assertEqual(values, {key: expression for key in calls})
            self.assertIn(field, inputs["properties"])
        return inputs["properties"][field]

    def test_rehearsal_is_opt_in(self):
        for tool, steps in (("plan_layouts", ["facts"]), ("plan_launch", ["facts", "plan"])):
            schema = self.assert_forwarded(tool, "rehearsal", steps, "false")
            self.assertEqual(schema, {"type": "boolean", "default": False})
