# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Explicit single-ZIP encryption to a new file. No automatic extraction."""
import hashlib
import hmac
import io
import os
from pathlib import Path
import secrets
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from threading import Event

from core import Problem, tr, publish, same_file
import time
import struct

MAGIC = b'5LZ\x01'
OFFLINE, FIRST = b'P', b'F'
MAX_HOURS = 168
HEADER = 5+16+12
TIMES = struct.Struct(">QQ")
FIRST_HEADER = HEADER + TIMES.size
LIMIT = 64*1024*1024


@dataclass(frozen=True)
class Saved:
    path: Path
    mode: bytes
    deadline: int = 0
    warning: str = ""


def _modules():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.exceptions import InvalidTag
    except ImportError:
        raise Problem(tr('加密和解密需要安装 python3-cryptography。',
                         'Install python3-cryptography to encrypt and decrypt.')) from None
    return AESGCM, InvalidTag


def _keys(password, salt):
    if not isinstance(password,str) or not 12 <= len(password) <= 256 or not password.strip():
        raise Problem(tr('密码需为 12 至 256 个字符。请使用独立的长密码。',
                         'Use a unique passphrase of 12 to 256 characters.'))
    both = hashlib.pbkdf2_hmac('sha512', password.encode('utf-8'), salt, 600000, 64)
    return both[:32],both[32:]


class Expired(Problem):
    def __init__(self):
        super().__init__(tr('首次打开期限已过。本账户没有此副本的解锁记录，请让发件人重新生成。',
                            'First-open deadline passed. No local unlock record. Ask the sender for a new copy.'))


def _now():
    return int(time.time())


def _record(blob, auth):
    base = Path(os.environ.get('XDG_STATE_HOME',''))
    if not base.is_absolute():
        base = Path.home()/'.local'/'state'
    digest = hashlib.sha256(blob).digest()
    name = digest.hex()+'.ok'
    mark = hmac.digest(auth, b'5Linux Zip | first-open | v1\0'+digest,'sha256')
    return base/'5Linux'/'zip'/'opened'/name, mark


def _known(path, mark):
    try:
        fd = os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
                return False
            return hmac.compare_digest(f.read(len(mark)+1),mark)
    except OSError:
        return False


def _remember(path, mark):
    # Commit only after an authenticated ZIP has been restored successfully.
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    st = path.parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
        raise PermissionError
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(mark)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)


def pretty(epoch):
    return time.strftime('%Y-%m-%d %H:%M:%S %Z',time.localtime(epoch))


def _read(path, locked):
    suffix = '.5lz' if locked else '.zip'
    if path.suffix.lower() != suffix or path.is_symlink() or not path.is_file():
        raise Problem(tr(f'请选择单个 {suffix} 文件，请勿选择链接。',f'Select one regular {suffix} file. Links are unsupported.'))
    limit = LIMIT + (FIRST_HEADER+16 if locked else 0)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            raise Problem(tr('仅支持不超过 64 MiB 的 ZIP。','Choose a ZIP up to 64 MiB.'))
        data = f.read(limit+1)
        if len(data) != st.st_size or not same_file(st,os.fstat(f.fileno())):
            raise Problem(tr('文件有变化，请重试。','File changed. Try again.'))
    return data


def inspect_mode(header):
    if header[:4] == MAGIC and header[4:5] in (b'T', b'D'):
        raise Problem(tr('旧测试版的限时附件无法离线打开，请用原 ZIP 重新生成。',
                         'Legacy timed previews cannot be opened offline. Create a new copy from the original ZIP.'))
    if header[:4] != MAGIC or header[4:5] not in (OFFLINE,FIRST):
        raise Problem(tr('无法识别此 5LZ 文件。','Unrecognized 5LZ file.'))
    return header[4:5]


