PREFIX ?= /usr
PYTHON ?= /usr/bin/python3
DESTDIR ?=

.PHONY: install uninstall test store-bundle clean

STORE_DIR   = build/store/krunner-ipcalc-kde-store
STORE_FILES = krunner-plugininstallerrc org.kde.ipcalc.desktop \
              ipcalc_runner.py README.md LICENSE

# System-wide install (what a distro package does). The D-Bus service file
# lands in /usr/share/dbus-1/services/, a directory the bus already watches —
# unlike a fresh ~/.local/share/dbus-1/services/, which needs a bus restart.
install:
	install -Dm755 ipcalc_runner.py \
		$(DESTDIR)$(PREFIX)/lib/krunner-ipcalc/ipcalc_runner.py
	install -Dm644 org.kde.ipcalc.desktop \
		$(DESTDIR)$(PREFIX)/share/krunner/dbusplugins/org.kde.ipcalc.desktop
	install -Dm644 dist/org.kde.ipcalc.service \
		$(DESTDIR)$(PREFIX)/share/dbus-1/services/org.kde.ipcalc.service

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/lib/krunner-ipcalc/ipcalc_runner.py
	rm -f $(DESTDIR)$(PREFIX)/share/krunner/dbusplugins/org.kde.ipcalc.desktop
	rm -f $(DESTDIR)$(PREFIX)/share/dbus-1/services/org.kde.ipcalc.service

test:
	$(PYTHON) test_ipcalc.py

# Archive for store.kde.org (category "Krunner Plugins"), installed by
# krunner-plugininstaller without root.
#
# The archive must stay FLAT with krunner-plugininstallerrc at its top level,
# and the name must have no dot before the extension: KNewStuff names the
# unpack directory with QFileInfo::baseName(), so "krunner-ipcalc-kde-store"
# is what %{PROJECTDIR} resolves to.
store-bundle:
	rm -rf $(STORE_DIR)
	mkdir -p $(STORE_DIR)
	install -m755 ipcalc_runner.py $(STORE_DIR)/
	install -m644 dist/krunner-plugininstallerrc org.kde.ipcalc.desktop \
		README.md LICENSE $(STORE_DIR)/
	mkdir -p build/store
	tar -czf build/store/krunner-ipcalc-kde-store.tar.gz \
		-C $(STORE_DIR) $(STORE_FILES)
	@echo "upload build/store/krunner-ipcalc-kde-store.tar.gz to store.kde.org"

clean:
	rm -rf build __pycache__
