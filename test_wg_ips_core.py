#!/usr/bin/env python3
"""
Unit tests for the WireGuard AllowedIPs calculation algorithm.
Run with:
  python3 -m unittest test_wg_ips_core.py
"""
import io
import json
import os
import re
import shutil
import tempfile
import unittest
import ipaddress
from unittest.mock import patch

import wg_ips_cli as cli
import wg_ips_core as core


class TestParseIpList(unittest.TestCase):
    def test_parse_single_ip(self):
        nets = core.parse_ip_list("10.0.0.1")
        self.assertEqual(len(nets), 1)
        self.assertEqual(str(nets[0]), "10.0.0.1/32")

    def test_parse_cidr(self):
        nets = core.parse_ip_list("10.0.0.0/24")
        self.assertEqual(len(nets), 1)
        self.assertEqual(str(nets[0]), "10.0.0.0/24")

    def test_invalid_ip_raises(self):
        with self.assertRaises(ValueError):
            core.parse_ip_list("10.0.0.999")


class TestRangeSubtraction(unittest.TestCase):
    def test_simple_subtraction_single_range(self):
        # Allowed: 10.0.0.0/24 -> [10.0.0.0 - 10.0.0.255]
        # Disallowed: 10.0.0.128/25 -> [128–255]
        allowed_net = ipaddress.ip_network("10.0.0.0/24")
        disallowed_net = ipaddress.ip_network("10.0.0.128/25")

        allowed_ranges = core.nets_to_ranges([allowed_net])
        disallowed_ranges = core.nets_to_ranges([disallowed_net])

        result_ranges = core.subtract_ranges(allowed_ranges, disallowed_ranges)
        # Should leave [10.0.0.0 – 10.0.0.127] => 10.0.0.0/25
        nets = core.ranges_to_networks(result_ranges, 4)
        self.assertEqual(len(nets), 1)
        self.assertEqual(str(nets[0]), "10.0.0.0/25")


class TestCalculateAllowedIps(unittest.TestCase):
    def test_empty_allowed_raises(self):
        with self.assertRaises(ValueError):
            core.calculate_allowed_ips("", "")

    def test_omit_empty_dis(self):
        result = core.calculate_allowed_ips("0.0.0.0/0", "")
        self.assertEqual(result, "AllowedIPs = 0.0.0.0/0")

    def test_example_from_readme(self):
        allowed = "0.0.0.0/0, ::/0"
        disallowed = "37.27.12.178, 10.74.0.3/32, 10.74.0.1"

        result = core.calculate_allowed_ips(allowed, disallowed)

        # Basic sanity checks on structure
        self.assertTrue(result.startswith("AllowedIPs = 0.0.0.0/5, 8.0.0.0/7"))
        self.assertIn("10.74.0.0/32", result)
        self.assertIn("10.74.0.2/32", result)
        self.assertIn("37.27.12.176/31", result)
        self.assertIn("37.27.12.179/32", result)
        self.assertTrue(result.endswith("128.0.0.0/1, ::/0"))

        # Ensure that disallowed IP itself is not included in any remaining network
        _, _, disallowed_ip_str, *_ = disallowed.split(",")
        disallowed_ip_str = disallowed_ip_str.strip()
        dis_ip = ipaddress.ip_address("37.27.12.178")

        nets_str = result.split("=", 1)[1].strip()
        nets = [s.strip() for s in nets_str.split(",")]
        parsed_nets = [
            ipaddress.ip_network(n)
            for n in nets
            if ":" not in n and n  # skip IPv6 here
        ]

        for n in parsed_nets:
            self.assertNotIn(dis_ip, n)

    @staticmethod
    def ip_not_in_allowed(ip: str, result_str: str) -> bool:
        ip_obj = ipaddress.ip_address(ip)
        cidrs = re.findall(r"\d+\.\d+\.\d+\.\d+/\d+", result_str)
        networks = [ipaddress.ip_network(c) for c in cidrs]
        return not any(ip_obj in net for net in networks)

    def test_exclude_cloak_external_ip(self):
        allowed = "0.0.0.0/0"
        disallowed = "37.27.21.100"

        result = core.calculate_allowed_ips(allowed, disallowed)
        self.assertTrue(result.startswith("AllowedIPs = 0.0.0.0/3, 32.0.0.0/6, 36.0.0.0/8, 37.0.0.0/12"))
        self.assertIn("37.16.0.0/13", result)
        self.assertIn("37.24.0.0/15", result)
        self.assertIn("37.26.0.0/16", result)
        self.assertIn("37.27.0.0/20", result)
        self.assertIn("37.27.16.0/22", result)
        self.assertIn("37.27.20.0/24", result)
        self.assertIn("37.27.21.0/26", result)
        self.assertIn("37.27.21.64/27", result)
        self.assertIn("37.27.21.96/30", result)
        self.assertIn("37.27.21.101/32", result)
        self.assertIn("37.27.21.102/31", result)
        self.assertIn("37.27.21.104/29", result)
        self.assertIn("37.27.21.112/28", result)
        self.assertIn("37.27.21.128/25", result)
        self.assertIn("37.27.22.0/23", result)
        self.assertIn("37.27.24.0/21", result)
        self.assertIn("37.27.32.0/19", result)
        self.assertIn("37.27.64.0/18", result)
        self.assertIn("37.27.128.0/17", result)
        self.assertIn("37.28.0.0/14", result)
        self.assertIn("37.32.0.0/11", result)
        self.assertIn("37.64.0.0/10", result)
        self.assertIn("37.128.0.0/9", result)
        self.assertIn("38.0.0.0/7", result)
        self.assertIn("40.0.0.0/5", result)
        self.assertIn("48.0.0.0/4", result)
        self.assertIn("64.0.0.0/2", result)
        self.assertIn("128.0.0.0/1", result)

        self.assertTrue(self.ip_not_in_allowed(disallowed, result))


