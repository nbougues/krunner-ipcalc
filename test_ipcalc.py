#!/usr/bin/env python3
"""Offline checks for the ipcalc KRunner plugin (no D-Bus needed)."""
import importlib.util
import sys

spec = importlib.util.spec_from_file_location(
    "ipcalc_runner",
    "/home/nicolas/src/krunner-ipcalc/ipcalc_runner.py",
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

CASES = [
    # (query, expected substring lines)
    ("192.168.0.23/29", [
        "Address    192.168.0.23",
        "Netmask    255.255.255.248  (/29)",
        "Wildcard   0.0.0.7",
        "Network    192.168.0.16",
        "Broadcast  192.168.0.23",
        "Hosts      192.168.0.17 - 192.168.0.22",
        "Usable     6",
    ]),
    ("10.0.0.1/8", ["Network    10.0.0.0", "Broadcast  10.255.255.255",
                    "Usable     16,777,214"]),
    ("172.16.5.130/26", ["Network    172.16.5.128", "Broadcast  172.16.5.191",
                         "Hosts      172.16.5.129 - 172.16.5.190",
                         "Usable     62"]),
    ("255.255.255.255/32", ["Usable     1", "single address"]),
    ("0.0.0.0/0", ["Broadcast  255.255.255.255", "Usable     4,294,967,294"]),
    ("192.168.1.1/31", ["Usable     2", "RFC 3074"]),
    # bare address, no prefix
    ("8.8.8.8", ["Netmask    255.255.255.255  (/32)"]),
    # IPv6
    ("2001:db8::1/64", [
        "Prefix     /64",
        "Network    2001:0db8:0000:0000:0000:0000:0000:0000",
        "Compressed 2001:db8::",
        "Last       2001:0db8:0000:0000:ffff:ffff:ffff:ffff",
        "Usable     18,446,744,073,709,551,616",
    ]),
    ("2001:db8::1", ["Prefix     /128", "Usable     1"]),
    ("fe80::1/10", ["Prefix     /10"]),
    ("::1/128", ["Address    ::1"]),
    # embedded in a phrase
    ("subnet 192.168.0.23/29", ["Network    192.168.0.16"]),
    ("::/0", ["Prefix     /0"]),
    ("2001:db8::", ["Compressed 2001:db8::"]),
    ("::ffff:192.0.2.1/128", ["Address    ::ffff:192.0.2.1"]),
]

NEGATIVE = [
    "host 192.168.0.23/29 up",
    "", " ", "hello", "1.2.3.4.5", "256.1.1.1", "192.168.0.23/33",
    "10.0.0.1/2560", "12:30", "10:30", "2001:db8::1/129", ":::1",
    "192.168.0.23/29 extra words here that are long", "v1.2.3",
    "1.2.3", "::/999999",
]

fails = 0
for query, expected in CASES:
    info = m.parse_query(query)
    if info is None:
        print(f"FAIL  {query!r}: no match")
        fails += 1
        continue
    for exp in expected:
        if exp not in info["body"]:
            print(f"FAIL  {query!r}: missing {exp!r}")
            print(info["body"])
            fails += 1
    # every match must be a real D-Bus tuple that boxes into a Variant
    from dasbus.typing import get_variant
    for t in m.build_matches(query):
        assert isinstance(t, tuple) and len(t) == 6, t
        assert isinstance(t[3], int) and isinstance(t[4], float), t
        v = get_variant("a(sssida{sv})", [t])
        assert v.unpack()[0][0].startswith("ipcalc:///"), v

for query in NEGATIVE:
    info = m.parse_query(query)
    if info is not None:
        print(f"FAIL  {query!r}: should not match, got {info['title']!r}")
        fails += 1

print()
print("=" * 62)
print(m.parse_query("192.168.0.23/29")["body"])
print("-" * 62)
print(m.parse_query("2001:db8::1/64")["body"])
print("=" * 62)
print(f"{len(CASES) + len(NEGATIVE)} checks, {fails} failures")
sys.exit(1 if fails else 0)
