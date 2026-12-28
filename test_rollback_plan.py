import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("rollback_plan.py")


class RollbackPlanTest(unittest.TestCase):
    def run_cli(self, *args, cwd):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)

    def test_failure_plans_restoration_without_touching_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "current").symlink_to("candidate")
            before = (root / "current").readlink()
            result = self.run_cli("--previous", "old", "--candidate", "candidate", "--simulated-health", "unhealthy", cwd=root)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan["decision"], "restore_previous")
            self.assertEqual(plan["final_target"], "old")
            self.assertEqual((root / "current").readlink(), before)
            self.assertEqual([p.name for p in root.iterdir()], ["current"])

    def test_healthy_keeps_candidate_and_invalid_names_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_cli("--previous", "old", "--candidate", "new", "--simulated-health", "healthy", cwd=tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["final_target"], "new")
            for previous, candidate in (("../old", "new"), ("old", "old"), ("old", "a/b")):
                result = self.run_cli("--previous", previous, "--candidate", candidate, "--simulated-health", "unhealthy", cwd=tmp)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
