#!/usr/bin/env python3
"""Compile the actual Xiaomi bridge with mocked kernel services and exercise it.

Mocks are host-only fault/concurrency controls, never driver implementations.
The runner module build separately validates real 6.6 headers and modpost.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/xiaomi-touch-port'
DRIVER = ROOT / 'drivers/xiaomi-touch'
FIXTURES = ROOT / 'scripts/fixtures'


class XiaomiTouchChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-xiaomi-touch-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.source = (DRIVER / 'xiaomi_touch.c').read_text()
        cls.header = (DRIVER / 'xiaomi_touch.h').read_text()
        cls.executable = cls.compile_source(cls.source, 'bridge')

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    @classmethod
    def compile_source(cls, source, name):
        # Only include directives are replaced; every driver function and the
        # actual shared interface declarations are compiled, including teardown.
        strip = lambda text: re.sub(r'^#include[^\n]*\n', '', text, flags=re.M)
        translation = ((FIXTURES / 'xiaomi-touch-host.h').read_text() + '\n'
                       + strip(cls.header) + '\n' + strip(source) + '\n'
                       + (FIXTURES / 'xiaomi-touch-main.c').read_text())
        path = cls.tree / (name + '.c')
        path.write_text(translation)
        executable = cls.tree / name
        flags = os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()
        result = subprocess.run(
            ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
             '-Wno-unused-parameter', '-Wno-unused-function',
             '-Wno-unused-variable', '-pthread', *flags, str(path),
             '-o', str(executable)], text=True, capture_output=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return executable

    def run_case(self, case, executable=None):
        return subprocess.run([str(executable or self.executable), case],
                              cwd=self.tree, text=True, capture_output=True,
                              timeout=20)

    def test_preserved_source_identities(self):
        manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        self.assertEqual(manifest['repository'], 'Xiaomi-MT6833/kernel_xiaomi_evergo')
        self.assertEqual(manifest['revision'], 'b11b1d0b968ed95f2495e568b6c098bf92dcb18d')
        self.assertEqual(len(manifest['files']), 4)
        for entry in manifest['files']:
            with self.subTest(path=entry['path']):
                data = (EVIDENCE / entry['path']).read_bytes()
                self.assertEqual(len(data), entry['size'])
                self.assertEqual(hashlib.sha1(
                    f'blob {len(data)}\0'.encode() + data).hexdigest(), entry['blob'])

    def test_stock_userspace_constants_and_payload_preserved(self):
        stock = (EVIDENCE / 'stock/drivers/input/touchscreen/xiaomi/xiaomi_touch.h').read_text()
        for name in ('MODE_CMD', 'MODE_TYPE'):
            pattern = r'enum\s+' + name + r'\s*\{[^}]+\}'
            self.assertEqual(re.search(pattern, self.header)[0],
                             re.search(pattern, stock)[0])
        self.assertIn('#define VALUE_TYPE_SIZE 6', self.header)
        self.assertIn('.compat_ioctl = compat_ptr_ioctl', self.source)

    def test_actual_bridge_error_abi_lifetime_and_concurrency_paths(self):
        for case in ('commands', 'copy-fault', 'all-modes-callback', 'rejections',
                     'palm', 'open-remove', 'probe-failures', 'supplier-link',
                     'callback-unregister'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('PASS ' + case, result.stdout)

    def test_original_ioctl_reproduces_copy_and_callback_guard_failures(self):
        stock = (EVIDENCE / 'stock/drivers/input/touchscreen/xiaomi/xiaomi_touch.c').read_text()
        pattern = r'static long xiaomi_touch_dev_ioctl\(.*?^\}'
        original = re.search(pattern, stock, re.M | re.S)[0]
        control_source = re.sub(pattern, lambda _: original, self.source,
                                count=1, flags=re.M | re.S)
        control = self.compile_source(control_source, 'stock-ioctl-control')
        for case in ('copy-fault', 'all-modes-callback'):
            with self.subTest(case=case):
                result = self.run_case(case, control)
                self.assertNotEqual(result.returncode, 0,
                                    'Original ioctl unexpectedly satisfies the corrected contract')
                self.assertIn('assert', result.stderr.lower())


if __name__ == '__main__':
    unittest.main(verbosity=2)
