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
| `dist/krunner-plugininstallerrc` | KDE Store installer metadata |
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
make store-bundle   # build the KDE Store archive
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

## Publishing

### GitHub

```bash
git commit -am "…" && git push
git tag -a v1.1 -m "v1.1" && git push origin v1.1
gh release create v1.1 build/store/krunner-ipcalc-kde-store.tar.gz --title v1.1 --notes "…"
```

### KDE Store

Category [KRunner Plugins](https://store.kde.org/browse?cat=628) → subcategory
**System Runners**. Sign in at store.kde.org with a Pling account, *Publish*,
attach the archive from `make store-bundle`, and put the git URL in the
**Source** field.

The archive layout is fixed by `krunner-plugininstaller`:

- flat archive (no directory wrapper) with `krunner-plugininstallerrc` at the
  top level;
- filename with no dot before the extension — KNewStuff names the unpack
  directory with `QFileInfo::baseName()`, so
  `krunner-ipcalc-kde-store.tar.gz` unpacks to
  `~/.local/share/krunner-sources/krunner-ipcalc-kde-store/`;
- `krunner-plugininstallerrc` holds `MetaDataFile=<the .desktop>` and
  `Exec=%{PROJECTDIR}/ipcalc_runner.py`, which the installer writes into a
  D-Bus activation file. The unpacked directory is permanent, so that path is
  stable.

The installer opens a terminal so the user reviews what runs.

### AUR

`dist/PKGBUILD` builds from the GitHub tag and calls `make install`:

```bash
git clone ssh://aur@aur.archlinux.org/plasma6-runner-ipcalc.git && cd $_
cp /path/to/repo/dist/PKGBUILD .
makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD .SRCINFO && git commit -m "…" && git push
```

## Implementation notes

Things about this API that are not obvious and cost real debugging time:

- `X-KDE-ServiceTypes` must be `Plasma/Runner`, not `KRunner/Runner`, or KRunner
  never loads the plugin. `krunner --list` confirms what is registered.
- A GDBus method reply must be a **tuple** variant:
  `invocation.return_value(get_variant("(a(sssida{sv}))", [matches]))`, and
  every `a{sv}` value must itself be boxed in a Variant. Getting either wrong
  hangs the caller until timeout instead of returning an error.
  `dasbus`'s `GLibServer.set_call_reply` does not wrap non-single types.
- `dasbus` hands callback parameters already unwrapped; calling
  `unwrap_variant()` on them raises.
- D-Bus activation does not always pass `WAYLAND_DISPLAY`, so the copy action
  guesses it from `XDG_RUNTIME_DIR`.
- dbus-broker only watches the service directories that existed when it started.
  `/usr/share/dbus-1/services/` is always watched; a `~/.local/share/dbus-1/services/`
  created by a first install is not, until the bus restarts. `install.sh`
  detects that and starts the runner once for the current session.
- A second instance must exit quietly rather than crash: a stale instance can
  still hold the bus name after an upgrade. The runner checks `GetNameOwner`
  first — not `StartServiceByName`, which would activate it recursively.
- Restart KRunner with `systemctl --user restart plasma-krunner.service`.
  `krunner --replace` leaves the process outside session management.

## Screenshots

Add a `screenshot.png` at the top of the README: press `Alt+Space`, type
`192.168.0.23/29`, then run `grim screenshot.png` in the project directory.

## Releasing a new version

1. Bump `VERSION` in `ipcalc_runner.py` and `X-KDE-PluginInfo-Version` in
   `org.kde.ipcalc.desktop`.
2. `make test && make store-bundle`.
3. Tag, push, and attach the archive to the GitHub release.
4. Upload the same archive to the KDE Store entry and bump its version.
