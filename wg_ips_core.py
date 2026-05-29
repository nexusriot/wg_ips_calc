#!/usr/bin/env python3
"""
Core calculation logic for WireGuard AllowedIPs calculator.
"""

import re
import json as _json
import ipaddress
from typing import List, Tuple

VERSION = 0.4

OPERATIONS = ("subtract", "union", "intersect", "symdiff", "reverse")
FORMATS = ("wg", "wgconf", "lines", "json", "iproute")

OP_LABELS = {
    "subtract": "Subtract (A − B)",
    "union": "Union (A ∪ B)",
    "intersect": "Intersect (A ∩ B)",
    "symdiff": "Sym. Diff (A △ B)",
    "reverse": "Reverse",
}

FMT_LABELS = {
    "wg": "WireGuard",
    "wgconf": "wg-quick [Peer]",
    "lines": "Lines",
    "json": "JSON",
    "iproute": "ip route",
}


def parse_ip_list(text: str):
    """
    Parse a comma / whitespace-separated list of IPs and CIDRs.

    Returns a list of ipaddress.IPv4Network / IPv6Network objects.
    Single IPs are converted to /32 (IPv4) or /128 (IPv6).
    """
    tokens = []
    for part in re.split(r"[,\s]+", text.strip()):
        if not part:
            continue
        tokens.append(part)

    nets = []
    for token in tokens:
        try:
            if "/" in token:
                n = ipaddress.ip_network(token, strict=False)
            else:
                addr = ipaddress.ip_address(token)
                prefix = 32 if addr.version == 4 else 128
                n = ipaddress.ip_network(f"{addr}/{prefix}", strict=False)
            nets.append(n)
        except Exception as e:
            raise ValueError(f"Invalid IP/CIDR '{token}': {e}")
    return nets


def split_networks_by_ip_version(nets):
    v4, v6 = [], []
    for n in nets:
        if n.version == 4:
            v4.append(n)
        else:
            v6.append(n)
    return v4, v6


def nets_to_ranges(nets) -> List[Tuple[int, int]]:
    """Convert networks to inclusive numeric ranges [start, end]."""
    ranges = []
    for n in nets:
        start = int(n.network_address)
        end = int(n.broadcast_address)
        ranges.append([start, end])
    return ranges


def subtract_one_range_list(ranges: List[List[int]], remove_range: List[int]):
    """Subtract one inclusive [c, d] range from a list of inclusive [a, b] ranges."""
    c, d = remove_range
    result = []

    for a, b in ranges:
        # No overlap
        if d < a or c > b:
            result.append([a, b])
            continue

        # Full cover: drop [a, b]
        if c <= a and d >= b:
            continue

        # Partial overlaps
        if c <= a <= d < b:
            result.append([d + 1, b])
            continue

        if a < c <= b <= d:
            result.append([a, c - 1])
            continue

        if a < c and d < b:
            result.append([a, c - 1])
            result.append([d + 1, b])
            continue
    return result


def subtract_ranges(allowed_ranges: List[List[int]], disallowed_ranges: List[List[int]]):
    """Subtract all disallowed ranges from allowed ranges."""
    result = allowed_ranges
    for dr in disallowed_ranges:
        result = subtract_one_range_list(result, dr)
    return result


def intersect_ranges(ranges_a: List[List[int]], ranges_b: List[List[int]]) -> List[List[int]]:
    """Return the intersection of two lists of inclusive [start, end] ranges."""
    result = []
    for a, b in ranges_a:
        for c, d in ranges_b:
            lo, hi = max(a, c), min(b, d)
            if lo <= hi:
                result.append([lo, hi])
    return result


def ranges_to_networks(ranges: List[List[int]], version: int):
    """
    Convert inclusive [start, end] ranges back to a minimal set of CIDRs.
    Uses ipaddress.summarize_address_range + collapse_addresses.
    """
    if not ranges:
        return []

    addr_cls = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address

    nets = []
    for start, end in ranges:
        nets.extend(ipaddress.summarize_address_range(addr_cls(start), addr_cls(end)))

    nets = list(ipaddress.collapse_addresses(nets))
    nets.sort(key=lambda n: int(n.network_address))
    return nets


def _is_ip_like(s: str) -> bool:
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


