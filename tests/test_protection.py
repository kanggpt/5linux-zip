# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
import unittest
import zipfile
from unittest import mock

from support import TempCase, core, have_cryptography

if have_cryptography():
    import protection

PASS = 'correct horse battery staple'


@unittest.skipUnless(have_cryptography(), 'python3-cryptography not installed')
class ProtectionTests(TempCase):

    def setUp(self):
        super().setUp()
        self.src = self.tmp / 'doc.zip'
        with zipfile.ZipFile(self.src, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('doc/readme.txt', 'confidential report\n' * 50)

    def test_round_trip_plain_mode(self):
        saved = protection.encrypt(self.src, self.out, PASS)
        self.assertEqual(saved.path.suffix, '.5lz')
        blob = saved.path.read_bytes()
        self.assertEqual(blob[:5], b'5LZ\x01P')
        self.assertNotIn(b'confidential', blob)
        back = protection.decrypt(saved.path, self.tmp / 'back', PASS)
        self.assertEqual(back.path.read_bytes(), self.src.read_bytes())

    def test_layout_matches_documentation(self):
        saved = protection.encrypt(self.src, self.out, PASS)
        blob = saved.path.read_bytes()
        # magic+mode (5) + salt (16) + nonce (12) + ciphertext (len zip) + tag (16)
        self.assertEqual(len(blob), 5 + 16 + 12 + self.src.stat().st_size + 16)

    def test_wrong_passphrase_refused(self):
        saved = protection.encrypt(self.src, self.out, PASS)
        with self.assertRaises(core.Problem):
            protection.decrypt(saved.path, self.tmp / 'back', 'wrong passphrase here')

    def test_tampered_file_refused(self):
        saved = protection.encrypt(self.src, self.out, PASS)
        data = bytearray(saved.path.read_bytes())
        data[-20] ^= 1
        saved.path.write_bytes(bytes(data))
        with self.assertRaises(core.Problem):
            protection.decrypt(saved.path, self.tmp / 'back', PASS)

    def test_tampered_header_refused(self):
        saved = protection.encrypt(self.src, self.out, PASS)
        data = bytearray(saved.path.read_bytes())
        data[10] ^= 1  # salt is authenticated as associated data
        saved.path.write_bytes(bytes(data))
        with self.assertRaises(core.Problem):
            protection.decrypt(saved.path, self.tmp / 'back', PASS)

    def test_short_passphrase_refused(self):
        with self.assertRaises(core.Problem):
            protection.encrypt(self.src, self.out, 'short')

    def test_non_zip_refused(self):
        fake = self.write('fake.zip', 'plain text')
        with self.assertRaises(core.Problem):
            protection.encrypt(fake, self.out, PASS)

    def test_key_derivation_parameters(self):
        import hashlib
        salt = b'\x01' * 16
        with mock.patch('hashlib.pbkdf2_hmac', wraps=hashlib.pbkdf2_hmac) as spy:
            key, auth = protection._keys(PASS, salt)
        spy.assert_called_once_with('sha512', PASS.encode(), salt, 600000, 64)
        self.assertEqual(len(key), 32)
        self.assertEqual(len(auth), 32)

    def test_first_open_deadline_and_unlock_record(self):
        with mock.patch.object(protection, '_now', return_value=1_800_000_000):
            saved = protection.encrypt(self.src, self.out, PASS, hours=2)
        self.assertEqual(saved.deadline, 1_800_000_000 + 7200)
        self.assertEqual(saved.path.read_bytes()[4:5], b'F')
        # Within the deadline: decrypts and records the unlock.
        with mock.patch.object(protection, '_now', return_value=1_800_000_000 + 3600):
            first = protection.decrypt(saved.path, self.tmp / 'b1', PASS)
        self.assertEqual(first.warning, '')
        records = list((self.tmp / 'state/5Linux/zip/opened').glob('*.ok'))
        self.assertEqual(len(records), 1)
        # After the deadline, the recorded profile still decrypts.
        with mock.patch.object(protection, '_now', return_value=1_800_000_000 + 99999):
            again = protection.decrypt(saved.path, self.tmp / 'b2', PASS)
        self.assertEqual(again.path.read_bytes(), self.src.read_bytes())
        # Without the record, the deadline applies.
        records[0].unlink()
        with mock.patch.object(protection, '_now', return_value=1_800_000_000 + 99999):
            with self.assertRaises(protection.Expired):
                protection.decrypt(saved.path, self.tmp / 'b3', PASS)

    def test_deadline_is_only_as_good_as_the_local_clock(self):
        # Documented limitation: setting the clock back bypasses the deadline.
        with mock.patch.object(protection, '_now', return_value=1_800_000_000):
            saved = protection.encrypt(self.src, self.out, PASS, hours=1)
        with mock.patch.object(protection, '_now', return_value=1_800_000_000 + 60):
            res = protection.decrypt(saved.path, self.tmp / 'b', PASS)
        self.assertTrue(res.path.is_file())

    def test_clock_far_before_creation_refused(self):
        with mock.patch.object(protection, '_now', return_value=1_800_000_000):
            saved = protection.encrypt(self.src, self.out, PASS, hours=1)
        with mock.patch.object(protection, '_now', return_value=1_800_000_000 - 1000):
            with self.assertRaises(core.Problem):
                protection.decrypt(saved.path, self.tmp / 'b', PASS)

    def test_invalid_hours_refused(self):
        for hours in (0, 169):
            with self.assertRaises(core.Problem):
                protection.encrypt(self.src, self.out, PASS, hours=hours)


if __name__ == '__main__':
    unittest.main()
