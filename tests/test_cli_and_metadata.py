# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
import contextlib
import io
import re
import unittest
import xml.etree.ElementTree as ET
import zipfile

from support import ROOT, SRC, TempCase, core

import main


METAINFO = 'data/com._5linux.Zip.metainfo.xml'
SPDX_EXCEPTIONS = {METAINFO: 'CC0-1.0'}

class CliTests(TempCase):

    def test_version(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            main.main(['--version'])
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(buf.getvalue().strip(), '0.7.2')

    def test_batch_pack_and_extract(self):
        self.write('cli/a.txt', 'a')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main.main(['--lang', 'en', '--batch', str(self.tmp / 'cli'), '-o', str(self.out)]), 0)
            self.assertTrue((self.out / 'cli.zip').is_file())
            self.assertEqual(main.main(['--lang', 'en', '--batch', '--extract', str(self.out / 'cli.zip'),
                                        '-o', str(self.tmp / 'x')]), 0)
        self.assertEqual((self.tmp / 'x/cli/a.txt').read_text(), 'a')

    def test_invalid_combination_exits_2(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            main.main(['--exclude-sensitive', 'x'])
        self.assertEqual(cm.exception.code, 2)


class MetadataTests(unittest.TestCase):

    def test_single_version_everywhere(self):
        self.assertEqual(core.VERSION, '0.7.2')
        self.assertEqual(core.ZIP_VERSION, core.VERSION)
        make = (ROOT / 'Makefile').read_text()
        self.assertIn('VERSION     = 0.7.2', make)
        self.assertIn('"5linux-zip 0.7.2"', (ROOT / 'man/5linux-zip.1').read_text())
        self.assertIn('## 0.7.2', (ROOT / 'CHANGELOG.md').read_text())
        tree = ET.parse(ROOT / 'data/com._5linux.Zip.metainfo.xml')
        releases = [r.get('version') for r in tree.getroot().iter('release')]
        self.assertEqual(releases[0], '0.7.2')
        self.assertIn('0.6.0', releases)
        self.assertEqual(tree.getroot().findtext('project_license'), 'GPL-3.0-or-later')

    def test_no_dead_video_references(self):
        for path in SRC.glob('*.py'):
            text = path.read_text()
            self.assertNotRegex(text, r'\bimport video\b|from video import', path.name)

    def test_every_source_file_has_spdx_header(self):
        files = [p for p in ROOT.rglob('*') if p.is_file() and p.name != 'LICENSE'
                 and not any(part.startswith('.') or part in ('__pycache__', 'build')
                             for part in p.relative_to(ROOT).parts)
                 and not p.name.endswith(('.pyc', '.tar.gz', '.sha256', '.png'))]
        missing = [str(p.relative_to(ROOT)) for p in files
                   if 'SPDX-License-Identifier: ' + SPDX_EXCEPTIONS.get(
                       p.relative_to(ROOT).as_posix(), 'GPL-3.0-or-later')
                   not in p.read_text(errors='replace')[:400]]
        self.assertEqual(missing, [])

    def test_metainfo_licenses_are_consistent(self):
        # The metadata file itself is CC0-1.0 (AppStream convention); the
        # program it describes stays GPL-3.0-or-later.
        path = ROOT / METAINFO
        tree = ET.parse(path)
        self.assertEqual(tree.findtext('metadata_license'), 'CC0-1.0')
        self.assertEqual(tree.findtext('project_license'), 'GPL-3.0-or-later')
        self.assertIn('SPDX-License-Identifier: CC0-1.0', path.read_text()[:400])

    def test_no_network_modules_in_sources(self):
        for path in SRC.glob('*.py'):
            text = path.read_text()
            self.assertIsNone(re.search(r'^\s*(import|from)\s+(socket|urllib|http|requests|ftplib)\b',
                                        text, re.M), path.name)


if __name__ == '__main__':
    unittest.main()
