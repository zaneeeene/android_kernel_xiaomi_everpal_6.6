#!/usr/bin/env python3
"""Exercise actual stock/patched SPI transport with guarded mock SPI services.

The correction is a prerequisite for the SPI port, not an integrated 6.6 touch
driver. Full driver compilation, firmware/procfs lifetime and hardware remain
separate requirements. Kernel-service mocks stay exclusively in host fixtures.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/nt36672c-spi-port'
SOURCE = Path('drivers/input/touchscreen/NT36672C/nt36xxx.c')
HEADER = EVIDENCE / 'stock/include/touch/nova36672c/nt36xxx.h'
PATCH = ROOT / 'patches/stock-nt36672c-spi-bounds.patch'


class SpiChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-spi-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        path = cls.tree / SOURCE
        path.parent.mkdir(parents=True)
        shutil.copyfile(EVIDENCE / 'stock' / SOURCE, path)
        for flags in (['--check'], []):
            result = subprocess.run(['git', 'apply', *flags, str(PATCH)], cwd=cls.tree,
                                    text=True, capture_output=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
        cls.patched = path.read_text()
        cls.original = (EVIDENCE / 'stock' / SOURCE).read_text()
        cls.fixed_binary = cls.compile_source(cls.patched, 'patched')
        cls.original_binary = cls.compile_source(cls.original, 'stock-control')

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    @classmethod
    def compile_source(cls, source, name):
        header = HEADER.read_text()
        constants = []
        for macro in ('SPI_WRITE_MASK', 'SPI_READ_MASK', 'DUMMY_BYTES',
                      'NVT_TRANSFER_LEN', 'NVT_READ_LEN', 'NVT_XBUF_LEN'):
            constants.append(re.search(r'^#define ' + macro + r'\b[^\n]+', header, re.M)[0])
        constants.append(re.search(r'typedef enum\s*\{[^}]*\}\s*NVT_SPI_RW;', header)[0])
        functions = []
        for function in ('nvt_spi_check_transfer', 'spi_read_write',
                         'CTP_SPI_READ', 'CTP_SPI_WRITE'):
            match = re.search(r'^(?:static (?:inline )?)?int32_t ' + function
                              + r'\(.*?^\}', source, re.M | re.S)
            if match:
                functions.append(match[0])
            elif function != 'nvt_spi_check_transfer':
                raise AssertionError('Missing actual transport function: ' + function)
        fixture = (ROOT / 'scripts/fixtures/nt36672c-spi-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_CONSTANTS */', '\n'.join(constants))
        fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
        path = cls.tree / (name + '.c')
        path.write_text(fixture)
        executable = cls.tree / name
        flags = os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()
        result = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                 *flags, str(path), '-o', str(executable)],
                                text=True, capture_output=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return executable

    def run_case(self, case, original=False):
        executable = self.original_binary if original else self.fixed_binary
        return subprocess.run([str(executable), case], cwd=self.tree,
                              text=True, capture_output=True, timeout=20)

    def test_preserved_source_identities_and_buffer_allocations(self):
        manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        self.assertEqual(manifest['repository'], 'Xiaomi-MT6833/kernel_xiaomi_evergo')
        self.assertEqual(manifest['revision'], 'b11b1d0b968ed95f2495e568b6c098bf92dcb18d')
        self.assertEqual(len(manifest['files']), 11)
        for entry in manifest['files']:
            with self.subTest(path=entry['path']):
                data = (EVIDENCE / entry['path']).read_bytes()
                self.assertEqual(len(data), entry['size'])
                self.assertEqual(hashlib.sha1(
                    f'blob {len(data)}\0'.encode() + data).hexdigest(), entry['blob'])
        for buffer, length in (('xbuf', 'NVT_XBUF_LEN'), ('rbuf', 'NVT_READ_LEN')):
            self.assertRegex(self.original, rf'ts->{buffer}\s*=\s*\(uint8_t \*\)'
                             rf'kzalloc\({length}, GFP_KERNEL\)')

    def test_actual_transport_bounds_dummy_bytes_and_error_paths(self):
        for case in ('valid-sizes', 'zero', 'read-overflow', 'write-overflow',
                     'null-input', 'retry-and-failure', 'short-read', 'short-write'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('PASS ' + case, result.stdout)

    def test_original_source_reproduces_overflow_and_short_transfer_defects(self):
        for case in ('read-overflow', 'write-overflow', 'short-read', 'short-write'):
            with self.subTest(case=case):
                result = self.run_case(case, original=True)
                self.assertNotEqual(result.returncode, 0,
                                    'Stock source unexpectedly meets the corrected contract')
                self.assertIn('assert', result.stderr.lower())


if __name__ == '__main__':
    unittest.main(verbosity=2)
