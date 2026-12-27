# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
"""Credential checks. All values below are made up for testing."""
import unittest
import zipfile

from support import TempCase, core

import keycheck

FAKE_PEM = '-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAfakefakefake\n-----END OPENSSH PRIVATE KEY-----\n'
FAKE_AWS = 'aws_id = AKIA' + 'ABCDEFGHIJKLMNOP' + '\n'


class NameTests(unittest.TestCase):

    def test_name_risk(self):
        self.assertEqual(keycheck.name_risk('id_ed25519'), 'private')
        self.assertEqual(keycheck.name_risk('server.key'), 'keyfile')
        self.assertEqual(keycheck.name_risk('.env'), 'config')
        self.assertEqual(keycheck.name_risk('.env.production'), 'config')
        self.assertIsNone(keycheck.name_risk('.env.example'))
        self.assertIsNone(keycheck.name_risk('id_ed25519.pub'))
        self.assertIsNone(keycheck.name_risk('notes.txt'))

    def test_content_patterns(self):
        find = keycheck.find_in_block
        self.assertEqual(find(FAKE_PEM.encode())[0], 'private')
        self.assertEqual(find(FAKE_AWS.encode())[0], 'token')
        self.assertEqual(find(b'password = "Tr0ub4dor&3xyz"\n')[0], 'assignment')
        self.assertEqual(find('密码：hunter2hunter2\n'.encode())[0], 'assignment')

    def test_placeholders_not_flagged(self):
        find = keycheck.find_in_block
        self.assertIsNone(find(b'password = changeme\n'))
        self.assertIsNone(find(b'api_key = os.getenv("API_KEY")\n'))
        self.assertIsNone(find(b'token: ${TOKEN}\n'))
        self.assertIsNone(find(b'Just ordinary prose about keys and tokens.\n'))

    def test_display_masks_token_in_file_name(self):
        name = 'backup-AKIA' + 'ABCDEFGHIJKLMNOP' + '.txt'
        self.assertNotIn('ABCDEFGHIJKLMNOP', keycheck.display(name))


class ReviewTests(TempCase):

    def tree(self):
        self.write('p/readme.txt', 'nothing here\n')
        self.write('p/deploy/conf.ini', 'line1\n' + FAKE_AWS)
        self.write('p/keys/id_rsa', FAKE_PEM)
        return self.tmp / 'p'

    def test_check_only_reports_flagged_files_with_line(self):
        with self.assertRaises(core.Problem) as cm:
            self.run_zip(self.tree(), check_only=True)
        msg = str(cm.exception)
        self.assertIn('2 files may contain secrets', msg)
        self.assertIn('p/deploy/conf.ini · L2', msg)
        self.assertNotIn('ABCDEFGHIJKLMNOP', msg)  # values never shown

    def test_default_stops_packing(self):
        with self.assertRaises(core.Problem) as cm:
            self.run_zip(self.tree())
        self.assertTrue(str(cm.exception).startswith('Not packed.'))
        self.assertFalse(list(self.out.glob('*.zip')))

    def test_exclude_sensitive_omits_flagged_files(self):
        res = self.run_zip(self.tree(), exclude_sensitive=True)
        with zipfile.ZipFile(res.path) as z:
            names = z.namelist()
        self.assertIn('p/readme.txt', names)
        self.assertNotIn('p/deploy/conf.ini', names)
        self.assertNotIn('p/keys/id_rsa', names)
        self.assertIn('Excluded 2 flagged files', res.info)

    def test_review_callback_can_include(self):
        seen = []

        def review(alerts, cancel):
            seen.extend(a.kind for a in alerts)
            return 'include'
        res = self.run_zip(self.tree(), review=review)
        self.assertEqual(sorted(seen), ['private', 'token'])
        with zipfile.ZipFile(res.path) as z:
            self.assertIn('p/keys/id_rsa', z.namelist())

    def test_hidden_sensitive_folder_counted_as_skipped(self):
        self.write('h/a.txt', 'a')
        self.write('h/.ssh/id_ed25519', FAKE_PEM)
        res = self.run_zip(self.tmp / 'h')
        self.assertIn('Skipped 1 potentially sensitive hidden item', res.info)
        with zipfile.ZipFile(res.path) as z:
            self.assertFalse(any('.ssh' in n for n in z.namelist()))


if __name__ == '__main__':
    unittest.main()
