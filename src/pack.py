# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Separate, verified ZIP archives. No media dependencies."""
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata
import zipfile
from core import CHUNK, Problem, Result, check, publish, same_file, size, tr

# Speed is opt-in. Extensions are a heuristic, not a guarantee of compression.
PRECOMPRESSED = frozenset((
    '.jpg', '.jpeg', '.png', '.webp', '.heic', '.avif', '.gif',
    '.mp4', '.mov', '.m4v', '.mkv', '.webm', '.mp3', '.m4a', '.opus', '.flac',
    '.zip', '.rar', '.7z', '.gz', '.bz2', '.xz', '.zst', '.deb', '.apk',
    '.docx', '.pptx', '.xlsx', '.odt', '.odp', '.ods',
))

_WIN_DEVICE = re.compile(r'^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])$', re.I)


def portable_name(name):
    return not (name.endswith((' ', '.')) or
                any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name) or
                _WIN_DEVICE.fullmatch(name.partition('.')[0].rstrip(' ')))


def snapshot(root, opts, cancel):
    items, names, hidden = [], {}, 0

    issues = []
    protected = 0
    from keycheck import name_risk

    def warn(message):
        if not opts.check_only:
            raise Problem(message)
        issues.append(message)
        if len(issues) >= 12:
            raise Problem('\n'.join(issues + [tr('仅显示前 12 个问题', 'Showing the first 12 issues.')]))

    def visit(path):
        nonlocal hidden, protected
        check(cancel)
        info = path.lstat()
        rel = path.relative_to(root.parent).as_posix()
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            warn(tr('请先移走链接或特殊文件', 'Move this link or special file first') + f' · {rel}')
            return
        if opts.check_only and not os.access(path, os.R_OK | (os.X_OK if stat.S_ISDIR(info.st_mode) else 0)):
            warn(tr('无法读取', 'Cannot read') + f' · {rel}')
            return
        if '\\' in path.name:
            warn(tr('文件名中有反斜线，请重命名', 'Rename this item containing a backslash') + f' · {rel}')
        if opts.windows:
            if not portable_name(path.name):
                warn(tr('Windows 文件名冲突，请重命名', 'Rename this Windows-incompatible item') + f' · {rel}')
            key = unicodedata.normalize('NFC', rel).casefold()
            if key in names:
                warn(tr('Windows 可能将以下名称视为同名', 'Possible Windows name collision')
                              + f' · {names[key]} / {rel}')
            names[key] = rel
        items.append((path, rel, info))
        if stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir(), key=lambda p: p.name):
                if not opts.hidden and child.name.startswith('.'):
                    hidden += 1
                    if name_risk(child) or child.name in ('.ssh','.aws','.gnupg','.kube'):
                        protected += 1
                    continue
                visit(child)

    visit(root)
    if issues:
        raise Problem('\n'.join(issues))
    return items, hidden, protected


def archive(root, opts, cancel, progress):
    progress(1, tr('检查文件', 'Checking files'))
    items, hidden, protected = snapshot(root, opts, cancel)
    from keycheck import review
    items, notes = review(items, opts, cancel, progress)
    if protected:
        notes.insert(0,tr(f'已跳过 {protected} 个疑似敏感隐藏项',f'Skipped {protected} potentially sensitive hidden item(s)'))
    files = [s for _, _, s in items if stat.S_ISREG(s.st_mode)]
    original = sum(s.st_size for s in files)
    total = max(1, original)
    if opts.check_only:
        check(cancel)
        detail = tr(f'{len(files)} 个文件', f'{len(files)} files') + ' · ' + size(original)
        if opts.fast:
            count = sum(stat.S_ISREG(info.st_mode) and p.suffix.lower() in PRECOMPRESSED
                        for p, _, info in items)
            if count:
                detail += tr(f' · {count} 个直接存储', f' · {count} stored as-is')
        if hidden:
            detail += tr(f' · 跳过 {hidden} 个隐藏项', f' · {hidden} hidden items skipped')
        return Result(root, ' · '.join([detail]+notes))
    with tempfile.TemporaryDirectory(prefix='.5linux-', dir=opts.out) as work:
        tmp = Path(work) / 'job.zip'
        done = 0
        with zipfile.ZipFile(tmp, 'x', compression=zipfile.ZIP_DEFLATED,
                             allowZip64=True, strict_timestamps=False) as z:
            for path, rel, before in items:
                check(cancel)
                if not same_file(before, path.lstat()):
                    raise Problem(tr('文件已变动，请重试', 'Source changed. Try again.') + f' · {rel}')
                if stat.S_ISDIR(before.st_mode):
                    z.write(path, rel + '/')
                    continue
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'rb') as reader:
                    if not same_file(before, os.fstat(fd)):
                        raise Problem(tr('文件已变动', 'Source changed') + f' · {rel}')
                    info = zipfile.ZipInfo.from_file(path, rel, strict_timestamps=False)
                    store = opts.fast and path.suffix.lower() in PRECOMPRESSED
                    info.compress_type = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED
                    with z.open(info, 'w', force_zip64=before.st_size >= 2_000_000_000) as writer:
                        while chunk := reader.read(CHUNK):
                            check(cancel)
                            writer.write(chunk)
                            done += len(chunk)
                            progress(20 + min(57, int(done * 57 / total)), tr('压缩中', 'Compressing'))
                    if not same_file(before, os.fstat(fd)):
                        raise Problem(tr('压缩时文件发生变化', 'File changed during compression') + f' · {rel}')
        # Reading to EOF verifies the CRC, and permits cancellation during verification.
        count = 0
        progress(78, tr('校验 ZIP', 'Verifying ZIP'))
        with zipfile.ZipFile(tmp) as z:
            for entry in z.infolist():
                check(cancel)
                with z.open(entry) as r:
                    while chunk := r.read(CHUNK):
                        check(cancel)
                        count += len(chunk)
                        progress(78 + int(20 * count / total), tr('校验 ZIP', 'Verifying ZIP'))
        for path, rel, info in items:
            check(cancel)
            if not same_file(info, path.lstat()):
                raise Problem(tr('打包期间目录或文件变动，请重试', 'Source changed. Try again.') + f' · {rel}')
        dest = publish(tmp, opts.out, root.name, '.zip', cancel)
        detail = tr(f'{len(files)} 个文件', f'{len(files)} files') + ' · ' + size(original) + ' → ' + size(dest.stat().st_size)
        if hidden:
            detail += tr(f' · 跳过 {hidden} 个隐藏项', f' · {hidden} hidden items skipped')
        return Result(dest, ' · '.join([detail]+notes))
