#!/usr/bin/env bash
# Install the IP subnet calculator KRunner plugin for the current user.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="${IPCAL_BIN:-$SRC/ipcalc_runner.py}"

if [[ ! -x "$BIN" ]]; then
    echo "ERROR: $BIN is not executable. Run: chmod +x $BIN" >&2
    exit 1
fi

# The script must run under the interpreter that has dasbus + gi installed
# (the distro python3), not a venv without them.
INTERP="$(head -1 "$BIN" | sed -e 's|^#!||' -e 's|^/usr/bin/env ||')"
if ! "$INTERP" -c 'import dasbus, gi' 2>/dev/null; then
    echo "ERROR: $INTERP cannot import dasbus/gi." >&2
    echo "       sudo apt install python3-dasbus python3-gi" >&2
    echo "       or point the shebang of $BIN at a python that has them." >&2
    exit 1
fi
if ! command -v wl-copy >/dev/null 2>&1; then
    echo "WARNING: wl-copy not found; Enter will not copy to the clipboard."
    echo "         sudo apt install wl-clipboard"
fi

# Point the activation/unit files at the real script location.
sed "s|^ExecStart=.*|ExecStart=$BIN|" "$SRC/ipcalc-runner.service" \
    > "$SRC/.ipcalc-runner.service.built"
sed "s|^Exec=.*|Exec=$BIN|" "$SRC/org.kde.ipcalc.service" \
    > "$SRC/.org.kde.ipcalc.service.built"

# dbus-broker only watches the service directories that existed when it
# started. If this install creates ~/.local/share/dbus-1/services for the
# first time, activation cannot work until the bus restarts, so start the
# runner once by hand to register the name in the running session.
SVC_DIR="$HOME/.local/share/dbus-1/services"
mkdir -p "$SVC_DIR"
bus_needs_handstart=0
if [ -z "$(ls -A "$SVC_DIR" 2>/dev/null)" ]; then
    bus_needs_handstart=1
fi

install -Dm644 "$SRC/org.kde.ipcalc.desktop" \
    "$HOME/.local/share/krunner/dbusplugins/org.kde.ipcalc.desktop"
install -Dm644 "$SRC/.org.kde.ipcalc.service.built" \
    "$SVC_DIR/org.kde.ipcalc.service"
install -Dm644 "$SRC/.ipcalc-runner.service.built" \
    "$HOME/.config/systemd/user/ipcalc-runner.service"
rm -f "$SRC/.ipcalc-runner.service.built" "$SRC/.org.kde.ipcalc.service.built"
systemctl --user daemon-reload >/dev/null 2>&1 || true

# Restart krunner so it re-reads the runner list. Let systemd own the process
# (krunner --replace would leave it outside the session's service management).
if systemctl --user cat plasma-krunner.service >/dev/null 2>&1; then
    systemctl --user restart plasma-krunner.service || true
elif command -v kquitapp6 >/dev/null 2>&1; then
    kquitapp6 krunner >/dev/null 2>&1 || true
fi

if [ "$bus_needs_handstart" = 1 ]; then
    "$BIN" >/dev/null 2>&1 &
    disown 2>/dev/null || true
    echo "NOTE: $SVC_DIR was new; the session bus does not watch it yet."
    echo "      Started the runner once for this session. After a reboot (or a"
    echo "      logout/login) D-Bus activation will work on its own."
fi

echo "Installed:"
echo "  $HOME/.local/share/krunner/dbusplugins/org.kde.ipcalc.desktop"
echo "  $HOME/.local/share/dbus-1/services/org.kde.ipcalc.service"
echo "  $HOME/.config/systemd/user/ipcalc-runner.service  (optional, see README)"
echo
echo "Try it: Alt+Space, then type 192.168.0.23/29"
