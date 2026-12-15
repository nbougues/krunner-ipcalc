# krunner-ipcalc

A [KRunner](https://docs.kde.org/stable5/en/plasma-desktop/plasma-desktop/krunner.html)
plugin for KDE Plasma 6 that calculates IP subnets. Type an IPv4 or IPv6
address into the search box (`Alt+Space`) and read off the netmask, network,
broadcast, host range and number of usable hosts. Press Enter to copy.

```
192.168.0.23/29

Address    192.168.0.23
Netmask    255.255.255.248  (/29)
Wildcard   0.0.0.7
Network    192.168.0.16
Broadcast  192.168.0.23
Hosts      192.168.0.17 - 192.168.0.22
Usable     6   usable hosts (network and broadcast excluded)
Total      8 addresses
```

Alongside the full breakdown you get one-line results — *Network address*,
*Netmask*, *Host range*, *Broadcast* — so Enter can copy just the value you
want instead of the whole block.

IPv6 is supported the same way: `2001:db8::1/64` reports the netmask, network,
first and last address and the address count. IPv6 has no broadcast and no
reserved host addresses, so the runner says that instead of inventing numbers.

## Install

### Requirements

- KDE Plasma 6
- Python 3 with `dasbus` and PyGObject (`gi`)
- `wl-clipboard` (used for the copy action on Wayland)

Debian / Ubuntu:

```bash
sudo apt install python3-dasbus python3-gi wl-clipboard
```

Fedora:

```bash
sudo dnf install python3-dasbus python3-gobject wl-clipboard
```

Arch:

```bash
sudo pacman -S python-dasbus python-gobject wl-clipboard
```

### From the KDE Store

Look for **IP Subnet Calculator** under **System Runners** in
Discover → *Add-on Downloads* → *KRunner Plugins*, or the *Get New Plugins*
button in System Settings → Search.

### From source

```bash
git clone https://github.com/nbougues/krunner-ipcalc
cd krunner-ipcalc
./install.sh
```

`install.sh` installs into your user directory (`~/.local/share`), needs no
root, and restarts KRunner for you.

### System-wide (package managers)

```bash
make install                        # or: make DESTDIR=$pkgdir install
```

## Use

Press `Alt+Space` and type any of:

| Type | What happens |
|---|---|
| `192.168.0.23/29` | full subnet breakdown |
| `10.0.0.1` | treated as `/32`, a single address |
| `2001:db8::1/64`, `::1`, `::` | IPv6 breakdown |
| `subnet 10.0.0.0/24` | an address as the first or last word also works |

Input that is not a valid address — `1.2.3`, `256.1.1.1`, `10.0.0.1/33`,
`10:30` — is ignored, so the plugin stays out of the way.

`/31` networks report 2 usable hosts (RFC 3074 point-to-point) and `/32`
reports 1. IPv4 networks up to `/24` also show the `in-addr.arpa` reverse
zone; IPv6 up to `/64` shows the `ip6.arpa` zone.

## Uninstall

```bash
./uninstall.sh
```

## Troubleshooting

**Nothing appears when I type an address.** Restart KRunner:

```bash
systemctl --user restart plasma-krunner.service
```

Then confirm the plugin is loaded:

```bash
krunner --list | grep -i subnet
```

**Enter does not copy anything.** Install `wl-clipboard` (see Requirements) and
restart KRunner.

**The first result after a long pause is slow.** The runner starts on demand
and exits after five minutes without a query, so it is not using resources
while you are not searching. To keep it running all the time instead:

```bash
systemctl --user enable --now ipcalc-runner.service
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for how it works, how to package it, and
how to run the tests.

## License

MIT — see [LICENSE](LICENSE).

