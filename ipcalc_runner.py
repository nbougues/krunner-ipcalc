#!/usr/bin/python3
"""
KRunner plugin: IPv4 / IPv6 subnet calculator.

Type an address or a CIDR block in KRunner (Alt+Space) and get the netmask,
network, broadcast, host range and the number of usable hosts.

Implemented as a D-Bus runner (org.kde.krunner1), which is the supported way
to ship a Python KRunner plugin on Plasma 6: KRunner starts this process on
demand through D-Bus activation and it idles itself out when unused.

Requires: python3-dasbus, python3-gi (GLib main loop), wl-clipboard (copy).
"""

from __future__ import annotations

import ipaddress
import os
import re
import subprocess
import sys
import time

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

from dasbus.connection import SessionMessageBus  # noqa: E402
from dasbus.server.handler import GLibServer  # noqa: E402
from dasbus.typing import get_variant, unwrap_variant  # noqa: E402

VERSION = "1.0"

BUS_NAME = "org.kde.ipcalc"
OBJECT_PATH = "/runner"
IFACE = "org.kde.krunner1"

# KRunner::QueryMatch::Type
TYPE_REMOTE_SOURCE = 100

# Quit after this many seconds without a query, so D-Bus activation can pick
# us up again next time and we never linger as a zombie process.
IDLE_TIMEOUT_SEC = 300

# --------------------------------------------------------------------------
# D-Bus introspection XML
# --------------------------------------------------------------------------
XML = """
<node>
  <interface name="org.kde.krunner1">
    <method name="Match">
      <arg type="s" name="query" direction="in"/>
      <arg type="a(sssida{sv})" name="matches" direction="out"/>
    </method>
    <method name="Run">
      <arg type="s" name="matchId" direction="in"/>
      <arg type="s" name="actionId" direction="in"/>
    </method>
    <method name="Actions">
      <arg type="a(sss)" name="actions" direction="out"/>
    </method>
    <method name="Teardown"/>
    <method name="SetActivationToken">
      <arg type="s" name="token" direction="in"/>
    </method>
    <method name="Config">
      <arg type="a{sv}" name="config" direction="out"/>
    </method>
  </interface>
</node>
"""

# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

# A dotted quad.
RE_V4 = re.compile(
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
    r"(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}"
)

# The canonical IPv6 pattern (RFC 4291 style, with :: compression and an
# optional dotted-quad tail). Matching is anchored, so "::1" cannot be matched
# as a substring of itself the way a looser pattern would allow.
RE_V6 = re.compile(
    r"(?:"
    r"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,7}:"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,6}:[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,5}(?::[0-9A-Fa-f]{1,4}){1,2}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,4}(?::[0-9A-Fa-f]{1,4}){1,3}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,3}(?::[0-9A-Fa-f]{1,4}){1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,2}(?::[0-9A-Fa-f]{1,4}){1,5}"
    r"|[0-9A-Fa-f]{1,4}:(?::[0-9A-Fa-f]{1,4}){1,6}"
    r"|:(?::[0-9A-Fa-f]{1,4}){1,7}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,4}:"
    + RE_V4.pattern
    + r"|(?::[0-9A-Fa-f]{1,4}){1,4}:" + RE_V4.pattern
    +    r"|:(?:(?::[0-9A-Fa-f]{1,4}){1,5}:" + RE_V4.pattern + r")?"
    r"|::"  # the unspecified address
    r")"
)

MAX_PREFIX_DIGITS = 3


class CalcError(ValueError):
    """The query looked like an address but did not parse."""


def _fmt_v6(addr: ipaddress.IPv6Address) -> str:
    """Full, uncompressed IPv6 form: easier to read a prefix boundary."""
    return addr.exploded.replace(":0000", ":0000")


def _count_human(n: int) -> str:
    """2^x style human readable count."""
    if n <= 0:
        return "0"
    exponent = n.bit_length() - 1
    if 2**exponent == n and exponent >= 10:
        return f"{n:,} (2^{exponent})"
    return f"{n:,}"