def metadata(header):
    mode = inspect_mode(header)
    if len(header) < HEADER or (mode == FIRST and len(header) < FIRST_HEADER):
        raise Problem(tr('文件头不完整。','Incomplete attachment header.'))
    if mode == OFFLINE:
        return mode,0,0
    start,end = TIMES.unpack_from(header,HEADER)
    length = end-start
    if not (0 < start < end < 4102444800 and
            (length == 60 or (length%3600 == 0 and 1 <= length//3600 <= MAX_HOURS))):
        raise Problem(tr('首次打开期限无效，文件可能已损坏。','Invalid first-open period. The file may be damaged.'))
    return mode,start,end


def _save(folder,stem,suffix,content):
    folder = Path(folder)
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise Problem(tr('请选择真实的保存文件夹。','Select a real output directory.'))
    with tempfile.NamedTemporaryFile(dir=folder,prefix='.5lz-') as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
        return publish(Path(f.name),folder,stem,suffix,Event())


def encrypt(source,folder,password,*,hours=None,quick=False):
    AESGCM,_ = _modules()
    source = Path(source)
    if hours is not None and (quick or type(hours) is not int or not 1 <= hours <= MAX_HOURS):
        raise Problem(tr('请选择 1 至 168 小时。','Choose 1 to 168 hours.'))
    mode = FIRST if hours is not None or quick else OFFLINE
    data = _read(source,False)
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise Problem(tr('请选择有效的 ZIP。','Select a valid ZIP.'))
    salt,nonce = secrets.token_bytes(16),secrets.token_bytes(12)
    key,_ = _keys(password,salt)
    header = MAGIC+mode+salt+nonce
    deadline = 0
    if mode == FIRST:
        start = _now()
        deadline = start + (60 if quick else hours*3600)
        header += TIMES.pack(start,deadline)
        metadata(header)
    blob = header+AESGCM(key).encrypt(nonce,data,header)
    return Saved(_save(folder,source.stem,'.5lz',blob),mode,deadline)


def decrypt(source,folder,password,*,expected_mode=None):
    AESGCM,InvalidTag = _modules()
    source = Path(source)
    blob = _read(source,True)
    mode,start,end = metadata(blob)
    length = FIRST_HEADER if mode == FIRST else HEADER
    if len(blob)<length+16 or (expected_mode is not None and expected_mode != mode):
        raise Problem(tr('文件不完整或已改变，请重新选择。','File incomplete or changed. Select it again.'))
    header = blob[:length]
    key,auth = _keys(password,header[5:21])
    pending = False
    if mode == FIRST:
        path,mark = _record(blob,auth)
        pending = not _known(path,mark)
        if pending:
            now = _now()
            if now >= end:
                raise Expired()
            if now < start-300:
                raise Problem(tr('本机时间早于生成时间，请检查系统时钟。','This device clock precedes creation. Check the system time.'))
    try:
        data = AESGCM(key).decrypt(header[21:HEADER],blob[length:],header)
    except (ValueError,InvalidTag):
        raise Problem(tr('密码不正确或文件已损坏。','Incorrect password or file damaged.')) from None
    if len(data)>LIMIT or not zipfile.is_zipfile(io.BytesIO(data)):
        raise Problem(tr('内容不是有效的 ZIP。','The contents are not a valid ZIP.'))
    if pending and _now() >= end:
        raise Expired()
    out = _save(folder,source.stem,'.zip',data)
    warning = ''
    if pending:
        try:
            _remember(path,mark)
        except OSError:
            warning = tr('请保留新 ZIP。本机未能保存解锁记录，原附件仍受期限限制。',
                         'Keep this ZIP. Could not record the unlock. The attachment still has a deadline.')
    return Saved(out,mode,warning=warning)


def cli(args):
    import getpass
    import sys
    import warnings
    try:
        path = args.paths[0]
        dest = args.output or Path.home()/'5Linux'/'Zip'
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            password = getpass.getpass(tr('密码  ','Password  '))
            if args.encrypt:
                if password != getpass.getpass(tr('再次输入  ','Repeat password  ')):
                    raise Problem(tr('两次密码不一致。','Passwords do not match.'))
                saved = encrypt(path,dest,password,hours=args.expires_hours)
            else:
                saved = decrypt(path,dest,password)
        print(saved.path)
        if saved.deadline:
            print(tr('首次打开截止  ','First open by  ')+pretty(saved.deadline))
        elif saved.warning:
            print(saved.warning,file=sys.stderr)
        elif saved.mode == FIRST:
            print(tr('本账户已解锁，后续仍需密码。','Unlocked for this profile. Passphrase still required.'))
        return 0
    except (EOFError,KeyboardInterrupt,getpass.GetPassWarning):
        print(tr('已取消。请使用支持隐藏输入的终端。','Cancelled. Use a terminal with hidden input.'),file=sys.stderr)
    except Problem as err:
        print(str(err),file=sys.stderr)
    except OSError:
        print(tr('请检查文件、可用空间和权限。','Check the files, free space and permissions.'),file=sys.stderr)
    return 1