class TestCalculateUnion(unittest.TestCase):
    def test_disjoint_ranges(self):
        result = core.calculate("union", "10.0.0.0/8", "192.168.0.0/16")
        self.assertIn("10.0.0.0/8", result)
        self.assertIn("192.168.0.0/16", result)

    def test_adjacent_ranges_collapse(self):
        # 10.0.0.0/25 and 10.0.0.128/25 should collapse to 10.0.0.0/24
        result = core.calculate("union", "10.0.0.0/25", "10.0.0.128/25")
        self.assertIn("10.0.0.0/24", result)

    def test_overlapping_ranges_collapse(self):
        result = core.calculate("union", "10.0.0.0/24", "10.0.0.0/25")
        self.assertIn("10.0.0.0/24", result)
        self.assertNotIn("10.0.0.0/25", result)

    def test_ipv4_ipv6_mixed(self):
        result = core.calculate("union", "10.0.0.0/8", "2001:db8::/32")
        self.assertIn("10.0.0.0/8", result)
        self.assertIn("2001:db8::/32", result)


class TestCalculateIntersect(unittest.TestCase):
    def test_full_overlap(self):
        result = core.calculate("intersect", "10.0.0.0/24", "10.0.0.0/24")
        self.assertIn("10.0.0.0/24", result)

    def test_partial_overlap(self):
        # 10.0.0.0/24 ∩ 10.0.0.128/25 = 10.0.0.128/25
        result = core.calculate("intersect", "10.0.0.0/24", "10.0.0.128/25")
        self.assertIn("10.0.0.128/25", result)
        self.assertNotIn("10.0.0.0/25", result)

    def test_no_overlap(self):
        result = core.calculate("intersect", "10.0.0.0/8", "192.168.0.0/16")
        self.assertEqual(result, "AllowedIPs = ")

    def test_ipv6_intersection(self):
        result = core.calculate("intersect", "2001:db8::/32", "2001:db8:1::/48")
        self.assertIn("2001:db8:1::/48", result)


class TestCalculateSymDiff(unittest.TestCase):
    def test_disjoint_is_union(self):
        a = "10.0.0.0/8"
        b = "192.168.0.0/16"
        union_r = core.calculate("union", a, b)
        symdiff_r = core.calculate("symdiff", a, b)
        # For disjoint sets, symdiff == union
        self.assertEqual(
            sorted(union_r.split("=", 1)[1].split(",")),
            sorted(symdiff_r.split("=", 1)[1].split(",")),
        )

    def test_identical_sets_empty(self):
        result = core.calculate("symdiff", "10.0.0.0/8", "10.0.0.0/8")
        self.assertEqual(result, "AllowedIPs = ")

    def test_partial_overlap(self):
        # A = 10.0.0.0/24, B = 10.0.0.128/25 → A△B = 10.0.0.0/25
        result = core.calculate("symdiff", "10.0.0.0/24", "10.0.0.128/25")
        self.assertIn("10.0.0.0/25", result)
        self.assertNotIn("10.0.0.128", result)


class TestCalculateReverse(unittest.TestCase):
    def _ip_in_result(self, ip_str, result_str):
        ip = ipaddress.ip_address(ip_str)
        cidrs = re.findall(r"[\d.]+/\d+", result_str)
        return any(ip in ipaddress.ip_network(c) for c in cidrs)

    def test_reverse_single_ip(self):
        # Desired: only 10.0.0.1/32 → DisallowedIPs = everything else
        result = core.calculate("reverse", "10.0.0.1")
        self.assertTrue(result.startswith("DisallowedIPs = "))
        # 10.0.0.1 must NOT be in DisallowedIPs
        self.assertFalse(self._ip_in_result("10.0.0.1", result))
        # Some other IP must be in DisallowedIPs
        self.assertTrue(self._ip_in_result("8.8.8.8", result))

    def test_reverse_full_internet_gives_empty(self):
        # Desired = 0.0.0.0/0, ::/0 → DisallowedIPs = empty
        result = core.calculate("reverse", "0.0.0.0/0, ::/0")
        self.assertEqual(result, "DisallowedIPs = ")

    def test_reverse_format_label(self):
        result = core.calculate("reverse", "10.0.0.0/8")
        self.assertTrue(result.startswith("DisallowedIPs = "))

    def test_reverse_ipv6(self):
        result = core.calculate("reverse", "2001:db8::/32")
        ip = ipaddress.ip_address("2001:db8::1")
        v6_cidrs = re.findall(r"[0-9a-f:]+/\d+", result)
        for cidr in v6_cidrs:
            try:
                self.assertNotIn(ip, ipaddress.ip_network(cidr))
            except ValueError:
                pass


