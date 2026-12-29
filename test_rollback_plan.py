import json
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("rollback_plan.py")


class RollbackPlanTest(unittest.TestCase):
    def run_cli(self, *args, cwd):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)

    def test_simulated_http_status_decides_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "current").symlink_to("candidate")
            for status, expected, decision, target in [("503", "200", "restore_previous", "old"), ("200", "200", "keep_candidate", "candidate"), ("503", "503", "keep_candidate", "candidate")]:
                with self.subTest(status=status, expected=expected):
                    result = self.run_cli("--previous", "old", "--candidate", "candidate", "--simulate-status", status, "--expect-status", expected, cwd=root)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    plan = json.loads(result.stdout)
                    self.assertEqual((plan["health_source"], plan["decision"], plan["final_target"]), ("simulated_status", decision, target))
                    self.assertEqual((root / "current").readlink(), Path("candidate"))
                    self.assertEqual([p.name for p in root.iterdir()], ["current"])
            for args in [("--simulate-status", "99"), ("--simulate-status", "200", "--path", "/"), ("--simulate-status", "200", "--simulated-health", "healthy")]:
                result = self.run_cli("--previous", "old", "--candidate", "candidate", *args, cwd=root)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_simulation_rejects_loopback_options_even_at_default_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            for option, value in [('--path', '/'), ('--timeout', '2'), ('--expect-status', '200')]:
                with self.subTest(option=option):
                    result = self.run_cli("--previous", "a", "--candidate", "b", "--simulated-health", "healthy",
                                          option, value, cwd=tmp)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("--loopback-port", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_loopback_connection_failure_plans_restore_without_touching_link(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            root = Path(tmp)
            (root / "current").symlink_to("candidate")
            result = self.run_cli("--previous", "old", "--candidate", "candidate", "--loopback-port", str(sock.getsockname()[1]), "--timeout", "0.2", cwd=root)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual((plan["health_source"], plan["health"], plan["decision"], plan["final_target"]), ("loopback", "unhealthy", "restore_previous", "old"))
            self.assertEqual(str((root / "current").readlink()), "candidate")

    def test_healthy_loopback_plans_keep_candidate(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                result = self.run_cli("--previous", "old", "--candidate", "new", "--loopback-port", str(server.server_port), cwd=tmp)
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual((plan["health"], plan["decision"], plan["final_target"]), ("healthy", "keep_candidate", "new"))
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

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
