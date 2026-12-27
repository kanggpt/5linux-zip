# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hongfeng Kang
import os
import unittest
import zipfile

from support import TempCase, core


class PackTests(TempCase):

    def make_tree(self):
        self.write('proj/a.txt', 'alpha\n')
        self.write('proj/sub/b.bin', bytes(range(256)) * 10)
        self.write('proj/.hidden/c.txt', 'secretless\n')
        return self.tmp / 'proj'

    def test_pack_folder_creates_verified_zip_and_keeps_original(self):
        src = self.make_tree()
        res = self.run_zip(src)
        self.assertEqual(res.path, self.out / 'proj.zip')
        with zipfile.ZipFile(res.path) as z:
            self.assertIsNone(z.testzip())
            names = set(z.namelist())
            self.assertIn('proj/a.txt', names)
            self.assertIn('proj/sub/b.bin', names)
            self.assertEqual(z.read('proj/sub/b.bin'), bytes(range(256)) * 10)
        self.assertTrue((src / 'a.txt').is_file())

    def test_hidden_items_skipped_by_default_and_included_on_request(self):
        src = self.make_tree()
        res = self.run_zip(src)
        with zipfile.ZipFile(res.path) as z:
            self.assertFalse(any('.hidden' in n for n in z.namelist()))
        self.assertIn('hidden', res.info)
        res2 = self.run_zip(src, hidden=True)
        with zipfile.ZipFile(res2.path) as z:
            self.assertIn('proj/.hidden/c.txt', z.namelist())

    def test_existing_result_is_not_replaced(self):
        src = self.make_tree()
        first = self.run_zip(src)
        second = self.run_zip(src)
        self.assertEqual(second.path.name, 'proj (2).zip')
        self.assertTrue(first.path.is_file())

    def test_check_only_writes_nothing(self):
        src = self.make_tree()
        res = self.run_zip(src, check_only=True)
        self.assertIn('2 files', res.info)
        self.assertFalse(self.out.exists())

    def test_windows_incompatible_name_refused_unless_disabled(self):
        self.write('w/CON.txt', 'x')
        with self.assertRaises(core.Problem):
            self.run_zip(self.tmp / 'w')
        res = self.run_zip(self.tmp / 'w', windows=False)
        self.assertTrue(res.path.is_file())

    def test_windows_case_collision_refused(self):
        self.write('c/Readme.txt', 'x')
        self.write('c/README.txt', 'y')
        with self.assertRaises(core.Problem):
            self.run_zip(self.tmp / 'c')

    def test_output_inside_input_refused(self):
        src = self.make_tree()
        opts = core.Settings(src / 'out')
        with self.assertRaises(core.Problem):
            core.process('zip', src, opts)

    def test_symlink_inside_folder_refused(self):
        src = self.make_tree()
        os.symlink(src / 'a.txt', src / 'link.txt')
        with self.assertRaises(core.Problem):
            self.run_zip(src)

    def test_fast_mode_stores_precompressed_files(self):
        self.write('m/photo.jpg', os.urandom(4096))
        self.write('m/notes.txt', 'text ' * 200)
        res = self.run_zip(self.tmp / 'm', fast=True)
        with zipfile.ZipFile(res.path) as z:
            self.assertEqual(z.getinfo('m/photo.jpg').compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.getinfo('m/notes.txt').compress_type, zipfile.ZIP_DEFLATED)

    def test_only_zip_kind_supported(self):
        src = self.make_tree()
        with self.assertRaises(ValueError):
            core.process('video', src, self.settings())


if __name__ == '__main__':
    unittest.main()
