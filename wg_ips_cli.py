#!/usr/bin/env python3
"""
CLI wrapper for WireGuard AllowedIPs calculator.

Examples:
  python3 wg_ips_cli.py -a "0.0.0.0/0, ::/0" -d "27.27.27.27, 10.27.0.27/32"
  python3 wg_ips_cli.py --op reverse -a "10.0.0.0/8, 192.168.0.0/16"
  python3 wg_ips_cli.py --op union -a "10.0.0.0/8" -b "192.168.0.0/16"
  python3 wg_ips_cli.py -a @allowed.txt -d @disallowed.txt --format lines
  python3 wg_ips_cli.py -a - --format json   # read Set A from stdin
"""

import sys
import argparse

from wg_ips_core import calculate, OPERATIONS, FORMATS, VERSION


def resolve_input(arg: str) -> str:
    """
    Resolve an input argument:
      @path  – read from file at path
      -      – read from stdin
      other  – use as literal text
    """
    if arg is None:
        return ""
    if arg == "-":
        return sys.stdin.read()
    if arg.startswith("@"):
        path = arg[1:]
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except OSError as e:
            raise ValueError(f"Cannot read file '{path}': {e}")
    return arg


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="WireGuard AllowedIPs calculator (CLI) v%.1f" % VERSION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
operations:
  subtract   A minus B (default). -d / --disallowed is Set B.
  union      A ∪ B (collapse both sets into one minimal prefix list).
  intersect  A ∩ B (keep only ranges present in both sets).
  symdiff    Symmetric difference: ranges in A or B but not both.
  reverse    Compute DisallowedIPs = 0.0.0.0/0 − A. -d is ignored.

input shortcuts:
  -a @file   read Set A from a file
  -a -       read Set A from stdin
  (same for -b / -d)

formats:
  wg         AllowedIPs = x, y, z  (default)
  wgconf     [Peer]\\nAllowedIPs = x, y, z
  lines      one CIDR per line
  json       {"cidrs": [...]}
  iproute    ip route add CIDR dev wg0  (see --gateway)
""",
    )
    parser.add_argument(
        "-a",
        "--allowed",
        required=True,
        metavar="NETS",
        help="Set A: IPs/CIDRs (comma/whitespace-separated), @file, or - for stdin",
    )
    parser.add_argument(
        "-d",
        "-b",
        "--disallowed",
        "--set-b",
        default="",
        metavar="NETS",
        dest="disallowed",
        help="Set B: IPs/CIDRs (comma/whitespace-separated), @file, or - for stdin",
    )
    parser.add_argument(
        "--op",
        choices=OPERATIONS,
        default="subtract",
        help="Operation to perform (default: subtract)",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=FORMATS,
        default="wg",
        dest="fmt",
        help="Output format (default: wg)",
    )
    parser.add_argument(
        "--gateway",
        default=None,
        metavar="GW",
        help="For iproute format: gateway IP (→ via GW) or interface (→ dev GW). Default: dev wg0",
    )

    args = parser.parse_args(argv)

    try:
        text_a = resolve_input(args.allowed)
        text_b = resolve_input(args.disallowed)
        result = calculate(args.op, text_a, text_b, args.fmt, args.gateway)
    except ValueError as e:
        print(f"Input error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 2

    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
