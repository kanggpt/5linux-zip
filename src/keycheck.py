# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Local, bounded checks for accidental disclosure during ZIP creation.

Only inspect regular files in a requested archive. Return relative names, categories
and line numbers. No secret values, network lookups or persisted scan results.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
from core import Problem, check, same_file, tr

BLOCK = 64 * 1024
OVERLAP = 512
_PRIVATE = re.compile(rb'-----BEGIN (?:[A-Z0-9-]{1,16} ){0,3}PRIVATE KEY(?: BLOCK)?-----')
_TOKEN = re.compile(rb'(?<![A-Za-z0-9])(?:sk-(?:proj-|ant-|live-)?[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{25,}|github_pat_[A-Za-z0-9_]{25,}|AIza[A-Za-z0-9_-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16}|(?:sk|rk)_live_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{20,})')
_ASSIGN = re.compile(
    rb'''(?ix)(?:^|[^a-z0-9])(?:api[_. -]?key|(?:access|secret|private|signing)[_.-]?key(?:[_.-]?id)?|(?:api|auth|access|refresh|bot|session|bearer|security)[_.-]?token|token|secret|(?:api|app|client)[_.-]?secret|password|passwd|pwd)'''
    rb"""["']?[ \t]{0,32}[:=][ \t]{0,32}["']?([^ \t\r\n"'\\,;}\]\x00]{4,160})""")
_BEARER = re.compile(rb'(?i)\bbearer[ \t]{1,12}([A-Za-z0-9._~+/=-]{12,160})')
_BARE = re.compile(rb"""(?i)(?:^|[^A-Za-z0-9_])key["']?[ \t]{0,32}[:=][ \t]{0,32}["']?([A-Za-z0-9+_.~/-]{16,160})""")
_CN = re.compile(r"""(?:密钥|令牌|密码|访问密钥|私钥)["']?[ \t]{0,32}(?:[:=]|：)[ \t]{0,32}["']?([^ \t\r\n"'\\,;}\]\x00]{6,160})""".encode())
_MASK = re.compile(r'(?i)(?:sk-|gh[pousr]_|github_pat_|AIza|[a-z0-9_-]{20})[a-z0-9_-]{4,}')
_SKIP = {b'null',b'none',b'true',b'false',b'undefined',b'example',b'placeholder',
         b'changeme',b'replace_me',b'your_api_key',b'your_api_key_here',b'your_token_here',b'redacted'}
_TITLES = {
    'private':('疑似私钥','Possible private key'),
    'config':('敏感配置文件','Sensitive configuration'),
    'keyfile':('可能含密钥的文件','Possible key file'),
    'token':('疑似 API 密钥或令牌','Possible API key or token'),
    'assignment':('疑似明文凭据','Possible hard-coded credential'),
}

def name_risk(path):
    p = Path(path)
    n = p.name.casefold()
    if n.endswith('.pub'):
        return None
    if n in ('id_rsa','id_ed25519','id_dsa','id_ecdsa','id_ecdsa_sk','id_ed25519_sk','identity','secring.gpg'):
        return 'private'
    if n.endswith(('.key','.p12','.pfx','.ppk','.jks','.keystore','.kdbx')):
        return 'keyfile'
    if n in ('.env','.netrc','_netrc','.npmrc','.pypirc','credentials.json','credentials','auth.json',
             'service-account.json','service_account.json','secrets.json','secrets.yaml','secrets.yml','kubeconfig'):
        return 'config'
    if n.startswith('.env.') and n not in ('.env.sample','.env.example','.env.template','.env.dist'):
        return 'config'
    if n=='config' and p.parent.name in ('.kube','.docker'):
        return 'config'
    return None

def display(name):
    text = ''.join(c if c.isprintable() else '?' for c in name)
    return '/'.join('[…]' if _TOKEN.search(part.encode('utf-8', 'replace')) else _MASK.sub('[…]', part) for part in text.split('/'))

@dataclass(frozen=True)
class Alert:
    label: str
    kind: str
    line: int = 0

    def description(self):
        pos = f' · L{self.line}' if self.line else ''
        return f'{self.label}{pos}  ·  {tr(*_TITLES[self.kind])}'


