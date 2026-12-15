"""Check alpha version selection using the same shell step as the release job."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class AlphaRelease(unittest.TestCase):
    def test_alpha_selects_official_packs_and_checks_the_numeric_version(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())
        steps = workflow["jobs"]["publish"]["steps"]
        script = next(step["run"] for step in steps if step.get("id") == "release")
        script = script.replace("/usr/bin/python3", '"$PYTHON"')
        version = yaml.safe_load((ROOT / "packs/tapis/io/tapis/pack.yaml").read_text())["version"]
        for tag, success, official_only in [
            (f"pack-v{version}-alpha1", True, True),
            (f"pack-v{version}", True, False),
            ("pack-v0.0.1-alpha1", False, True),
            (f"pack-v{version}-alphaX", False, False),
        ]:
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "output"
                output.touch()
                result = subprocess.run(
                    ["bash", "-ec", script], cwd=ROOT, capture_output=True, text=True,
                    env=dict(os.environ, RELEASE_TAG=tag, GITHUB_OUTPUT=str(output), PYTHON=sys.executable),
                )
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertEqual("official=true" in output.read_text().splitlines(), official_only)
