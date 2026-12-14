# IP Subnet Calculator — KRunner plugin

Type an IPv4 or IPv6 address (with or without a prefix) into KRunner
(`Alt+Space`) and get the netmask, network, broadcast, host range and the
number of usable hosts. Enter copies the result to the clipboard.

```
192.168.0.23/29
├─ 192.168.0.16/29 — netmask 255.255.255.248      ⏎ copies the whole block
├─ Network address: 192.168.0.16                  ⏎ copies just that value
├─ Netmask: 255.255.255.248
├─ Network in CIDR notation: 192.168.0.16/29
├─ Usable host range: 192.168.0.17-192.168.0.22
└─ Broadcast address: 192.168.0.23
```

IPv6 works the same way (`2001:db8::1/64`), reporting the netmask, network,
first/last address and the address count. IPv6 has no broadcast and no
reserved host addresses, and the runner says so instead of inventing numbers.

## What it matches

| Input | Result |
|---|---|
| `192.168.0.23/29` | full subnet breakdown |
| `10.0.0.1` | treated as `/32` (single address) |
| `2001:db8::1/64`, `::1`, `::`, `::ffff:192.0.2.1` | IPv6 breakdown |
| `subnet 10.0.0.0/24` | first/last word of a short phrase is accepted |
| `1.2.3`, `256.1.1.1`, `10.0.0.1/33`, `10:30` | ignored (not an address) |

`/31` networks report 2 usable hosts (RFC 3074 point-to-point), `/32` reports
1, and IPv4 networks up to `/24` also show the `in-addr.arpa` reverse zone
(IPv6 up to `/64` shows the `ip6.arpa` zone).

## How it is built

Plasma 6 has no in-process Python runner API, so this is a **D-Bus runner**:
the official KDE way to ship a non-C++ KRunner plugin.

| File | Installed to |
|---|---|
| `ipcalc_runner.py` | runs from this directory (referenced by the files below) |
| `org.kde.ipcalc.desktop` | `~/.local/share/krunner/dbusplugins/` |
| `org.kde.ipcalc.service` | `~/.local/share/dbus-1/services/` (D-Bus activation) |
| `ipcalc-runner.service` | `~/.config/systemd/user/` (optional, see below) |

KRunner starts `ipcalc_runner.py` on demand via D-Bus activation and the
process quits itself after 5 minutes without a query, so it costs nothing
when idle.

## Requirements

`python3-dasbus`, `python3-gi` (GLib main loop), `wl-clipboard` (for the copy
action). The shebang is pinned to `/usr/bin/python3` because those modules are
installed for the distribution python, not for any venv.

## Install / remove

```bash
./install.sh        # installs + restarts krunner via systemd
./uninstall.sh
```

Then press `Alt+Space` and type `192.168.0.23/29`.

Verify it is registered:

```bash
krunner --list | grep -i subnet
gdbus call --session --dest org.kde.ipcalc --object-path /runner \
    --method org.kde.krunner1.Match "192.168.0.23/29"
```

## Distribution

Four routes, in the order most people will meet them.

### 1. Git + `install.sh`

The baseline; works everywhere and needs no review process.

```bash
git init && git add -A && git commit -m "Initial release"
git remote add origin git@github.com:<you>/krunner-ipcalc.git
git tag -a v1.0 -m "v1.0" && git push -u origin main --follow-tags
```

### 2. KDE Store (the "plugin store")

<https://store.kde.org/browse?cat=628> is the **Krunner Plugins** category, and
Plasma ships the client for it: `krunner.knsrc` plus `/usr/bin/krunner-plugininstaller`.
Users get it from **Discover → Add-on Downloads → KRunner Plugins**, or from
System Settings → Search → the "Get New Plugins" button.

Upload: log in at store.kde.org (Pling account) → *Publish* → category
**KRunner Plugins** → attach the archive, and put your git URL in the **Source**
field (not only in the homepage field — the store shows them in different places).

```bash
make store-bundle     # -> build/store/krunner-ipcalc-kde-store.tar.gz
```

The archive layout is not free-form — `krunner-plugininstaller` requires:

- a **flat** archive (no directory wrapper) with `krunner-plugininstallerrc` at
  the top level;
