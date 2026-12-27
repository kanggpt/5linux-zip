# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Validate, stream to a private directory, then publish without a replacement."""
from pathlib import Path
import ctypes
import errno
import os
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
import unicodedata
from core import Problem, Result, CHUNK, check, same_file, size, tr

MAX_ENTRIES = 50000
MAX_SIZE = 16 * 1024**3
MAX_INDEX = 32 * 1024**2
RESERVE = 64 * 1024**2


def fail_limit():
    raise Problem(tr('超过内测版限制（5 万项、16 GiB 或目录过深）。',
                     'Preview limit exceeded (50,000 entries, 16 GiB or too many levels).'))


def guard_index(reader):
    # Bound the central directory before ZipFile creates Python objects for it.
    # These helpers are present in CPython 3.10–3.13.
    end = zipfile._EndRecData(reader)
    if end is None:
        raise zipfile.BadZipFile()
    if end[zipfile._ECD_DISK_NUMBER] or end[zipfile._ECD_DISK_START]:
        raise Problem(tr('暂不支持分卷 ZIP。', 'Split ZIP files are not supported.'))
    length = end[zipfile._ECD_SIZE]
    if end[zipfile._ECD_ENTRIES_TOTAL] > MAX_ENTRIES or length > MAX_INDEX:
        fail_limit()
    # Also bound understated counts. The ZIP reader scans by central directory size.
    endpos = end[zipfile._ECD_LOCATION]
    if end[zipfile._ECD_SIGNATURE] == zipfile.stringEndArchive64:
        endpos -= zipfile.sizeEndCentDir64 + zipfile.sizeEndCentDir64Locator
    if length > endpos:
        raise zipfile.BadZipFile()
    reader.seek(endpos-length)
    if reader.read(length).count(zipfile.stringCentralDir) > MAX_ENTRIES:
        fail_limit()
    reader.seek(0)


def member(info):
    if info.flag_bits & (1 | 0x40):
        raise Problem(tr('暂不支持密码保护的 ZIP。', 'Password-protected ZIP files are not supported.'))
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise Problem(tr('只支持存储和 Deflate 压缩的 ZIP。', 'Only Store and Deflate ZIP entries are supported.'))
    name = info.orig_filename.replace('\\', '/')
    folder = name.endswith('/')
    parts = name.removesuffix('/').split('/')
    if len(parts) > 64 or len(os.fsencode(name)) > 3500:
        fail_limit()
    if (any(p in ('', '.', '..') or len(os.fsencode(p))>255 for p in parts)
            or re.match(r'^[a-zA-Z]:', name) or any(ord(c)<32 or c=='\x7f' for c in name)):
        raise Problem(tr('压缩包含不安全或无效的路径。', 'Archive contains an unsafe or invalid path.'))
    mode = stat.S_IFMT(info.external_attr >> 16)
    if mode not in (0, stat.S_IFDIR if folder else stat.S_IFREG) or (folder and info.file_size):
        raise Problem(tr('压缩包含链接、特殊文件或异常目录。', 'Links, special files and invalid directories are refused.'))
    return tuple(parts), folder


def inspect(z, cancel):
    files, dirs, explicit = set(), set(), set()
    todo = []
    total = 0
    if len(z.infolist()) > MAX_ENTRIES:
        fail_limit()
    for info in z.infolist():
        check(cancel)
        parts, folder = member(info)
        key = tuple(unicodedata.normalize('NFC', p).casefold() for p in parts)
        if (key in explicit or (not folder and key in dirs) or
                any(key[:n] in files for n in range(1, len(key)))):
            raise Problem(tr('文件名重复或与目录冲突。', 'Duplicate names or file and folder conflicts.'))
        explicit.add(key)
        for n in range(1, len(key)):
            dirs.add(key[:n])
        (dirs if folder else files).add(key)
        if len(files)+len(dirs)>MAX_ENTRIES:
            fail_limit()
        total += info.file_size
        if total > MAX_SIZE:
            fail_limit()
        todo.append((info, parts, folder))
    return todo, total, len(files)


