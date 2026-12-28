"""Evaluate a simulated HTTP health response without contacting a server."""
import argparse


def status_code(value):
    try:
        code = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("HTTP status must be an integer") from exc
    if not 100 <= code <= 599:
        raise argparse.ArgumentTypeError("HTTP status must be between 100 and 599")
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate-status", required=True, type=status_code,
                        help="simulated HTTP response status; no request is made")
    parser.add_argument("--expect-status", type=status_code, default=200,
                        help="expected status (default: 200)")
    args = parser.parse_args(argv)
    healthy = args.simulate_status == args.expect_status
    print(f"Simulated health: {'healthy' if healthy else 'unhealthy'} "
          f"(status {args.simulate_status}, expected {args.expect_status})")
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