def plausible(value):
    value=value.lower()
    return (value not in _SKIP and value.strip(b'*.-x_') and not value.startswith(
        (b'$',b'{{',b'<',b'os.getenv(',b'os.environ',b'process.env.',b'getenv(',b'env(',b'import.meta.env.')))


def find_in_block(data):
    for regex, kind in ((_PRIVATE,'private'),(_TOKEN,'token'),(_BEARER,'token'),(_ASSIGN,'assignment'),(_BARE,'assignment'),(_CN,'assignment')):
        for hit in regex.finditer(data):
            if not hit.lastindex or plausible(hit[1]):
                return kind,hit.start(1 if hit.lastindex else 0)
    return None


def scan(path, rel, before, cancel):
    risk=name_risk(rel)
    if risk:
        return Alert(display(rel),risk),False
    if _TOKEN.search(os.fsencode(path.name)):
        return Alert(display(rel),'token'),False
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        if not same_file(before,os.fstat(fd)):
            raise Problem(tr('扫描时文件已变动，请重试。','File changed during check. Try again.'))
        overlap=b''
        lines=0
        binary=False
        while True:
            check(cancel)
            block=f.read(BLOCK)
            if not block:break
            data=overlap+block
            if b'\0' in block:
                binary=True
                break
            found=find_in_block(data)
            if found:
                kind,start=found
                return Alert(display(rel),kind,1+lines+data.count(b'\n',0,start)),False
            cut=max(0,len(data)-OVERLAP)
            lines+=data.count(b'\n',0,cut)
            overlap=data[cut:]
        if not same_file(before,os.fstat(fd)):
            raise Problem(tr('扫描时文件已变动，请重试。','File changed during check. Try again.'))
        if path.suffix.lower()=='.pem' and (binary or b'-----END CERTIFICATE-----' not in overlap
                                             and b'-----END PUBLIC KEY-----' not in overlap):
            return Alert(display(rel),'keyfile'),False
        return None,binary


def review(items, opts, cancel, progress):
    alerts=[]
    flagged=set()
    binary=0
    for n,(path,rel,before) in enumerate(items):
        check(cancel)
        if not stat.S_ISREG(before.st_mode):
            continue
        progress(2+int(17*n/max(1,len(items))),tr('本机检查密钥','Checking for secrets locally'))
        alert,partial=scan(path,rel,before,cancel)
        binary+=int(partial)
        if alert is not None:
            alerts.append(alert)
            flagged.add(path)
    check(cancel)
    notes=[]
    if binary:
        notes.append(tr(f'{binary} 个二进制文件仅检查名称',f'{binary} binary files checked by name only'))
    if not alerts:
        return items,notes
    count=len(alerts)
    headline=tr(f'{count} 个文件可能含有密钥或凭据', '1 file may contain secrets' if count==1 else f'{count} files may contain secrets')
    report='\n'.join([headline]+[a.description() for a in alerts[:40]])
    if count>40:report+=tr('\n仅显示前 40 项。','\nOnly the first 40 files are shown.')
    if opts.check_only:
        raise Problem(report)
    decision='exclude' if opts.exclude_sensitive else 'skip'
    if opts.review is not None:
        decision=opts.review(tuple(alerts),cancel)
    check(cancel)
    if decision=='exclude':
        clean=[i for i in items if i[0] not in flagged]
        if not any(stat.S_ISREG(i[2].st_mode) for i in clean):
            raise Problem(tr('排除后没有文件，未打包。','No files left after exclusion. No ZIP created.'))
        notes.insert(0,tr(f'已排除 {count} 个疑似敏感文件', 'Excluded 1 flagged file' if count==1 else f'Excluded {count} flagged files'))
        return clean,notes
    if decision=='include':
        notes.insert(0,tr(f'已确认保留 {count} 个疑似敏感文件',f'Included {count} flagged file(s) by request'))
        return items,notes
    raise Problem(tr('未打包，','Not packed. ')+report)
