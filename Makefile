# Install fonts-helper for the current user, with no root required.
#
#   make install     -> ~/.local  (adds a launcher entry and icon)
#   make uninstall
#   make test
#
# For a pacman-managed system install use packaging/PKGBUILD instead.

PREFIX ?= $(HOME)/.local
BINDIR  = $(PREFIX)/bin
LIBDIR  = $(PREFIX)/share/fonts-helper
APPDIR  = $(PREFIX)/share/applications
ICONDIR = $(PREFIX)/share/icons/hicolor/scalable/apps
APPID   = io.github.fonts_helper.FontsHelper
PYTHON ?= python3

.PHONY: all install uninstall test lint run check-deps

all:
	@echo "targets: install, uninstall, test, run"

check-deps:
	@$(PYTHON) -c "import PyQt6.QtWidgets" 2>/dev/null || \
		{ echo "ERROR: PyQt6 is missing. Install it with: sudo pacman -S python-pyqt6"; exit 1; }
	@$(PYTHON) -c "import fontTools" 2>/dev/null || \
		{ echo "ERROR: fontTools is missing. Install it with: sudo pacman -S python-fonttools"; exit 1; }
	@command -v fc-list >/dev/null || \
		{ echo "ERROR: fontconfig (fc-list) is missing."; exit 1; }
	@echo "All dependencies present."

install: check-deps
	install -d $(DESTDIR)$(LIBDIR) $(DESTDIR)$(BINDIR) $(DESTDIR)$(APPDIR) $(DESTDIR)$(ICONDIR)
	cp -r src/fonts_helper $(DESTDIR)$(LIBDIR)/
	# Launcher: run the package from its install prefix with the system Python.
	printf '#!/bin/sh\nexec %s -m fonts_helper "$$@"\n' "$(PYTHON)" > $(DESTDIR)$(BINDIR)/fonts-helper
	sed -i '2i PYTHONPATH="$(LIBDIR)$${PYTHONPATH:+:$$PYTHONPATH}"; export PYTHONPATH' \
		$(DESTDIR)$(BINDIR)/fonts-helper
	chmod 755 $(DESTDIR)$(BINDIR)/fonts-helper
	# Use an absolute Exec path: a GUI session's PATH often lacks ~/.local/bin,
	# which would silently launch an older system-wide copy instead.
	sed 's|^Exec=fonts-helper$$|Exec=$(BINDIR)/fonts-helper|' \
		packaging/$(APPID).desktop > $(DESTDIR)$(APPDIR)/$(APPID).desktop
	chmod 644 $(DESTDIR)$(APPDIR)/$(APPID).desktop
	install -m644 packaging/$(APPID).svg $(DESTDIR)$(ICONDIR)/$(APPID).svg
	-update-desktop-database $(DESTDIR)$(APPDIR) 2>/dev/null
	-gtk-update-icon-cache -f -t $(DESTDIR)$(PREFIX)/share/icons/hicolor 2>/dev/null
	@echo
	@echo "Installed. Launch it from your application menu, or run: fonts-helper"
	@case ":$$PATH:" in *":$(BINDIR):"*) ;; \
		*) echo "NOTE: $(BINDIR) is not on your PATH.";; esac

uninstall:
	rm -rf $(DESTDIR)$(LIBDIR)
	rm -f $(DESTDIR)$(BINDIR)/fonts-helper
	rm -f $(DESTDIR)$(APPDIR)/$(APPID).desktop
	rm -f $(DESTDIR)$(ICONDIR)/$(APPID).svg
	-update-desktop-database $(DESTDIR)$(APPDIR) 2>/dev/null
	@echo "Uninstalled. Cached index remains in ~/.cache/fonts-helper (delete if unwanted)."

test:
	uv run pytest tests/ -q

run:
	uv run fonts-helper
