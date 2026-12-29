import subprocess
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().with_name("deploypilot.py")


class GeneratorTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)

    def test_check_validates_each_format_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            for extra in ((), ("--format", "nginx"), ("--format", "systemd", "--user", "deploy", "--wsgi-module", "demo.wsgi")):
                result = self.run_cli(config, "--check", *extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "Configuration valid\n")
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            for extra in (("--format", "systemd"), ("--format", "systemd", "--user", "root", "--wsgi-module", "demo.wsgi"), ("--format", "nginx", "--user", "deploy"), ("--dry-run",)):
                result = self.run_cli(config, "--check", *extra)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
            config.write_text("name: demo\ndomain: 'bad;host'\nproject_dir: /srv/demo\n")
            self.assertNotEqual(self.run_cli(config, "--check", "--format", "nginx").returncode, 0)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze unavailable")
    def test_celery_worker_unit_passes_native_verifier(self):
        with tempfile.TemporaryDirectory(prefix="deploypilot-") as tmp:
            root = Path(tmp)
            celery = root / ".venv" / "bin" / "celery"
            celery.parent.mkdir(parents=True)
            celery.write_text("#!/bin/sh\nexit 0\n")
            celery.chmod(0o755)
            config = root / "config.yml"
            config.write_text(f"name: demo\ndomain: example.com\nproject_dir: {root}\n")
            result = self.run_cli(config, "--format", "celery", "--dry-run", "--user", "deploy", "--celery-app", "demo.celery")
            self.assertEqual(result.returncode, 0, result.stderr)
            unit = root / "demo-celery.service"
            unit.write_text(result.stdout)
            verified = subprocess.run(["systemd-analyze", "verify", str(unit)], capture_output=True, text=True)
            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_celery_worker_preview_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            args = (config, "--format", "celery", "--user", "deploy", "--celery-app", "demo.celery")
            result = self.run_cli(*args, "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("User=deploy\nWorkingDirectory=/srv/demo\n", result.stdout)
            self.assertIn("ExecStart=/srv/demo/.venv/bin/celery -A demo.celery worker --loglevel=INFO\n", result.stdout)
            self.assertEqual(self.run_cli(*args, "--check").stdout, "Configuration valid\n")
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            for extra in (("--user", "root", "--celery-app", "demo"), ("--user", "deploy", "--celery-app", "demo;bad"), ("--user", "deploy"), ("--celery-app", "demo")):
                result = self.run_cli(config, "--format", "celery", "--dry-run", *extra)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
            self.assertNotEqual(self.run_cli(*args, "--output", root / "unit").returncode, 0)
            self.assertFalse((root / "unit").exists())

    def test_nginx_preview_is_read_only_and_rejects_invalid_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            result = self.run_cli(config, "--format", "nginx", "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("server_name example.com;", result.stdout)
            self.assertIn("proxy_pass http://127.0.0.1:8000;", result.stdout)
            self.assertIn("proxy_set_header Host $host;", result.stdout)
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            config.write_text("name: demo\ndomain: 'example.com;bad'\nproject_dir: /srv/demo\n")
            result = self.run_cli(config, "--format", "nginx", "--dry-run")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotEqual(self.run_cli(config, "--format", "nginx", "--output", root / "site").returncode, 0)
            self.assertFalse((root / "site").exists())

    def test_systemd_preview_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            args = (config, "--format", "systemd", "--dry-run", "--user", "deploy", "--wsgi-module", "demo.wsgi")
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("User=deploy\nWorkingDirectory=/srv/demo\n", result.stdout)
            self.assertIn("ExecStart=/srv/demo/.venv/bin/gunicorn --bind 127.0.0.1:8000 demo.wsgi:application\n", result.stdout)
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            for user, module in (("root", "demo.wsgi"), ("deploy\nUser=root", "demo.wsgi"), ("deploy", "demo;bad")):
                result = self.run_cli(config, "--format", "systemd", "--dry-run", "--user", user, "--wsgi-module", module)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
            self.assertNotEqual(self.run_cli(config, "--format", "systemd", "--output", root / "unit").returncode, 0)
            self.assertFalse((root / "unit").exists())

    def test_dry_run_produces_yaml_without_modifying_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            result = self.run_cli(config, "--dry-run")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(yaml.safe_load(result.stdout), {"version": 1, "application": {"name": "demo", "domain": "example.com", "project_dir": "/srv/demo"}})
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})

    def test_output_is_exclusive_and_invalid_input_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, output = root / "config.yml", root / "out.yml"
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/demo\n")
            self.assertEqual(self.run_cli(config, "--output", output).returncode, 0)
            original = output.read_bytes()
            self.assertNotEqual(self.run_cli(config, "--output", output).returncode, 0)
            self.assertEqual(output.read_bytes(), original)
            config.write_text("name: demo\ndomain: example.com\nproject_dir: /srv/../etc\n")
            output.unlink()
            self.assertNotEqual(self.run_cli(config, "--output", output).returncode, 0)
            self.assertFalse(output.exists())

    def test_invalid_yaml_and_unknown_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.yml"
            for content in ("[invalid", "name: demo\ndomain: example.com\nproject_dir: /srv/demo\nextra: true\n"):
                config.write_text(content)
                result = self.run_cli(config, "--dry-run")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_duplicate_key_reports_location_without_echoing_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.yml"
            config.write_text("app:\n  SYNTHETIC_MARKER: a\n  SYNTHETIC_MARKER: b\n")
            result = self.run_cli(config, "--check")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("duplicate configuration key at line 3, column 3", result.stderr)
            self.assertNotIn("SYNTHETIC_MARKER", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_duplicate_keys_do_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, output = Path(tmp) / "config.yml", Path(tmp) / "out.yml"
            config.write_text("name: demo\nname: other\ndomain: example.com\nproject_dir: /srv/demo\n")
            for args in (("--dry-run",), ("--output", output)):
                result = self.run_cli(config, *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("duplicate configuration key", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(output.exists())