def format_output(nets, fmt: str = "wg", label: str = "AllowedIPs", gateway: str = None) -> str:
    """
    Format a list of networks into the requested output format.

    fmt:
      wg       – AllowedIPs = x, y, z
      wgconf   – [Peer]\\nAllowedIPs = x, y, z
      lines    – one CIDR per line
      json     – {"cidrs": [...]}
      iproute  – ip route add CIDR dev wg0  (or via <gateway>)
    """
    if fmt == "lines":
        return "\n".join(str(n) for n in nets)

    if fmt == "json":
        return _json.dumps({"cidrs": [str(n) for n in nets]}, indent=2)

    if fmt == "wgconf":
        joined = ", ".join(str(n) for n in nets)
        return f"[Peer]\n{label} = {joined}"

    if fmt == "iproute":
        if gateway:
            suffix = f"via {gateway}" if _is_ip_like(gateway) else f"dev {gateway}"
        else:
            suffix = "dev wg0"
        return "\n".join(f"ip route add {n} {suffix}" for n in nets)

    # default: wg
    return f"{label} = {', '.join(str(n) for n in nets)}"


def calculate(op: str, text_a: str, text_b: str = "", fmt: str = "wg", gateway: str = None) -> str:
    """
    Unified calculation entry point.

    op:  subtract | union | intersect | symdiff | reverse
    fmt: wg | wgconf | lines | json | iproute
    """
    if op not in OPERATIONS:
        raise ValueError(f"Unknown operation '{op}'. Choose from: {', '.join(OPERATIONS)}")

    if not text_a.strip():
        raise ValueError("Set A (first input) is empty.")

    nets_a = parse_ip_list(text_a)

    if op == "reverse":
        full = parse_ip_list("0.0.0.0/0, ::/0")
        full_v4, full_v6 = split_networks_by_ip_version(full)
        desired_v4, desired_v6 = split_networks_by_ip_version(nets_a)

        result_v4 = ranges_to_networks(
            subtract_ranges(nets_to_ranges(full_v4), nets_to_ranges(desired_v4)), 4
        )
        result_v6 = ranges_to_networks(
            subtract_ranges(nets_to_ranges(full_v6), nets_to_ranges(desired_v6)), 6
        )
        return format_output(result_v4 + result_v6, fmt, "DisallowedIPs", gateway)

    nets_b = parse_ip_list(text_b) if text_b.strip() else []

    if op == "union":
        v4, v6 = split_networks_by_ip_version(nets_a + nets_b)
        result_v4 = sorted(ipaddress.collapse_addresses(v4), key=lambda n: int(n.network_address))
        result_v6 = sorted(ipaddress.collapse_addresses(v6), key=lambda n: int(n.network_address))
        return format_output(result_v4 + result_v6, fmt, "AllowedIPs", gateway)

    a_v4, a_v6 = split_networks_by_ip_version(nets_a)
    b_v4, b_v6 = split_networks_by_ip_version(nets_b)
    a_ranges_v4, a_ranges_v6 = nets_to_ranges(a_v4), nets_to_ranges(a_v6)
    b_ranges_v4, b_ranges_v6 = nets_to_ranges(b_v4), nets_to_ranges(b_v6)

    if op == "intersect":
        result_v4 = ranges_to_networks(intersect_ranges(a_ranges_v4, b_ranges_v4), 4)
        result_v6 = ranges_to_networks(intersect_ranges(a_ranges_v6, b_ranges_v6), 6)
        return format_output(result_v4 + result_v6, fmt, "AllowedIPs", gateway)

    if op == "symdiff":
        # (A − B) ∪ (B − A) — always disjoint, safe to combine
        diff_ab_v4 = subtract_ranges(a_ranges_v4, b_ranges_v4)
        diff_ba_v4 = subtract_ranges(b_ranges_v4, a_ranges_v4)
        diff_ab_v6 = subtract_ranges(a_ranges_v6, b_ranges_v6)
        diff_ba_v6 = subtract_ranges(b_ranges_v6, a_ranges_v6)
        result_v4 = ranges_to_networks(diff_ab_v4 + diff_ba_v4, 4)
        result_v6 = ranges_to_networks(diff_ab_v6 + diff_ba_v6, 6)
        return format_output(result_v4 + result_v6, fmt, "AllowedIPs", gateway)

    # subtract (default)
    result_v4 = ranges_to_networks(subtract_ranges(a_ranges_v4, b_ranges_v4), 4)
    result_v6 = ranges_to_networks(subtract_ranges(a_ranges_v6, b_ranges_v6), 6)
    return format_output(result_v4 + result_v6, fmt, "AllowedIPs", gateway)


def calculate_allowed_ips(allowed_text: str, disallowed_text: str) -> str:
    """
    High-level API: compute the final AllowedIPs string.

    Takes raw user text, returns a single string:
      "AllowedIPs = 0.0.0.0/5, 8.0.0.0/7, ..., ::/0"
    or "AllowedIPs =" if nothing remains.
    """
    if not allowed_text.strip():
        raise ValueError("Allowed IPs field is empty.")
    return calculate("subtract", allowed_text, disallowed_text, "wg")
