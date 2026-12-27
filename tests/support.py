# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Shared test setup: import path, isolated HOME and XDG directories. Offline."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'src'
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import core  # noqa: E402

core.ZH = False  # English messages in tests


class TempCase(unittest.TestCase):
    """Each test gets a private directory and private HOME/XDG locations."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='5lz-test-')
        self.tmp = Path(self._tmp.name)
        self._env = {k: os.environ.get(k) for k in ('HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME')}
        os.environ['HOME'] = str(self.tmp / 'home')
        os.environ['XDG_CONFIG_HOME'] = str(self.tmp / 'config')
        os.environ['XDG_STATE_HOME'] = str(self.tmp / 'state')
        (self.tmp / 'home').mkdir()
        self.out = self.tmp / 'out'

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def write(self, rel, data=b'hello\n'):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        return p

    def settings(self, **kw):
        return core.Settings(self.out, **kw)

    def run_zip(self, src, **kw):
        return core.process('zip', src, self.settings(**kw), Event())


def have_cryptography():
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False