class TestFormatOutput(unittest.TestCase):
    def _nets(self, *cidrs):
        return [ipaddress.ip_network(c) for c in cidrs]

    def test_wg_format(self):
        nets = self._nets("10.0.0.0/8", "192.168.0.0/16")
        out = core.format_output(nets, "wg")
        self.assertEqual(out, "AllowedIPs = 10.0.0.0/8, 192.168.0.0/16")

    def test_wg_custom_label(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "wg", label="DisallowedIPs")
        self.assertEqual(out, "DisallowedIPs = 10.0.0.0/8")

    def test_wgconf_format(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "wgconf")
        self.assertEqual(out, "[Peer]\nAllowedIPs = 10.0.0.0/8")

    def test_lines_format(self):
        nets = self._nets("10.0.0.0/8", "192.168.0.0/16")
        out = core.format_output(nets, "lines")
        self.assertEqual(out, "10.0.0.0/8\n192.168.0.0/16")

    def test_json_format(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "json")
        data = json.loads(out)
        self.assertEqual(data["cidrs"], ["10.0.0.0/8"])

    def test_iproute_default(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "iproute")
        self.assertEqual(out, "ip route add 10.0.0.0/8 dev wg0")

    def test_iproute_ip_gateway(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "iproute", gateway="192.168.1.1")
        self.assertEqual(out, "ip route add 10.0.0.0/8 via 192.168.1.1")

    def test_iproute_interface(self):
        nets = self._nets("10.0.0.0/8")
        out = core.format_output(nets, "iproute", gateway="eth0")
        self.assertEqual(out, "ip route add 10.0.0.0/8 dev eth0")

    def test_empty_nets_wg(self):
        out = core.format_output([], "wg")
        self.assertEqual(out, "AllowedIPs = ")

    def test_empty_nets_lines(self):
        out = core.format_output([], "lines")
        self.assertEqual(out, "")

    def test_empty_nets_json(self):
        out = core.format_output([], "json")
        self.assertEqual(json.loads(out)["cidrs"], [])


class TestCLIFileInput(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _write(self, filename, content):
        path = os.path.join(self.tmpdir, filename)
        with open(path, "w") as f:
            f.write(content)
        return path

    def test_file_input_allowed(self):
        path = self._write("a.txt", "10.0.0.0/8")
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["-a", f"@{path}"])
        self.assertEqual(ret, 0)
        self.assertTrue(result[0].startswith("AllowedIPs = "))

    def test_file_input_both(self):
        pa = self._write("a.txt", "10.0.0.0/8")
        pb = self._write("b.txt", "10.0.0.1")
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["-a", f"@{pa}", "-d", f"@{pb}"])
        self.assertEqual(ret, 0)
        self.assertNotIn("10.0.0.1/32", result[0])

    def test_cli_op_reverse(self):
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["--op", "reverse", "-a", "10.0.0.0/8"])
        self.assertEqual(ret, 0)
        self.assertTrue(result[0].startswith("DisallowedIPs = "))

    def test_cli_format_json(self):
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["-a", "10.0.0.0/8", "--format", "json"])
        self.assertEqual(ret, 0)
        data = json.loads(result[0])
        self.assertIn("10.0.0.0/8", data["cidrs"])

    def test_cli_format_lines(self):
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["-a", "10.0.0.0/8, 192.168.0.0/16", "--format", "lines"])
        self.assertEqual(ret, 0)
        lines = result[0].split("\n")
        self.assertEqual(len(lines), 2)

    def test_cli_missing_file_returns_1(self):
        ret = cli.main(["-a", "@/nonexistent/file.txt"])
        self.assertEqual(ret, 1)

    def test_cli_invalid_ip_returns_1(self):
        ret = cli.main(["-a", "not-an-ip"])
        self.assertEqual(ret, 1)

    def test_cli_op_union_format_iproute(self):
        result = []
        with patch("builtins.print", side_effect=lambda x: result.append(x)):
            ret = cli.main(["--op", "union", "-a", "10.0.0.0/8", "-d", "192.168.0.0/16",
                            "--format", "iproute", "--gateway", "wg0"])
        self.assertEqual(ret, 0)
        self.assertIn("ip route add", result[0])
        self.assertIn("dev wg0", result[0])


if __name__ == "__main__":
    unittest.main()
