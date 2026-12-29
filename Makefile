# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
#
# Offline build and install rules for 5Linux Zip. Nothing is downloaded.
#   make                      generate the launcher in build/
#   make check                run the test suite (pytest if present, else unittest)
#   make install DESTDIR=... PREFIX=/usr
#   make uninstall DESTDIR=... PREFIX=/usr
#   make dist                 source tarball of the v$(VERSION) tag via git archive

NAME        = 5linux-zip
VERSION     = 0.7.2
PREFIX     ?= /usr
BINDIR     ?= $(PREFIX)/bin
DATADIR    ?= $(PREFIX)/share
PKGDATADIR ?= $(DATADIR)/$(NAME)
MANDIR     ?= $(DATADIR)/man
PYTHON     ?= /usr/bin/python3
INSTALL    ?= install
DESTDIR    ?=

APPID   = com._5linux.Zip
SOURCES = $(wildcard src/*.py) src/theme.css

.PHONY: all check install uninstall dist clean

all: build/$(NAME)

build/$(NAME): bin/$(NAME).in Makefile
	mkdir -p build
	sed -e 's|@PYTHON@|$(PYTHON)|g' -e 's|@PKGDATADIR@|$(PKGDATADIR)|g' $< > $@
	chmod 755 $@

check:
	@if $(PYTHON) -c 'import pytest' 2>/dev/null; then \
		$(PYTHON) -m pytest -q tests; \
	else \
		$(PYTHON) -m unittest discover -s tests -v; \
	fi

install: all
	$(INSTALL) -d $(DESTDIR)$(BINDIR) $(DESTDIR)$(PKGDATADIR) \
		$(DESTDIR)$(DATADIR)/applications \
		$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps \
		$(DESTDIR)$(DATADIR)/metainfo \
		$(DESTDIR)$(DATADIR)/mime/packages \
		$(DESTDIR)$(MANDIR)/man1
	$(INSTALL) -m 755 build/$(NAME) $(DESTDIR)$(BINDIR)/$(NAME)
	$(INSTALL) -m 644 $(SOURCES) icons/$(NAME).svg $(DESTDIR)$(PKGDATADIR)/
	$(INSTALL) -m 644 data/$(NAME).desktop $(DESTDIR)$(DATADIR)/applications/$(NAME).desktop
	$(INSTALL) -m 644 icons/$(NAME).svg $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(NAME).svg
	$(INSTALL) -m 644 data/$(APPID).metainfo.xml $(DESTDIR)$(DATADIR)/metainfo/$(APPID).metainfo.xml
	$(INSTALL) -m 644 data/mime/$(NAME).xml $(DESTDIR)$(DATADIR)/mime/packages/$(NAME).xml
	$(INSTALL) -m 644 man/$(NAME).1 $(DESTDIR)$(MANDIR)/man1/$(NAME).1

uninstall:
	rm -f $(DESTDIR)$(BINDIR)/$(NAME)
	rm -rf $(DESTDIR)$(PKGDATADIR)
	rm -f $(DESTDIR)$(DATADIR)/applications/$(NAME).desktop
	rm -f $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(NAME).svg
	rm -f $(DESTDIR)$(DATADIR)/metainfo/$(APPID).metainfo.xml
	rm -f $(DESTDIR)$(DATADIR)/mime/packages/$(NAME).xml
	rm -f $(DESTDIR)$(MANDIR)/man1/$(NAME).1

dist:
	git archive --format=tar.gz --prefix=$(NAME)-$(VERSION)/ \
		-o $(NAME)-$(VERSION).tar.gz v$(VERSION)
	sha256sum $(NAME)-$(VERSION).tar.gz > $(NAME)-$(VERSION).tar.gz.sha256

clean:
	rm -rf build .pytest_cache tests/__pycache__ src/__pycache__
	rm -f $(NAME)-*.tar.gz $(NAME)-*.tar.gz.sha256
