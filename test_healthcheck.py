import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("healthcheck.py")


class SimulatedHealthTest(unittest.TestCase):
    def run_cli(self, *args, cwd):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)

    def test_simulation_rejects_loopback_options_even_at_default_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            for option, value in [('--path', '/'), ('--timeout', '2')]:
                with self.subTest(option=option):
                    result = self.run_cli("--simulate-status", "200",
                                          option, value, cwd=tmp)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("--loopback-port", result.stderr)
                    self.assertEqual(result.stdout, "")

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

    def test_loopback_response_timeout_and_connection_error(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/slow":
                    time.sleep(0.3)
                self.send_response(503 if self.path == "/bad" else 200)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = str(server.server_port)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                for path, timeout, code in (("/", "2", 0), ("/bad", "2", 1), ("/slow", "0.05", 1)):
                    result = self.run_cli("--loopback-port", port, "--path", path, "--timeout", timeout, cwd=tmp)
                    self.assertEqual(result.returncode, code, result.stderr)
                for args in (("--loopback-port", "0"), ("--loopback-port", port, "--timeout", "nan"), ("--loopback-port", port, "--path", "//evil\r\nX: y")):
                    self.assertEqual(self.run_cli(*args, cwd=tmp).returncode, 2)
                self.assertEqual(list(Path(tmp).iterdir()), [])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_cli("--loopback-port", port, "--timeout", "0.2", cwd=tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("unavailable", result.stdout)