def describe(ip, prefix, raw_query: str) -> dict:
    """Build the result block for an address/prefix pair."""

    if ip.version == 4:
        if prefix is None:
            prefix = 32
        if prefix > 32:
            raise CalcError(f"IPv4 prefix /{prefix} is out of range (0-32)")
        net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
        mask = net.netmask
        wildcard = ipaddress.IPv4Address(int(net.netmask) ^ 0xFFFFFFFF)
        network = net.network_address
        broadcast = net.broadcast_address
        total = net.num_addresses
        if prefix == 32:
            usable = 1
            first = last = network
            host_note = "single address"
        elif prefix == 31:
            usable = 2  # RFC 3074 point-to-point link
            first, last = network, broadcast
            host_note = "usable hosts (RFC 3074 point-to-point)"
        else:
            usable = max(total - 2, 0)
            first = network + 1 if usable else network
            last = broadcast - 1 if usable else broadcast
            host_note = "usable hosts (network and broadcast excluded)"

        lines = [
            f"Address    {ip}",
            f"Netmask    {mask}  (/{prefix})",
            f"Wildcard   {wildcard}",
            f"Network    {network}",
            f"Broadcast  {broadcast}",
            f"Hosts      {first} - {last}",
            f"Usable     {usable:,}   {host_note}",
            f"Total      {total:,} addresses",
        ]
        if prefix <= 24:
            arpa = ".".join(str(o) for o in reversed(network.packed))
            lines.append(f"Reverse    {arpa}.in-addr.arpa")

        body = "\n".join(lines)
        title = f"{network}/{prefix} — netmask {mask}"
        subtext = (
            "single address"
            if prefix == 32
            else f"{first} – {last} · {usable:,} usable hosts"
        )
        quick = [
            ("net", str(network)),
            ("netmask", str(mask)),
            ("cidr", f"{network}/{prefix}"),
            ("hosts", f"{first}-{last}"),
        ]
        if prefix < 32:
            quick.append(("bcast", str(broadcast)))
        icon = "network-server"

    else:
        if prefix is None:
            prefix = 128
        if prefix > 128:
            raise CalcError(f"IPv6 prefix /{prefix} is out of range (0-128)")
        net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
        network = net.network_address
        last = net.broadcast_address  # last address of the prefix
        total = net.num_addresses
        if prefix == 128:
            first = network
            usable = 1
            host_note = "single address"
        else:
            first = network
            usable = total
            host_note = "addresses (IPv6 has no broadcast / reserved hosts)"

        lines = [
            f"Address    {ip}",
            f"Prefix     /{prefix}",
            f"Netmask    {_fmt_v6(net.netmask)}",
            f"Network    {_fmt_v6(network)}",
            f"Compressed {network.compressed}",
            f"First      {_fmt_v6(first)}",
            f"Last       {_fmt_v6(last)}",
            f"Usable     {usable:,}   {host_note}",
            f"Total      {_count_human(total)} addresses",
        ]
        if prefix <= 64:
            nib = network.exploded.replace(":", "")
            arpa = ".".join(reversed(nib))
            lines.append(f"Reverse    {arpa}.ip6.arpa")

        body = "\n".join(lines)
        title = f"{network.compressed}/{prefix}"
        subtext = (
            "single address"
            if prefix == 128
            else f"{_count_human(total)} addresses · no broadcast in IPv6"
        )
        quick = [
            ("net", network.compressed),
            ("cidr", f"{network.compressed}/{prefix}"),
            ("netmask", net.netmask.compressed),
            ("last", last.compressed),
        ]
        icon = "network-workgroup"

    return {
        "title": title,
        "subtext": subtext,
        "body": body,
        "icon": icon,
        "quick": quick,
        "query": raw_query,
    }