def publish_folder(stage, out, stem, cancel):
    # Linux atomic no-clobber, including a pre-existing empty directory or link.
    rename = getattr(ctypes.CDLL(None, use_errno=True), 'renameat2', None)
    if rename is None:
        raise Problem(tr('当前系统不支持无覆盖解压。', 'This system lacks no-replace directory moves.'))
    rename.argtypes = [ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype = ctypes.c_int
    for i in range(1,10001):
        check(cancel)
        dst = out/(stem if i == 1 else f'{stem} ({i})')
        if rename(-100,os.fsencode(stage),-100,os.fsencode(dst),1)==0:
            return dst
        err = ctypes.get_errno()
        if err in (errno.EEXIST,errno.ENOTEMPTY):continue
        if err in (errno.EINVAL,errno.EOPNOTSUPP,errno.ENOSYS):
            raise Problem(tr('请选择支持无覆盖移动的本地保存目录。','Choose a local folder supporting no-replace moves.'))
        raise OSError(err,os.strerror(err),str(dst))
    raise Problem(tr('同名目录太多，请更改保存位置。','Too many conflicts. Choose a different destination.'))


def extract(src, opts, cancel, progress):
    if src.suffix.lower()!='.zip' or not stat.S_ISREG(src.lstat().st_mode):
        raise Problem(tr('请选择一个 .zip 文件。','Select a .zip file.'))
    progress(1,tr('检查压缩包','Checking ZIP'))
    stem = src.stem
    if stem.strip('.') == '' or any(ord(x)<32 for x in stem):
        stem = 'Archive'
    while len(os.fsencode(stem))>230: stem=stem[:-1]
    stem=stem.lstrip('.') or 'Archive'
    try:
        fd=os.open(src,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as reader:
            before=os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise Problem(tr('文件已变动。','Source changed.'))
            guard_index(reader)
            with zipfile.ZipFile(reader) as z:
                todo,total,files=inspect(z,cancel)
                summary=tr(f'{files} 个文件', f'{files} files')+' · '+size(total)
                parent=opts.out
                while not parent.exists() and parent.parent!=parent:parent=parent.parent
                if shutil.disk_usage(parent).free < total + RESERVE + len(todo)*4096:
                    raise Problem(tr('保存位置剩余空间不足。','Not enough free space at the destination.'))
                check(cancel)
                if opts.check_only:
                    return Result(src,summary)
                trim=bool(todo) and all(parts[0]==stem and (isdir or len(parts)>1)
                                         for _,parts,isdir in todo)
                with tempfile.TemporaryDirectory(prefix='.5linux-unpack-',dir=opts.out) as tmp:
                    stage=Path(tmp)/'contents'
                    stage.mkdir(mode=0o700)
                    done=0
                    for info,parts,isdir in todo:
                        check(cancel)
                        dest=stage.joinpath(*(parts[1:] if trim else parts))
                        if isdir:
                            dest.mkdir(mode=0o700,parents=True,exist_ok=True)
                            continue
                        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                        written=0
                        with z.open(info) as stream, dest.open('xb') as writer:
                            while chunk:=stream.read(CHUNK):
                                check(cancel)
                                written+=len(chunk)
                                done+=len(chunk)
                                if written>info.file_size or done>total:fail_limit()
                                writer.write(chunk)
                                progress(2+int(done*96/max(total,1)),tr('解压并校验','Extracting and verifying'))
                        if written!=info.file_size:raise zipfile.BadZipFile()
                    if done!=total or not same_file(before,os.fstat(fd)) or not same_file(before,src.lstat()):
                        raise Problem(tr('文件已变动，请重试。','Source changed. Try again.'))
                    check(cancel)
                    final=publish_folder(stage,opts.out,stem,cancel)
                    return Result(final,summary)
    except (zipfile.BadZipFile,zlib.error,EOFError,UnicodeError) as exc:
        raise Problem(tr('ZIP 损坏、文件名编码无效或校验失败。','Damaged ZIP, invalid name encoding or failed integrity check.')) from exc
    except NotImplementedError as exc:
        raise Problem(tr('不支持此 ZIP 格式。','Unsupported ZIP format.')) from exc
