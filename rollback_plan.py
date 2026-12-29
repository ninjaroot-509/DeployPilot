"""Preview release-link decisions without reading or changing the filesystem."""
import argparse
import json
import re

from healthcheck import loopback_status, port_number, request_path, status_code, status_is_healthy, timeout_seconds


def release_name(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value) or value in {".", ".."}:
        raise argparse.ArgumentTypeError("release must be a simple name")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=release_name)
    parser.add_argument("--candidate", required=True, type=release_name)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--simulated-health", choices=("healthy", "unhealthy"))
    source.add_argument("--loopback-port", type=port_number)
    source.add_argument("--simulate-status", type=status_code, help="simulated HTTP status; no request is made")
    parser.add_argument("--path", type=request_path)
    parser.add_argument("--timeout", type=timeout_seconds)
    parser.add_argument("--expect-status", type=status_code)
    args = parser.parse_args(argv)
    if args.previous == args.candidate:
        parser.error("previous and candidate releases must differ")
    if args.simulated_health is not None:
        if args.path is not None or args.timeout is not None or args.expect_status is not None:
            parser.error("--path, --timeout, --expect-status require --loopback-port")
        health = args.simulated_health
        source_name = "simulated"
    else:
        if args.simulate_status is not None:
            if args.path is not None or args.timeout is not None:
                parser.error("--path, --timeout require --loopback-port")
            status = args.simulate_status
            source_name = "simulated_status"
        else:
            status = loopback_status(args.loopback_port, args.path or "/", args.timeout or 2.0)
            source_name = "loopback"
        health = "healthy" if status_is_healthy(status, args.expect_status or 200) else "unhealthy"
    failed = health == "unhealthy"
    plan = {
        "mode": "dry-run",
        "simulated_health": health if source_name == "simulated" else None,
        "health_source": source_name,
        "health": health,
        "initial_target": args.previous,
        "candidate_target": args.candidate,
        "decision": "restore_previous" if failed else "keep_candidate",
        "final_target": args.previous if failed else args.candidate,
    }
    print(json.dumps(plan, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
