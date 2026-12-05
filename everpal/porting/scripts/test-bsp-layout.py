#!/usr/bin/env python3
"""Regression checks for conservative repair of a disposable kernel checkout."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'layout', Path(__file__).with_name('prepare-bsp-layout.py'))
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='everpal-layout-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'kernel'
        self.root.mkdir()
        self.git('init', '-q')

    def git(self, *args):
        return subprocess.check_output(
            ['git', '-C', str(self.root), *args], text=True).strip()

    def file(self, name, text='source'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def link(self, name, target):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)
        return path

    def test_relocation_chain_and_preservation(self):
        self.file('vendor/oplus/kernel/cpu/trace.h')
        repair = self.link('dm/kernel/cpu', '../../../vendor/oplus/kernel/cpu')
        chain = self.link('dm/include/trace.h', '../kernel/cpu/trace.h')
        valid = self.link('valid', 'vendor/oplus/kernel/cpu')
        missing = self.link('missing', '../vendor/absent')
        outside = self.link('outside', '../../vendor/oplus/kernel/cpu')
        self.file('regular', 'preserved')
        self.git('add', '.')
        untracked = self.link('dm/kernel/untracked', '../../../vendor/oplus/kernel/cpu')
        result = layout.prepare(self.root)
        self.assertEqual(len(result['repairs']), 1)
        self.assertTrue(repair.exists())
        self.assertTrue(chain.exists())
        self.assertNotIn('dm/include/trace.h',
                         [x['path'] for x in result['unresolved_dangling_links']])
        for link, target in [(valid, 'vendor/oplus/kernel/cpu'),
                             (missing, '../vendor/absent'),
                             (outside, '../../vendor/oplus/kernel/cpu'),
                             (untracked, '../../../vendor/oplus/kernel/cpu')]:
            self.assertEqual(os.readlink(link), target)
        self.assertEqual((self.root / 'regular').read_text(), 'preserved')
        self.assertEqual(layout.prepare(self.root)['repairs'], [])

    def exception_fixture(self):
        name = 'dm/drivers/fingerprint'
        destination = 'vendor/fingerprint/drivers'
        self.file(destination + '/Kconfig', 'config REAL_DRIVER\n\ttristate\n')
        link = self.link(name, '../../../vendor/fingerprint/non_uff_drivers')
        self.git('add', '.')
        self.git('-c', 'user.name=Layout Test', '-c', 'user.email=layout@example.invalid',
                 'commit', '-qm', 'fixture')
        tree = self.git('rev-parse', 'HEAD:' + destination)
        return name, destination, link, tree

    def test_verified_exception_and_idempotence(self):
        name, destination, link, tree = self.exception_fixture()
        rules = {name: (os.readlink(link), destination, tree)}
        with patch.object(layout, 'EXCEPTIONS', rules):
            result = layout.prepare(self.root)
            self.assertEqual(result['repairs'][0]['destination_tree'], tree)
            self.assertTrue((link / 'Kconfig').is_file())
            self.assertEqual(layout.prepare(self.root)['repairs'], [])

    def test_unverified_exception_prevents_any_repair(self):
        name, destination, link, _ = self.exception_fixture()
        self.file('vendor/generic/source')
        earlier = self.link('a/link', '../../vendor/generic')
        self.git('add', '.')
        original = os.readlink(link)
        rules = {name: (original, destination, '0' * 40)}
        with patch.object(layout, 'EXCEPTIONS', rules):
            with self.assertRaisesRegex(ValueError, 'Unverified exception'):
                layout.prepare(self.root)
        self.assertEqual(os.readlink(link), original)
        self.assertEqual(os.readlink(earlier), '../../vendor/generic')

    def test_changed_old_target_is_rejected(self):
        name, destination, link, tree = self.exception_fixture()
        with patch.object(layout, 'EXCEPTIONS', {name: ('unexpected', destination, tree)}):
            with self.assertRaisesRegex(ValueError, 'Unexpected link target'):
                layout.prepare(self.root)


if __name__ == '__main__':
    unittest.main()
