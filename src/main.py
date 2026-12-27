#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""5Linux Zip for desktops with GTK 3, and a standard-library batch mode."""
import argparse
from pathlib import Path
import sys
import core


def main(argv=None):
    parser = argparse.ArgumentParser(description='5Linux Zip · Create and extract ZIPs in batches')
    parser.add_argument('paths', type=Path, nargs='*')
    parser.add_argument('--version', action='version', version=core.ZIP_VERSION)
    parser.add_argument('--lang', choices=core.LANGUAGES)
    parser.add_argument('--batch', action='store_true', help='Run without a window. Add --extract to unpack ZIPs')
    parser.add_argument('--extract', action='store_true', help='Extract each ZIP into a separate folder')
    parser.add_argument('--check', action='store_true', help='Check inputs without creating outputs')
    parser.add_argument('-o', '--output', type=Path)
    parser.add_argument('--exclude-sensitive', action='store_true', help='Omit all flagged files in batch packing')
    parser.add_argument('--fast', action='store_true', help='Store already compressed media as-is')
    parser.add_argument('--hidden', action='store_true', help='Include nested dotfiles')
    parser.add_argument('--no-windows-check', action='store_true', help='Disable Windows filename checks')
    protect = parser.add_mutually_exclusive_group()
    protect.add_argument('--encrypt', action='store_true', help='Protect one ZIP as a new .5lz copy')
    protect.add_argument('--decrypt', action='store_true', help='Restore one .5lz to a new ZIP')
    parser.add_argument('--expires-hours', type=int, help='First open within 1 to 168 hours from creation. Local clock only')
    args = parser.parse_intermixed_args(argv)
    core.choose_language('zip', args.lang)
    if args.expires_hours is not None and (not args.encrypt or not 1 <= args.expires_hours <= 168):
        parser.error('--expires-hours requires --encrypt and 1 to 168 hours')
    if args.encrypt or args.decrypt:
        if len(args.paths) != 1 or any((args.check,args.batch,args.extract,args.hidden,args.fast,
                                        args.no_windows_check,args.exclude_sensitive)):
            parser.error('Choose one input and no batch, packing or extraction flags')
        from protection import cli
        return cli(args)
    if args.exclude_sensitive and (not args.batch or args.extract or args.check):
        parser.error('--exclude-sensitive requires --batch packing')
    if args.extract and (args.fast or args.hidden or args.no_windows_check):
        parser.error('Packing options do not apply to extraction')
    extract = args.extract or (not args.batch and not args.check and bool(args.paths)
                               and all(f.suffix.lower()=='.zip' and f.is_file() for f in args.paths))
    folder = args.output or Path.home() / '5Linux' / 'Zip'
    opts = core.Settings(folder.absolute(), windows=not args.no_windows_check, hidden=args.hidden,
                         fast=args.fast, check_only=args.check, extract=extract, exclude_sensitive=args.exclude_sensitive)
    if args.batch or args.check:
        if not args.paths:
            parser.error('Specify at least one input')
        code = 0
        for src in args.paths:
            try:
                result = core.process('zip', src, opts)
                print(f'{result.path}\t{result.info}', flush=True)
            except Exception as exc:
                from keycheck import display
                print(f'{display(src.name)}\t{exc}', file=sys.stderr)
                code = 1
        return code
    try:
        from desktop import launch
    except (ImportError, ValueError) as exc:
        print(core.tr('缺少 GTK 3 组件，请安装 python3-gi 和 gir1.2-gtk-3.0。',
                      'Install python3-gi and gir1.2-gtk-3.0 to launch the desktop.'), exc, file=sys.stderr)
        return 2
    return launch(opts, args.paths, args.output is None)


if __name__ == '__main__':
    sys.exit(main())
