# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Only post messages from the worker. GUI state belongs to the main thread."""
from dataclasses import dataclass
from pathlib import Path
import os
from core import Stopped, process, tr


@dataclass
class Item:
    path: Path
    state: str = 'ready'
    note: str = ''
    result: object = None

    def reset(self):
        self.state, self.note, self.result = 'ready', '', None


def collect(paths, known=()):
    seen = set(known)
    selected = []
    for p in paths:
        path = Path(os.path.abspath(p))
        if path not in seen:
            selected.append(Item(path))
            seen.add(path)
    return selected


def children(path):
    folder = Path(path)
    if folder.is_symlink():
        raise ValueError(tr('请选择实际目录', 'Select a real folder.'))
    return sorted(p for p in folder.iterdir()
                  if not p.name.startswith('.') and not p.is_symlink() and p.is_dir())


def plan(items, checking):
    remaining = [item for item in items if item.state != 'ok']
    if remaining or checking:
        return remaining
    return list(items)


def run(items, opts, stop, post):
    for index, item in enumerate(items):
        if stop.is_set():
            break

        def progress(value, message):
            post(index, 'active', message, None, value)

        try:
            res = process('zip', item.path, opts, stop, progress)
            post(index, 'checked' if opts.check_only else 'ok', res.info,
                 None if opts.check_only else res.path, 100)
        except Stopped:
            post(index, 'cancel', tr('已取消', 'Cancelled'), None, 0)
            break
        except Exception as exc:
            post(index, 'problem' if opts.check_only else 'error', str(exc) or type(exc).__name__, None, 100)
    post(-1, 'finished', '', None, 0)


def zip_files(paths):
    """Select individual ZIPs and visible ZIPs directly inside selected folders."""
    archives = []
    for source in paths:
        path = Path(source)
        if path.is_symlink():
            continue
        if path.is_dir():
            archives.extend(sorted(p for p in path.iterdir() if not p.name.startswith('.')
                                   and p.suffix.lower() == '.zip' and not p.is_symlink() and p.is_file()))
        elif path.suffix.lower() == '.zip' and path.is_file():
            archives.append(path)
    return list(dict.fromkeys(archives))
