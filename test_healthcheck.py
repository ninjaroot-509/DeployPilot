import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("healthcheck.py")


class SimulatedHealthTest(unittest.TestCase):
    def run_cli(self, *args, cwd):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)

    def test_match_and_mismatch_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for status, expected, code, label in (("200", "200", 0, "healthy"), ("503", "200", 1, "unhealthy"), ("204", "204", 0, "healthy")):
                result = self.run_cli("--simulate-status", status, "--expect-status", expected, cwd=root)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(label, result.stdout)
            self.assertEqual(list(root.iterdir()), [])

    def test_invalid_and_missing_status_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            for args in ((), ("--simulate-status", "99"), ("--simulate-status", "600"), ("--simulate-status", "abc"), ("--simulate-status", "200", "--expect-status", "0")):
                result = self.run_cli(*args, cwd=tmp)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