def parse_query(query: str):
    """Return a describe() dict for query, or None if it is not an address."""
    q = query.strip()
    if not q or len(q) > 60:
        return None

    # Normal case: the whole query is an address or a CIDR block.
    result = _parse_token(q, require_prefix=False)
    if result:
        return result

    # Otherwise accept an address that is the first or the last word of a short
    # phrase ("subnet 10.0.0.0/24"), and only with an explicit prefix. That
    # keeps "1.2.3", "10:30" and random prose out of the results.
    words = q.split()
    if 1 < len(words) <= 4:
        for token in (words[0], words[-1]):
            result = _parse_token(token, require_prefix=True)
            if result:
                return result
    return None


def _parse_token(token: str, require_prefix: bool):
    """Parse one word such as '10.0.0.0/24', '::1' or '2001:db8::'."""
    addr_part, slash, prefix_part = token.partition("/")
    prefix = None
    if slash:
        if not prefix_part.isdigit() or len(prefix_part) > MAX_PREFIX_DIGITS:
            return None
        prefix = int(prefix_part)
    elif require_prefix:
        return None

    if not RE_V4.fullmatch(addr_part) and not RE_V6.fullmatch(addr_part):
        return None
    try:
        ip = ipaddress.ip_address(addr_part)
    except ValueError:
        return None
    try:
        return describe(ip, prefix, token)
    except (CalcError, ValueError):
        return None


# --------------------------------------------------------------------------
# Clipboard
# --------------------------------------------------------------------------

def wayland_env() -> dict:
    """Environment for wl-copy. D-Bus activation does not always pass
    WAYLAND_DISPLAY down, so fall back to the sockets in XDG_RUNTIME_DIR."""
    env = os.environ.copy()
    runtime = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    env.setdefault("XDG_RUNTIME_DIR", runtime)
    if not env.get("WAYLAND_DISPLAY"):
        try:
            sockets = sorted(
                name for name in os.listdir(runtime)
                if re.fullmatch(r"wayland-\d+", name)
            )
        except OSError:
            sockets = []
        if sockets:
            env["WAYLAND_DISPLAY"] = sockets[0]
            log(f"guessed WAYLAND_DISPLAY={sockets[0]}")
    return env


def copy_to_clipboard(text: str) -> bool:
    """Copy text to the Wayland clipboard (works without window focus)."""
    try:
        subprocess.run(
            ["wl-copy", "--"], input=text.encode("utf-8"), check=True,
            timeout=5, env=wayland_env(),
        )
        return True
    except Exception as exc:  # pragma: no cover - depends on the session
        log(f"clipboard copy failed: {exc}")
        return False


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

_loop = None
_idle_source = None


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] ipcalc-runner: {msg}", file=sys.stderr, flush=True)


def _arm_idle() -> None:
    """(Re)start the idle self-quit timer."""
    global _idle_source
    if _idle_source is not None:
        GLib.source_remove(_idle_source)
    _idle_source = GLib.timeout_add_seconds(IDLE_TIMEOUT_SEC, _on_idle)


def _on_idle() -> bool:
    log(f"idle for {IDLE_TIMEOUT_SEC}s, exiting")
    GLib.MainLoop.quit(_loop)
    return False


def _match_tuple(match_id: str, title: str, subtext: str, icon: str,
                 props: dict) -> tuple:
    # a{sv} needs every value boxed in a Variant.
    boxed = {k: get_variant(_guess_type(v), v) for k, v in props.items()}
    return (match_id, title, icon, TYPE_REMOTE_SOURCE, 1.0, boxed)


def _guess_type(value):
    if isinstance(value, bool):
        return "b"
    if isinstance(value, int):
        return "i"
    if isinstance(value, float):
        return "d"
    if isinstance(value, list):
        return "as"
    return "s"


QUICK_LABELS = {
    "net": "Network address",
    "netmask": "Netmask",
    "cidr": "Network in CIDR notation",
    "hosts": "Usable host range",
    "bcast": "Broadcast address",
    "last": "Last address in prefix",
}


