"""Generate a local deployment manifest without executing deployment commands."""
import argparse
import re
import sys
from pathlib import Path

import yaml


class ConfigError(ValueError):
    pass


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                duplicate = key in seen
                seen.add(key)
            except TypeError as exc:
                raise ConfigError("configuration keys must be hashable") from exc
            if duplicate:
                mark = key_node.start_mark
                raise ConfigError(
                    f"duplicate configuration key at line {mark.line + 1}, column {mark.column + 1}"
                )
        return super().construct_mapping(node, deep=deep)


def generate(config):
    if not isinstance(config, dict) or set(config) != {"name", "domain", "project_dir"}:
        raise ConfigError("configuration must contain exactly name, domain and project_dir")
    name, domain, directory = (config[key] for key in ("name", "domain", "project_dir"))
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", name):
        raise ConfigError("name must contain lowercase letters, numbers or hyphens")
    if not isinstance(domain, str) or len(domain) > 253 or not all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
        for part in domain.split(".")
    ):
        raise ConfigError("domain must be a valid hostname")
    if not isinstance(directory, str) or not re.fullmatch(r"/(?:[a-zA-Z0-9_.-]+/)*[a-zA-Z0-9_.-]+", directory) or any(
        part in {".", ".."} for part in directory.split("/")
    ):
        raise ConfigError("project_dir must be a safe absolute path")
    return {"version": 1, "application": {"name": name, "domain": domain, "project_dir": directory}}


def systemd_unit(application, user, wsgi):
    if not user or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user) or user == "root":
        raise ConfigError("systemd user must be a non-root lowercase account name")
    if not wsgi or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", wsgi):
        raise ConfigError("WSGI module must be a dotted Python module name")
    name, directory = application["name"], application["project_dir"]
    return (f"[Unit]\nDescription=Gunicorn for {name}\nAfter=network.target\n\n"
            f"[Service]\nUser={user}\nWorkingDirectory={directory}\n"
            f"ExecStart={directory}/.venv/bin/gunicorn --bind 127.0.0.1:8000 {wsgi}:application\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=multi-user.target\n")


def celery_unit(application, user, app):
    if not user or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user) or user == "root":
        raise ConfigError("systemd user must be a non-root lowercase account name")
    if not app or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", app):
        raise ConfigError("Celery app must be a dotted Python module name")
    name, directory = application["name"], application["project_dir"]
    return (f"[Unit]\nDescription=Celery worker for {name}\nAfter=network.target\n\n"
            f"[Service]\nUser={user}\nWorkingDirectory={directory}\n"
            f"ExecStart={directory}/.venv/bin/celery -A {app} worker --loglevel=INFO\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=multi-user.target\n")


def nginx_config(application):
    return ("server {\n    listen 80;\n"
            f"    server_name {application['domain']};\n\n"
            "    location / {\n        proxy_pass http://127.0.0.1:8000;\n"
            "        proxy_set_header Host $host;\n"
            "        proxy_set_header X-Real-IP $remote_addr;\n"
            "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
            "        proxy_set_header X-Forwarded-Proto $scheme;\n    }\n}\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="print the result without writing files")
    mode.add_argument("--output", type=Path, help="create the manifest at this path")
    mode.add_argument("--check", action="store_true", help="validate inputs without producing a configuration")
    parser.add_argument("--format", choices=("manifest", "systemd", "nginx", "celery"), default="manifest")
    parser.add_argument("--user", help="non-root service account for systemd preview")
    parser.add_argument("--wsgi-module", help="dotted Django WSGI module for systemd preview")
    parser.add_argument("--celery-app", help="dotted Celery application module")
    args = parser.parse_args(argv)
    if args.format in {"systemd", "nginx", "celery"} and args.output is not None:
        parser.error("template generation currently requires --dry-run")
    if args.user and args.format not in {"systemd", "celery"}:
        parser.error("--user requires --format systemd or celery")
    if args.wsgi_module and args.format != "systemd":
        parser.error("--wsgi-module requires --format systemd")
    if args.celery_app and args.format != "celery":
        parser.error("--celery-app requires --format celery")
    try:
        with args.config.open(encoding="utf-8") as source:
            config = yaml.load(source, Loader=UniqueKeyLoader)
        manifest = generate(config)
        if args.format == "systemd":
            result = systemd_unit(manifest["application"], args.user, args.wsgi_module)
        elif args.format == "celery":
            result = celery_unit(manifest["application"], args.user, args.celery_app)
        elif args.format == "nginx":
            result = nginx_config(manifest["application"])
        else:
            result = yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True)
        if args.check:
            print("Configuration valid")
        elif args.dry_run:
            sys.stdout.write(result)
        else:
            with args.output.open("x", encoding="utf-8") as destination:
                destination.write(result)
    except (OSError, UnicodeError, yaml.YAMLError, ConfigError) as exc:
        print(f"deploypilot: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
