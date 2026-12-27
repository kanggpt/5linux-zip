# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
import stat
import unittest
import zipfile

from support import TempCase, core


class UnpackTests(TempCase):

    def zip_with(self, name, entries):
        path = self.tmp / name
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for entry, data in entries:
                if isinstance(entry, zipfile.ZipInfo):
                    z.writestr(entry, data)
                else:
                    z.writestr(entry, data)
        return path

    def test_pack_then_extract_round_trip(self):
        self.write('tree/a.txt', 'alpha\n')
        self.write('tree/deep/er/b.dat', bytes(range(200)) * 50)
        packed = self.run_zip(self.tmp / 'tree')
        res = self.run_zip(packed.path, extract=True)
        self.assertEqual(res.path, self.out / 'tree')
        self.assertEqual((res.path / 'a.txt').read_text(), 'alpha\n')
        self.assertEqual((res.path / 'deep/er/b.dat').read_bytes(), bytes(range(200)) * 50)

    def test_extract_without_common_folder_keeps_names(self):
        z = self.zip_with('flat.zip', [('x.txt', 'x'), ('y/z.txt', 'z')])
        res = self.run_zip(z, extract=True)
        self.assertEqual((res.path / 'x.txt').read_text(), 'x')
        self.assertEqual((res.path / 'y/z.txt').read_text(), 'z')

    def test_second_extraction_gets_new_folder(self):
        z = self.zip_with('two.zip', [('x.txt', 'x')])
        first = self.run_zip(z, extract=True)
        second = self.run_zip(z, extract=True)
        self.assertNotEqual(first.path, second.path)
        self.assertTrue((first.path / 'x.txt').is_file())

    def test_path_traversal_refused_and_nothing_written(self):
        z = self.zip_with('evil.zip', [('../escape.txt', 'bad')])
        with self.assertRaises(core.Problem):
            self.run_zip(z, extract=True)
        self.assertFalse((self.tmp / 'escape.txt').exists())
        self.assertFalse((self.out / 'evil').exists())

    def test_absolute_and_drive_paths_refused(self):
        for name in ('/abs.txt', 'C:/win.txt'):
            z = self.zip_with('p.zip', [(name, 'bad')])
            with self.assertRaises(core.Problem, msg=name):
                self.run_zip(z, extract=True)
            z.unlink()

    def test_symlink_entry_refused(self):
        info = zipfile.ZipInfo('link')
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        z = self.zip_with('link.zip', [(info, 'target')])
        with self.assertRaises(core.Problem):
            self.run_zip(z, extract=True)

    def test_encrypted_entry_refused(self):
        z = self.zip_with('pw.zip', [('a.txt', 'a')])
        data = bytearray(z.read_bytes())
        # Set the "encrypted" flag bit in the local and central headers.
        for sig in (b'PK\x03\x04', b'PK\x01\x02'):
            i = data.find(sig)
            off = i + (6 if sig == b'PK\x03\x04' else 8)
            data[off] |= 1
        z.write_bytes(bytes(data))
        with self.assertRaises(core.Problem):
            self.run_zip(z, extract=True)

    def test_damaged_zip_refused(self):
        z = self.zip_with('broken.zip', [('a.txt', 'a' * 1000)])
        data = bytearray(z.read_bytes())
        data[40:60] = b'\xff' * 20  # corrupt compressed data
        z.write_bytes(bytes(data))
        with self.assertRaises(core.Problem):
            self.run_zip(z, extract=True)
        self.assertFalse((self.out / 'broken').exists())

    def test_not_a_zip_refused(self):
        p = self.write('fake.zip', 'not a zip')
        with self.assertRaises(core.Problem):
            self.run_zip(p, extract=True)

    def test_check_only_reports_without_writing(self):
        z = self.zip_with('c.zip', [('a.txt', 'abc')])
        res = self.run_zip(z, extract=True, check_only=True)
        self.assertIn('1 files', res.info)
        self.assertFalse((self.out / 'c').exists())


if __name__ == '__main__':
    unittest.main()
