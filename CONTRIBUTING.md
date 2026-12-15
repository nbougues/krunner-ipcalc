# Development

## How it works

Plasma 6 has no in-process Python runner API, so this is a
**D-Bus runner** — the supported way to ship a non-C++ KRunner plugin. KRunner
calls `org.kde.krunner1.Match` on the session bus; the process is started on
demand through D-Bus activation and exits after `IDLE_TIMEOUT_SEC` (5 min)
without a query.

`Match` returns `a(sssida{sv})`: `(id, title, icon, type, relevance, props)`
with `type` 100 (`RemoteSource`) and `props` keys `subtext`, `multiline`,
`category`. `Run(matchId, actionId)` copies the payload for that match id
(`ipcalc:///<query>[#part]`) to the clipboard.

Query parsing is deliberately strict: the whole query must be an address, or an
address must be the first or last word of a short phrase and carry an explicit
prefix. That is what keeps `1.2.3` and `10:30` from producing results.

## Repository layout

| File | Purpose |
|---|---|
| `ipcalc_runner.py` | the runner |
| `org.kde.ipcalc.desktop` | runner metadata (`X-KDE-ServiceTypes=Plasma/Runner`) |
| `org.kde.ipcalc.service` | user-level D-Bus activation file, `Exec=` rewritten by `install.sh` |
| `dist/org.kde.ipcalc.service` | system-wide activation file (`/usr/lib/krunner-ipcalc/`) |
| `dist/krunner-plugininstallerrc` | installer metadata used by `krunner-plugininstaller` |
| `dist/PKGBUILD` | Arch package |
| `ipcalc-runner.service` | optional systemd user unit to keep the runner resident |
| `test_ipcalc.py` | test suite |

`install.sh` installs unprivileged under `~/.local/share`; `make install`
installs system-wide:

| from | to |
|---|---|
| `ipcalc_runner.py` | `/usr/lib/krunner-ipcalc/ipcalc_runner.py` |
| `org.kde.ipcalc.desktop` | `/usr/share/krunner/dbusplugins/` |
| `dist/org.kde.ipcalc.service` | `/usr/share/dbus-1/services/` |

A Makefile rather than CMake: for one script and two data files,
`make install DESTDIR=…` gives packagers what they need. CMake with
`extra-cmake-modules` becomes worth it if the project grows.

## Make targets

```bash
make test           # run the test suite
make store-bundle   # build the archive for the store listing
make install        # system-wide install (honours DESTDIR, PREFIX)
make uninstall
make clean
```

## Tests

```bash
make test           # or: /usr/bin/python3 test_ipcalc.py
```

Covers subnet arithmetic (network, broadcast, wildcard, host range, usable
counts, `/0`, `/31`, `/32` edge cases), IPv6 forms, rejection of near-miss
input, and that every match serialises into a real `a(sssida{sv})` variant.

## Screenshots

Add a `screenshot.png` at the top of the README: press `Alt+Space`, type
`192.168.0.23/29`, then run `grim screenshot.png` in the project directory.

## Contributing

Open an issue first for anything non-trivial. Run `make test` before sending a
pull request, and add a case to `test_ipcalc.py` for anything you fix.