def payload_for(match_id: str):
    """Text to copy for a match id: ipcalc:///<query>[#part].

    Recomputed on demand instead of cached, so Run also works when KRunner
    did not call Match first (restart, cached match from a previous session).
    """
    if not match_id.startswith("ipcalc:///"):
        return None
    rest = match_id[len("ipcalc:///"):]
    query, _, part = rest.partition("#")
    info = parse_query(query)
    if not info:
        return None
    if not part:
        return info["body"]
    return dict(info["quick"]).get(part)


def build_matches(query: str) -> list:
    info = parse_query(query)
    if not info:
        return []

    matches = []
    base = f"ipcalc:///{info['query']}"
    matches.append(
        _match_tuple(
            base,
            info["title"],
            info["subtext"],
            info["icon"],
            {"subtext": info["subtext"], "multiline": True, "category": "Subnet calculator"},
        )
    )

    # Compact one-value matches: Enter copies just that value.
    for key, value in info["quick"]:
        matches.append(
            _match_tuple(
                f"{base}#{key}",
                f"{QUICK_LABELS[key]}: {value}",
                "Press Enter to copy",
                "edit-copy",
                {"subtext": "Press Enter to copy", "category": "Subnet calculator"},
            )
        )
    return matches


def _plain(value):
    """GLib hands us plain Python values; unwrap anything still boxed."""
    if isinstance(value, GLib.Variant):
        return unwrap_variant(value)
    return value


def _reply(invocation, out_type, out_value):
    """Reply with a tuple variant, as GDBus requires for a method return."""
    if out_type is None:
        invocation.return_value(None)
    else:
        invocation.return_value(get_variant(f"({out_type})", [out_value]))


def handle_call(invocation, interface_name, method_name, parameters):
    _arm_idle()
    args = [_plain(p) for p in parameters]

    try:
        if method_name == "Match":
            out_type = "a(sssida{sv})"
            out_value = build_matches(args[0] if args else "")
        elif method_name == "Actions":
            out_type = "a(sss)"
            out_value = []
        elif method_name == "Run":
            match_id = args[0] if args else ""
            text = payload_for(match_id) or ""
            if text:
                copy_to_clipboard(text)
            else:
                log(f"no payload for {match_id!r}")
            out_type, out_value = None, None
        elif method_name == "Config":
            out_type = "a{sv}"
            out_value = {}
        elif method_name in ("Teardown", "SetActivationToken"):
            out_type, out_value = None, None
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", f"No such method {method_name}"
            )
            return
    except Exception as exc:  # never hang KRunner on a bug
        log(f"error in {method_name}: {exc!r}")
        if method_name == "Match":
            _reply(invocation, "a(sssida{sv})", [])
            return
        _reply(invocation, None, None)
        return

    _reply(invocation, out_type, out_value)


def name_already_owned(bus) -> bool:
    """True if another instance already answers on BUS_NAME.

    D-Bus activation can start a second copy while a stale one still holds the
    name (after an upgrade, or a manual start). Exit quietly instead of dying
    with a traceback, which is what a service file Exec line would show.

    Uses GetNameOwner, NOT StartServiceByName: the latter would activate us
    recursively and block here.
    """
    proxy = bus.get_proxy(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus"
    )
    try:
        proxy.GetNameOwner(BUS_NAME)
        return True
    except Exception:
        # NameHasNoOwner (or a bus error) -> nothing to yield to.
        return False


def main() -> int:
    global _loop

    if "--version" in sys.argv:
        print(f"ipcalc-runner {VERSION}")
        return 0

    bus = SessionMessageBus()
    try:
        connection = bus.connection
    except Exception as exc:  # pragma: no cover
        print(f"cannot reach the session bus: {exc}", file=sys.stderr)
        return 1

    if name_already_owned(bus):
        log(f"{BUS_NAME} is already owned by another instance, exiting")
        return 0

    GLibServer.register_object(connection, OBJECT_PATH, XML, handle_call)
    try:
        bus.register_service(BUS_NAME)
    except Exception as exc:
        log(f"could not claim {BUS_NAME}: {exc}")
        return 0

    _loop = GLib.MainLoop()
    _arm_idle()
    log(f"ready on {BUS_NAME} {OBJECT_PATH}")
    try:
        _loop.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
