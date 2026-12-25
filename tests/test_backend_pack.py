"""Check that each signed workflow can launch only its own program."""

from pathlib import Path
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "packs/backend/io/flexserv/backend"
ENGINES = ("vllm", "sglang")
TOOLS = {
    "recipes_list",
    "recipe_get",
    "observe",
    "plan_layouts",
    "plan_launch",
    "check_options",
    "reserve_ports",
    "start",
    "wait_ready",
    "status",
    "stop",
}


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_bytes())


def workflow(engine: str) -> Path:
    return PACK / engine / ".skills" / ("deploy-" + engine) / "workflow.yaml"


class BackendPack(unittest.TestCase):
    def test_two_namespaces_have_the_same_public_tools(self):
        for engine in ENGINES:
            self.assertEqual({p.parent.name for p in (PACK / engine).glob("*/tool.yaml")}, TOOLS)
        for tool in TOOLS:
            documents = [
                (PACK / engine / tool / "tool.yaml").read_text().replace(engine, "ENGINE")
                for engine in ENGINES
            ]
            self.assertEqual(documents[0], documents[1], tool)

    def test_workflows_stay_in_their_toolset_and_review_before_reserving(self):
        for engine in ENGINES:
            steps = load(workflow(engine))["steps"]
            self.assertEqual(
                [s["id"] for s in steps],
                [
                    "look",
                    "layouts",
                    "layout",
                    "review",
                    "confirm",
                    "ports",
                    "look_again",
                    "plan",
                    "start",
                    "ready",
                ],
            )
            for step in steps:
                if "call" in step:
                    self.assertIn(step["call"], {f"{engine}.{tool}@2" for tool in TOOLS})
            self.assertNotIn("ports", steps[3]["with"])
            self.assertIn("look_again", steps[7]["with"]["observations"])
            self.assertIn("review.out.digest", steps[7]["with"]["expected_digest"])

    def test_start_requires_the_named_engine_and_dispatches_once_per_rank(self):
        for engine in ENGINES:
            start = load(PACK / engine / "start/tool.yaml")
            target = start["spec"]["input"]["properties"]["targets"]["items"]["properties"]["input"]
            self.assertEqual(target["properties"]["program"], {"const": engine})
            self.assertIn("program", target["required"])
            self.assertEqual(start["runtime"]["distribute"], "all")
            self.assertEqual(start["runtime"]["world"], "fixed")
            self.assertEqual(start["runtime"]["idempotency"], "at_most_once")
            self.assertEqual(start["steps"][-1]["tool"], "io.flexserv.base.proc.start@2")
            self.assertEqual(
                load(PACK / engine / "reserve_ports/tool.yaml")["runtime"]["idempotency"], "at_most_once"
            )

    def test_planning_reads_fresh_inputs_from_native_tools(self):
        for engine in ENGINES:
            for tool, operation in (
                ("plan_layouts", "layouts"),
                ("plan_launch", "launch"),
                ("check_options", "options"),
            ):
                steps = load(PACK / engine / tool / "tool.yaml")["steps"]
                self.assertEqual(
                    [s["tool"] for s in steps],
                    [f"io.flexserv.backend.planner.{name}@2" for name in ("resources", "facts", operation)],
                )
                self.assertEqual(steps[2]["input"]["facts"], "${{steps.facts}}")
                self.assertEqual(steps[2]["input"]["cluster"], "${{steps.resources}}")
