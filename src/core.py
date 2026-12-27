# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Local tasks shared by the two launchers. No GUI dependency."""
import errno
import os
from pathlib import Path
from dataclasses import dataclass
from threading import Event

VERSION = '0.4.0'
ZIP_VERSION = '0.6.0'
MOVIES = ('.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi')
CHUNK = 1024 * 1024
ZH = False
LANGUAGE = 'auto'
LANGUAGES = ('auto', 'en', 'zh')


def language_file(kind):
    root = os.environ.get('XDG_CONFIG_HOME')
    base = Path(root) if root and Path(root).is_absolute() else Path.home()/'.config'
    return base/'5Linux'/(kind+'-language')


def choose_language(kind, override=None, *, save=False):
    """Explicit launch option > app preference > desktop. English is the fallback."""
    global LANGUAGE, ZH
    location = language_file(kind)
    if override is None:
        try:
            override = location.read_text('ascii').strip()
        except (OSError, ValueError):
            override = 'auto'
    choice = override if override in LANGUAGES else 'auto'
    if save:
        import tempfile
        location.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=location.parent,
                                         delete=False) as f:
            f.write(choice)
        try:
            os.replace(f.name, location)
        finally:
            Path(f.name).unlink(missing_ok=True)
    LANGUAGE = choice
    if choice == 'auto':
        loc = (os.getenv('LC_ALL') or os.getenv('LANGUAGE') or os.getenv('LC_MESSAGES')
               or os.getenv('LANG') or 'en').split(':')[0].lower()
        choice = loc.split('.')[0].split('_')[0].split('-')[0]
    ZH = choice == 'zh'
    return 'zh' if ZH else 'en'


def language_names():
    return (tr('跟随系统', 'System'), 'English', '简体中文')


def tr(cn, en):
    return cn if ZH else en


def size(n):
    if n < 1000:
        return f'{n} B'
    if n < 1_000_000:
        return f'{n / 1000:.1f} KB'
    if n < 1_000_000_000:
        return f'{n / 1_000_000:.2f} MB'
    return f'{n / 1_000_000_000:.2f} GB'


class Problem(Exception):
    """An actionable problem with one item."""


class Stopped(Exception):
    pass


@dataclass
class Settings:
    out: Path
    mb: int = 25
    windows: bool = True
    hidden: bool = False
    skip_small: bool = True
    check_only: bool = False
    fast: bool = False
    screen: bool = False
    extract: bool = False
    exclude_sensitive: bool = False
    review: object = None


@dataclass
class Result:
    path: Path
    info: str
    skipped: bool = False


def check(cancel):
    if cancel.is_set():
        raise Stopped()


def publish(tmp, folder, stem, suffix, cancel):
    """Publish a verified file without replacing a previous result."""
    # Leave space for a suffix and a collision number, also on byte-limited filesystems.
    while len(os.fsencode(stem)) > 230:
        stem = stem[:-1]
    for n in range(1, 10001):
        check(cancel)
        dest = folder / (stem + (f' ({n})' if n > 1 else '') + suffix)
        try:
            os.link(tmp, dest)
            return dest
        except FileExistsError:
            continue
        except OSError as exc:
            if exc.errno not in (errno.ENOTSUP, errno.EPERM, errno.ENOSYS, errno.EXDEV,
                                 errno.EOPNOTSUPP, errno.EINVAL):
                raise
        # FAT and some shared drives do not support hard links.
        try:
            stream = os.fdopen(os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb')
        except FileExistsError:
            continue
        try:
            with stream, tmp.open('rb') as reader:
                while data := reader.read(CHUNK):
                    check(cancel)
                    stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            return dest
        except BaseException:
            dest.unlink(missing_ok=True)
            raise
    raise Problem(tr('同名文件过多，请更换目录', 'Too many name collisions. Change the output folder.'))


def same_file(a, b):
    return (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) == (
        b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns)


def process(kind, src, opts, cancel=None, progress=None):
    cancel = cancel or Event()
    check(cancel)
    src = Path(os.path.abspath(src))
    if src.is_symlink() or not src.name:
        raise Problem(tr('请选择实际文件或文件夹，跳过链接和根目录', 'Choose a real file or folder, not a link or filesystem root.'))
    if not src.exists():
        raise Problem(tr('找不到原文件', 'Source not found.'))
    if kind == 'zip' and src.is_dir() and opts.out.resolve().is_relative_to(src.resolve()):
        raise Problem(tr('保存位置不能在所选文件夹内', 'Choose an output folder outside the input folder.'))
    if opts.check_only:
        parent = opts.out
        while not parent.exists() and parent.parent != parent and not parent.is_symlink():
            parent = parent.parent
        if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
            raise Problem(tr('请更换可写的保存目录', 'Choose a writable output folder.'))
    else:
        opts.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if kind not in ('zip', 'video'):
        raise ValueError(kind)
    previous = None

    def report(n, msg):
        nonlocal previous
        if progress and previous != (n, msg):
            previous = n, msg
            progress(n, msg)

    if kind == 'zip':
        if opts.extract:
            from unpack import extract
            return extract(src, opts, cancel, report)
        from pack import archive
        return archive(src, opts, cancel, report)
    from video import video_file
    return video_file(src, opts, cancel, report)
