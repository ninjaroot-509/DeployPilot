"""Evaluate a simulated response or check an HTTP service on 127.0.0.1."""
import argparse
import http.client
import math
import re


def status_code(value):
    try:
        code = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("HTTP status must be an integer") from exc
    if not 100 <= code <= 599:
        raise argparse.ArgumentTypeError("HTTP status must be between 100 and 599")
    return code


def port_number(value):
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def timeout_seconds(value):
    try:
        timeout = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a number") from exc
    if not math.isfinite(timeout) or not 0 < timeout <= 30:
        raise argparse.ArgumentTypeError("timeout must be greater than 0 and at most 30 seconds")
    return timeout


def request_path(value):
    if not re.fullmatch(r"/[A-Za-z0-9._~/%?=&+-]*", value):
        raise argparse.ArgumentTypeError("path must be an absolute ASCII HTTP path")
    return value


def loopback_status(port, path, timeout):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET", path)
        return connection.getresponse().status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def status_is_healthy(status, expected):
    return status == expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--simulate-status", type=status_code,
                        help="simulated HTTP response status; no request is made")
    source.add_argument("--loopback-port", type=port_number, help="HTTP port on 127.0.0.1")
    parser.add_argument("--expect-status", type=status_code, default=200,
                        help="expected status (default: 200)")
    parser.add_argument("--path", type=request_path, help="loopback request path")
    parser.add_argument("--timeout", type=timeout_seconds, help="loopback timeout in seconds (maximum 30)")
    args = parser.parse_args(argv)
    if args.loopback_port is None:
        if args.path is not None or args.timeout is not None:
            parser.error("--path, --timeout require --loopback-port")
        status = args.simulate_status
        label = "Simulated"
    else:
        status = loopback_status(args.loopback_port, args.path or "/", args.timeout or 2.0)
        if status is None:
            print("Loopback health: unavailable")
            return 1
        label = "Loopback"
    healthy = status_is_healthy(status, args.expect_status)
    print(f"{label} health: {'healthy' if healthy else 'unhealthy'} "
          f"(status {status}, expected {args.expect_status})")
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
