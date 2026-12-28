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
                raise ConfigError(f"duplicate configuration key: {key!r}")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print the manifest without writing files")
    parser.add_argument("--output", type=Path, help="create the manifest at this path")
    args = parser.parse_args(argv)
    if args.dry_run == (args.output is not None):
        parser.error("choose exactly one of --dry-run or --output")
    try:
        with args.config.open(encoding="utf-8") as source:
            config = yaml.load(source, Loader=UniqueKeyLoader)
        result = yaml.safe_dump(generate(config), sort_keys=False, allow_unicode=True)
        if args.dry_run:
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
