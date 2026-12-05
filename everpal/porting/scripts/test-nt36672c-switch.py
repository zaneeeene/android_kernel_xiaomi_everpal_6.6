#!/usr/bin/env python3
"""Execute the actual switch callbacks and transport helpers with host faults."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / 'evidence/nt36672c-spi-port/stock/drivers/input/touchscreen/NT36672C'
SWITCHES = ('pf', 'sensitivity', 'er_range', 'edge_reject')


def function(source, name):
    match = re.search(r'^(?:static )?(?:int32_t|ssize_t) ' + name
                      + r'\(.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class SwitchChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-switch-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.binaries = {}
        for original in (False, True):
            folder = STOCK if original else ROOT / 'drivers/nt36672c'
            source = (folder / 'nt36xxx_ext_proc.c').read_text()
            functions = []
            if not original:
                functions += [function(source, 'nvt_switch_proc_' + op)
                              for op in ('read', 'write')]
            # Definitions must precede callbacks taking their addresses.
            functions = [function(source, 'nvt_' + op + '_' + name + '_switch')
                         for name in SWITCHES for op in ('get', 'set')] + functions
            functions += [function(source, 'nvt_' + name + '_switch_proc_' + op)
                          for name in SWITCHES for op in ('read', 'write')]
            fixture = (ROOT / 'scripts/fixtures/nt36672c-switch-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
            path = cls.tree / ('stock.c' if original else 'port.c')
            path.write_text(fixture)
            binary = path.with_suffix('')
            args = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-parameter', '-Wno-unused-function']
            if original:
                # Only the unmodified negative control has these known defects.
                args += ['-DORIGINAL', '-Wno-uninitialized', '-Wno-sometimes-uninitialized']
            args += os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()
            result = subprocess.run([*args, str(path), '-o', str(binary)],
                                    capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[original] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case, original=False):
        return subprocess.run([str(self.binaries[original]), case], cwd=self.tree,
                              capture_output=True, text=True, timeout=15)

    def test_reads_are_bounded_and_offsets_are_independent(self):
        for case in ('read-short', 'read-eof', 'read-independent', 'read-faults'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_writes_preserve_commands_ranges_and_report_faults(self):
        for case in ('write-valid', 'write-invalid', 'write-lock', 'write-errors'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_source_reproduces_the_repaired_defects(self):
        for case in ('read-short', 'read-independent', 'read-faults',
                     'write-lock', 'write-errors'):
            with self.subTest(case=case):
                result = self.run_case(case, original=True)
                self.assertNotEqual(result.returncode, 0, 'Stock unexpectedly passes ' + case)
                self.assertRegex(result.stderr.lower(), r'assert|addresssanitizer')


if __name__ == '__main__':
    unittest.main(verbosity=2)
