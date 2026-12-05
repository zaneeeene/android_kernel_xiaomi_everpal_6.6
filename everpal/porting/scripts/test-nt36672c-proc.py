#!/usr/bin/env python3
"""Fault every actual proc-registration/allocation stage with host-only services."""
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
    return re.search(r'^(?:static )?(?:int32_t|int|void) ' + name
                     + r'\([^;]*?\)\n\{.*?^\}', source, re.M | re.S)[0]


class ProcChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-proc-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.binaries = {}
        for original in (False, True):
            root = STOCK if original else PORT
            ext = (root / 'nt36xxx_ext_proc.c').read_text()
            mp = (root / 'nt36xxx_mp_ctrlram.c').read_text()
            declarations = []
            pointers = []
            for source in (ext, mp):
                declarations += re.findall(r'^#define (?:NVT_\w+|MI_RAW|WT_PROC_\w+)\s+"[^"\n]*"', source, re.M)
                for match in re.finditer(r'^(?:static )?(?:struct proc_dir_entry|uint8_t|int32_t)\s*\*\s*(\w+)[^;]*;', source, re.M):
                    declarations.append(match[0])
                    pointers.append(match[1])
                for name in re.findall(r'static const struct (?:file_operations|proc_ops) (\w+)', source):
                    declarations.append('static const struct proc_ops ' + name + ' = {0};')
            header = (PORT / 'nt36xxx_mp_ctrlram.h').read_text()
            for macro in ('X_Y_DIMENSION_MAX', 'PEN_X_Y_DIMENSION_MAX'):
                declarations.append(re.search(r'^#define ' + macro + r'\b[^\n]+', header, re.M)[0])
            declarations.append(re.search(r'^static uint32_t IC_KEY_CFG_SIZE[^;]*;', header, re.M)[0])
            functions = [function(mp, name) for name in ('nvt_mp_buffer_init', 'nvt_mp_buffer_deinit')]
            if not original:
                # Metadata ingestion has a separate actual-source fault suite.
                functions.insert(0, 'static unsigned int metadata_reads;\n'
                                 'static void nvt_lockdown_info_init(void) { metadata_reads++; }')
            for source, names in ((ext, ('nvt_extra_proc_init', 'nvt_extra_proc_deinit')),
                                  (mp, ('nvt_mp_proc_init', 'nvt_mp_proc_deinit'))):
                functions += [function(source, name) for name in names]
            functions.insert(0, 'void nvt_extra_proc_deinit(void);\nvoid nvt_mp_proc_deinit(void);')
            fixture = (ROOT / 'scripts/fixtures/nt36672c-proc-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_DECLARATIONS */', '\n'.join(declarations))
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
            fixture = fixture.replace('/* DRIVER_CLEARED_ASSERTIONS */',
                                      '\n'.join('assert(!' + name + ');' for name in pointers))
            name = 'stock' if original else 'port'
            path = cls.tree / (name + '.c')
            path.write_text(fixture)
            binary = cls.tree / name
            result = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                     '-Wno-unused-function', '-Wno-unused-const-variable',
                                     *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                                     str(path), '-o', str(binary)], capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[original] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case, pen, original=False):
        return subprocess.run([str(self.binaries[original]), case, str(pen)],
                              capture_output=True, text=True, timeout=20)

    def test_extra_proc_registration_cleanup_and_each_failure(self):
        for pen in (0, 1):
            for case in ('ext-success', 'ext-failures'):
                with self.subTest(pen=pen, case=case):
                    result = self.run_case(case, pen)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_manufacturing_publication_cleanup_and_every_allocation_failure(self):
        for pen in (0, 1):
            for case in ('mp-success', 'mp-allocation-failures', 'mp-proc-failures'):
                with self.subTest(pen=pen, case=case):
                    result = self.run_case(case, pen)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_source_reproduces_publication_and_cleanup_failures(self):
        for case in ('ext-success', 'ext-failures', 'mp-success'):
            with self.subTest(case=case):
                result = self.run_case(case, 1, original=True)
                self.assertNotEqual(result.returncode, 0, 'Stock unexpectedly meets ' + case)
                self.assertIn('assert', result.stderr.lower())


if __name__ == '__main__':
    unittest.main(verbosity=2)
