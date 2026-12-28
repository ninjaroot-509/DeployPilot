"""Preview release-link decisions without reading or changing the filesystem."""
import argparse
import json
import re


def release_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value) or value in {".", ".."}:
        raise argparse.ArgumentTypeError("release must be a simple name")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=release_name)
    parser.add_argument("--candidate", required=True, type=release_name)
    parser.add_argument("--simulated-health", required=True, choices=("healthy", "unhealthy"))
    args = parser.parse_args(argv)
    if args.previous == args.candidate:
        parser.error("previous and candidate releases must differ")
    failed = args.simulated_health == "unhealthy"
    plan = {
        "mode": "dry-run",
        "simulated_health": args.simulated_health,
        "initial_target": args.previous,
        "candidate_target": args.candidate,
        "decision": "restore_previous" if failed else "keep_candidate",
        "final_target": args.previous if failed else args.candidate,
    }
    print(json.dumps(plan, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