- a filename with **no dot before the extension**: KNewStuff names the unpack
  directory with `QFileInfo::baseName()`, so `krunner-ipcalc-kde-store.tar.gz`
  unpacks to `~/.local/share/krunner-sources/krunner-ipcalc-kde-store/`;
- `krunner-plugininstallerrc` with `MetaDataFile=<the .desktop>` and
  `Exec=%{PROJECTDIR}/ipcalc_runner.py`, which the installer writes into a D-Bus
  activation file. The unpacked directory is permanent, so that path is stable.

The installer opens a terminal so the user can review what runs — Plasma will
not execute an unreviewed install script silently.

### 3. Arch AUR

`dist/PKGBUILD` (`plasma6-runner-ipcalc`) builds from the GitHub tag and calls
`make install`. Publish with `makepkg --printsrcinfo > .SRCINFO` and push both
files to `aur@aur.archlinux.org:plasma6-runner-ipcalc.git`.

### 4. Debian / Ubuntu

Not packaged here. A `.deb` would need `dh_install` rules for the same three
paths as `make install`, plus `python3-dasbus`, `python3-gir1.2-glib-2.0` (via
`python3-gi`) and `wl-clipboard` as dependencies. Most KRunner plugins skip this
and just point at the store entry.

## Packaging layout

`make install` (system-wide, what a package manager does):

| from | to |
|---|---|
| `ipcalc_runner.py` | `/usr/lib/krunner-ipcalc/ipcalc_runner.py` |
| `org.kde.ipcalc.desktop` | `/usr/share/krunner/dbusplugins/` |
| `dist/org.kde.ipcalc.service` | `/usr/share/dbus-1/services/` |

```bash
make test           # 31 arithmetic + parsing checks
make store-bundle
make DESTDIR=$PWD/destdir install
```

`install.sh` is the *unprivileged* alternative: same files under
`~/.local/share`, with the `Exec=` path rewritten to wherever the clone lives.

**Why a Makefile and not CMake:** CMake + `extra-cmake-modules` is the KDE
convention and worth it for compiled runners, but for one Python script and two
data files `make install DESTDIR=...` gives distro packagers everything they
need. Swap it for `KDEInstallDirs` later if the project grows.

**A packaging gotcha worth knowing:** dbus-broker only watches the service
directories that existed when it started. A package installing into
`/usr/share/dbus-1/services/` is fine (already watched); a first-ever user-level
install that *creates* `~/.local/share/dbus-1/services/` is not — activation
silently cannot work until the bus restarts. `install.sh` detects that and starts
the runner once for the current session.

## Optional: keep it warm

D-Bus activation costs a few hundred ms on the first query after an idle
period. If you would rather it always run:

```bash
systemctl --user enable --now ipcalc-runner.service
```

Note the process still self-quits after 5 idle minutes; systemd restarts it
after 3 s. To make it truly resident, raise `IDLE_TIMEOUT_SEC` in
`ipcalc_runner.py`.

## Tests

```bash
/usr/bin/python3 test_ipcalc.py
```

31 checks: known-good subnet arithmetic (network, broadcast, wildcard, host
range, usable counts, `/31` and `/0` edge cases), IPv6 forms, and rejection
of near-miss input. Each match is also asserted to serialise into a real
`a(sssida{sv})` D-Bus variant.

## Gotchas found while building this

- `X-KDE-ServiceTypes` must be `Plasma/Runner` (not `KRunner/Runner`) or
  KRunner silently never loads the plugin.
- A D-Bus method reply must be a **tuple** variant: build
  `get_variant("(a(sssida{sv})", [matches])`, and box each `a{sv}` value in a
  Variant. Getting either wrong makes the call hang until timeout instead of
  returning an error.
- `dasbus` hands method parameters to the callback already unwrapped — calling
  `unwrap_variant()` on them raises.
- D-Bus activation does not always pass `WAYLAND_DISPLAY`, so `wl-copy` needs
  the display guessed from `XDG_RUNTIME_DIR`.
- Restart krunner with `systemctl --user restart plasma-krunner.service`;
  `krunner --replace` leaves the process outside session management.
