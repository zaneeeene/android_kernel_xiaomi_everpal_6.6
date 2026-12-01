#!/usr/bin/env python3
"""Check actual diagnostic file functions; mocks are never kernel sources."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
PORT = ROOT / 'drivers/nt36672c'
STOCK = ROOT / 'evidence/nt36672c-spi-port/stock/drivers/input/touchscreen/NT36672C'


def function(source, name):
    match = re.search(r'^(?:static (?:inline )?)?(?:int32_t|int) ' + name
                      + r'\(.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual source function: ' + name)
    return match[0]


class DiagnosticChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-io-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.binaries = {}
        for original, keys in ((False, 0), (False, 3), (True, 0)):
            source = STOCK if original else PORT
            functions = []
            if not original:
                functions.append(function((PORT / 'nt36xxx_io.h').read_text(), 'nvt_write_all'))
            functions.append(function((source / 'nt36xxx_mp_ctrlram.c').read_text(),
                                      'nvt_save_rawdata_to_csv'))
            if not original:
                functions.append('loff_t file_offset = 0;')
                functions.append(function((source / 'nt36xxx_fw_update.c').read_text(),
                                          'nvt_read_ram_and_save_file'))
            header = (PORT / 'nt36xxx.h').read_text()
            constants = [re.search(r'^#define ' + macro + r'\b[^\n]+', header, re.M)[0]
                         for macro in ('DUMMY_BYTES', 'NVT_READ_LEN')]
            fixture = (ROOT / 'scripts/fixtures/nt36672c-io-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_CONSTANTS */', '\n'.join(constants))
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
            name = ('stock' if original else 'port') + '-' + str(keys)
            path = cls.tree / (name + '.c')
            path.write_text(fixture)
            binary = cls.tree / name
            args = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-function', '-Wno-unused-variable',
                    '-DTOUCH_KEY_NUM=' + str(keys)]
            if original:
                args.append('-DORIGINAL')
            args += os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()
            result = subprocess.run([*args, str(path), '-o', str(binary)],
                                    capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[original, keys] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, name, original=False, keys=0):
        return subprocess.run([str(self.binaries[original, keys]), name],
                              cwd=self.tree, capture_output=True, text=True, timeout=20)

    def test_csv_format_extremes_append_bounds_and_faults(self):
        for keys in (0, 3):
            for name in ('format', 'range-append', 'large-matrix', 'short-write',
                         'write-errors', 'resource-errors', 'invalid', 'truncate'):
                with self.subTest(keys=keys, case=name):
                    result = self.run_case(name, keys=keys)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('PASS ' + name, result.stdout)

    def test_enabled_dump_io_and_transport_errors(self):
        for name in ('dump', 'dump-errors', 'dump-bounds'):
            with self.subTest(case=name):
                result = self.run_case(name)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_csv_format_control_and_reproduced_defects(self):
        result = self.run_case('format', original=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in ('range-append', 'large-matrix', 'short-write'):
            with self.subTest(case=name):
                result = self.run_case(name, original=True)
                self.assertNotEqual(result.returncode, 0, 'Stock unexpectedly satisfies ' + name)
                self.assertRegex(result.stderr.lower(), r'assert|addresssanitizer')

    def test_proc_callbacks_endpoints_and_modes_are_preserved(self):
        count = 0
        fields = {'open': 'proc_open', 'read': 'proc_read', 'write': 'proc_write',
                  'llseek': 'proc_lseek', 'release': 'proc_release'}
        for name in ('nt36xxx.c', 'nt36xxx_ext_proc.c', 'nt36xxx_mp_ctrlram.c'):
            old = (STOCK / name).read_text()
            new = (PORT / name).read_text()
            tables = re.findall(r'static const struct file_operations (\w+) = \{(.*?)\};',
                                old, re.S)
            for table, body in tables:
                replacement = re.search(r'static const struct proc_ops ' + table
                                        + r' = \{(.*?)\};', new, re.S)
                self.assertIsNotNone(replacement, table)
                expected = {fields[key]: value.strip() for key, value in
                            re.findall(r'\.(\w+)\s*=\s*([^,]+),', body) if key != 'owner'}
                actual = dict(re.findall(r'\.(\w+)\s*=\s*([^,]+),', replacement[1]))
                self.assertEqual(actual, expected, table)
                count += 1
            calls = r'proc_create\(.*?\);'
            self.assertEqual(re.findall(calls, new, re.S), re.findall(calls, old, re.S))
        self.assertEqual(count, 15)


if __name__ == '__main__':
    unittest.main(verbosity=2)
