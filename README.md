<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Copyright (C) 2026 Hongfeng Kang -->
# 5Linux Zip

Create and extract ZIP files in batches, offline.

5Linux Zip makes one ZIP per selected folder or file, or extracts each ZIP
into its own new folder. Before packing it checks the selected files locally
for common private keys and plain-text credentials and for Windows filename
problems, and it reads every new archive back to verify it. It can protect a
ZIP as an encrypted `.5lz` copy with a passphrase, optionally with an offline
first-open deadline. Interface languages: English and Simplified Chinese.

5Linux Zip makes no network connections. Files stay on your computer.

批量压缩和解压 ZIP，完全离线。每个文件夹单独生成 ZIP，或把每个 ZIP 解压到独立
的新文件夹；打包前在本机检查常见私钥、明文凭据和 Windows 文件名冲突，完成后读回
校验；可把 ZIP 加密为 `.5lz` 副本，并可设置离线的首次打开期限。界面支持英文和
简体中文。

## Features

- Pack: one ZIP per input, originals kept, existing results never replaced
  (a number is appended instead), Deflate by default, `--fast` stores common
  media and archives as-is, nested hidden files skipped unless `--hidden`.
- Checks before packing: Windows-incompatible names and case/Unicode
  collisions, links and special files, likely private keys, sensitive
  configuration files and credentials in plain text (see Limitations).
- Extract: each ZIP to a new folder; Store and Deflate entries only; refuses
  unsafe paths, links, special files, traditional password ZIPs and split
  archives; limits of 50,000 entries and 16 GiB per archive.
- Protect: encrypt one ZIP (up to 64 MiB) to `.5lz` with a 12 to 256
  character passphrase, and decrypt it back to a new ZIP. Format:
  [docs/5lz-format.md](docs/5lz-format.md).

## Requirements

- Python 3.10 or newer (standard library only for batch packing/extracting)
- Desktop window: PyGObject and GTK 3 (Debian: `python3-gi`,
  `gir1.2-gtk-3.0`, `librsvg2-common`)
- Encrypt/decrypt: `python3-cryptography`
- Tests: `python3-pytest` (optional; the suite also runs with `unittest`)

## Install from source

    make
    make check
    sudo make install            # PREFIX=/usr by default
    # or, for packaging:
    make install DESTDIR=/tmp/stage PREFIX=/usr

Installed files (with `PREFIX=/usr`):

    /usr/bin/5linux-zip
    /usr/share/5linux-zip/                      Python modules, theme.css, icon
    /usr/share/applications/5linux-zip.desktop
    /usr/share/icons/hicolor/scalable/apps/5linux-zip.svg
    /usr/share/metainfo/com._5linux.Zip.metainfo.xml
    /usr/share/mime/packages/5linux-zip.xml
    /usr/share/man/man1/5linux-zip.1

The build downloads nothing and needs no root except to write into system
directories. Without installing, run `python3 src/main.py`.

## Usage

    5linux-zip                               open the window
    5linux-zip --batch DIR1 DIR2 -o OUT      one ZIP per folder
    5linux-zip --check DIR                   preflight only, writes nothing
    5linux-zip --batch --extract A.zip B.zip -o OUT
    5linux-zip --encrypt doc.zip -o OUT [--expires-hours 24]
    5linux-zip --decrypt doc.5lz -o OUT

The default output folder is `~/5Linux/Zip`. See `man 5linux-zip`.

## Limitations

- The credential checks are heuristics. They can miss secrets and can flag
  harmless files. Images (no OCR) and nested archives are not inspected.
- The first-open deadline of `.5lz` copies is checked against the local
  clock only. Changing the system clock or using a modified client bypasses
  it. It is not a recall or DRM system.
- There is no passphrase recovery.

## Configuration and state

- Language preference: `$XDG_CONFIG_HOME/5Linux/zip-language`
  (default `~/.config/5Linux/zip-language`)
- First-open unlock records: `$XDG_STATE_HOME/5Linux/zip/opened/`
  (default `~/.local/state/5Linux/zip/opened/`)

## License

Copyright (C) 2026 Hongfeng Kang

5Linux Zip, including its icon, is free software: you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation, either version 3 of the License,
or (at your option) any later version. See [LICENSE](LICENSE).

This program is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
FOR A PARTICULAR PURPOSE.

Linux is a registered trademark of Linus Torvalds in the U.S. and other
countries. 5Linux is an independent project.

## Contact

Homepage: https://www.5linux.com/zip/ · admin@5linux.com ·
Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)

## More from 5Linux

- [5Linux Store](https://www.5linux.com/store/) — Ubuntu/Debian desktop software store with install checks
- [Install guides](https://www.5linux.com/apps/firefox/) — how to install popular apps on Ubuntu, Debian, Deepin, UOS and Kylin, with trust levels marked
