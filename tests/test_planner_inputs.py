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

    def test_group_rank_selection_is_unambiguous(self):
        for tool, steps in (("plan_layouts", ["resources"]), ("plan_launch", ["resources", "plan"])):
            schema = self.assert_forwarded(tool, "group", steps)
            jsonschema.validate({"ranks": [1, 3]}, schema)
            jsonschema.validate(None, schema)
            for invalid in ([], [1, 1], [-1], ["0"]):
                with self.assertRaises(jsonschema.ValidationError):
                    jsonschema.validate({"ranks": invalid}, schema)

    def test_group_head_can_be_targeted_without_broadcasting(self):
        for engine in ("vllm", "sglang"):
            root = BACKEND / engine
            for tool in ("reserve_ports", "wait_ready"):
                wrapper = yaml.safe_load((root / tool / "tool.yaml").read_bytes())
                self.assertEqual(wrapper["runtime"]["fanout"], "single")
            start = yaml.safe_load((root / "start/tool.yaml").read_bytes())
            launch = yaml.safe_load((root / "plan_launch/tool.yaml").read_bytes())
            group = launch["spec"]["input"]["properties"]["group"]
            item = start["spec"]["input"]["properties"]["targets"]["items"]
            self.assertEqual(group, item["properties"]["input"]["properties"]["group"])
            path = root / ".skills" / ("deploy-" + engine) / "workflow.yaml"
            steps = yaml.safe_load(path.read_bytes())["steps"]
            heads = {step["id"]: step.get("targets") for step in steps if step["id"] in ("ports", "ready")}
            self.assertEqual(heads, {"ports": [{"ranks": [0]}], "ready": [{"ranks": [0]}]})

    def test_separation_is_advice_for_layouts_only(self):
        schema = self.assert_forwarded("plan_layouts", "separation", ["plan"])
        jsonschema.validate({}, schema)
        jsonschema.validate(None, schema)
        for engine in ("vllm", "sglang"):
            path = BACKEND / engine / "plan_launch/tool.yaml"
            self.assertNotIn("separation", yaml.safe_load(path.read_bytes())["spec"]["input"]["properties"])
