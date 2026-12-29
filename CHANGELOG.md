<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Hongfeng Kang -->
# Changelog

## 0.7.2 — 2026-12-29

- AppStream metadata: add screenshots (main window en/zh, queue,
  pre-pack credential check, help/about) and categories.
- README: link 5Linux Store and the install guides.
- No code or behaviour change; .5lz format unchanged.

## 0.7.1 — 2026-12-27

- Fix license labelling of `data/com._5linux.Zip.metainfo.xml`: its SPDX
  header now says CC0-1.0, matching `<metadata_license>`. The metadata file
  itself is CC0-1.0; the program and icon remain GPL-3.0-or-later.

## 0.7.0 — 2026-12-27

First upstream release as free software.

- License: GPL-3.0-or-later for the code and the icon (previously
  evaluation-only, no open-source license). Full license text in LICENSE and
  SPDX headers in every source file.
- Source repository reconstructed from the 0.6.0 release package.
- Fix: one version number. `core.VERSION` said 0.4.0 while the application
  reported 0.6.0.
- Remove a dead code path that imported a `video` module not shipped with
  5Linux Zip, and unused settings fields.
- Build: Makefile with `install`/`uninstall` honouring `DESTDIR` and
  `PREFIX`, `check`, and `dist`. The launcher is generated from
  `bin/5linux-zip.in`.
- Docs: README, this changelog, man page `5linux-zip(1)`, `.5lz` format
  description, contribution guide (DCO).
- Tests: offline test suite for packing, extraction, encryption round trip
  and credential checks.
- AppStream: project license GPL-3.0-or-later, release history.
- The `.5lz` format is unchanged; 0.6.0 and 0.7.0 open each other's files.

## 0.6.0 — 2026-12-27

Last release before open-sourcing (distributed as a binary .deb and a .pyz).

- Encrypt one ZIP to a `.5lz` copy and decrypt it back to a new ZIP.
- Optional first-open deadline (1 to 168 hours, or a 1-minute trial in the
  window), checked offline against the local clock.
- Batch packing and extraction, credential and Windows filename checks,
  English and Simplified Chinese interface (features carried from earlier
  versions; earlier changelogs are not available).
