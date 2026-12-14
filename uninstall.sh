#!/usr/bin/env bash
# Remove the IP subnet calculator KRunner plugin (and its optional service).
set -euo pipefail

systemctl --user disable --now ipcalc-runner.service >/dev/null 2>&1 || true
rm -f "$HOME/.local/share/krunner/dbusplugins/org.kde.ipcalc.desktop" \
      "$HOME/.local/share/dbus-1/services/org.kde.ipcalc.service" \
      "$HOME/.config/systemd/user/ipcalc-runner.service"
systemctl --user daemon-reload >/dev/null 2>&1 || true

# Stop a running instance if D-Bus activation left one behind.
dbus-send --session --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus \
    org.freedesktop.DBus.ReleaseName string:org.kde.ipcalc >/dev/null 2>&1 || true

if command -v kquitapp6 >/dev/null 2>&1; then
    kquitapp6 krunner >/dev/null 2>&1 || true
    sleep 1
    krunner --replace >/dev/null 2>&1 &
    disown || true
fi
echo "Removed. Source kept in $(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
