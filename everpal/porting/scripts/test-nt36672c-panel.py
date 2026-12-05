#!/usr/bin/env python3
"""Run the actual legacy panel parser and OF-panel lookup with bounded fixtures."""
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
    match = re.search(r'^static (?:void|int) ' + name + r'\(.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class PanelChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-panel-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.binaries = {}
        for original in (False, True):
            folder = STOCK if original else PORT
            source = (folder / 'nt36xxx.c').read_text()
            # The panel-data layout is unchanged by this port.
            header = (PORT / 'nt36xxx.h').read_text()
            definitions = [re.search(r'^struct tag_videolfb_nova \{.*?^\};', source, re.M | re.S)[0],
                           re.search(r'^struct panel_data\{.*?^\};', header, re.M | re.S)[0]]
            for name in ('parnel1', 'parnel2', 'parnel_unkonw'):
                definitions.append(re.search(r'^struct panel_data ' + name
                                             + r' = \{.*?^\};', source, re.M | re.S)[0])
            abi = (PORT / 'hardware_info.h').read_text()
            definitions += [abi, 'struct panel_data parnel;',
                            'static char Tp_name[HARDWARE_MAX_ITEM_LONGTH];']
            functions = [function(source, name) for name in
                         ('mtk_drm_lcm_info_get', 'nvt_ts_check_dt')]
            fixture = (ROOT / 'scripts/fixtures/nt36672c-panel-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_DEFINITIONS */', '\n'.join(definitions))
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
            path = cls.tree / ('stock.c' if original else 'port.c')
            path.write_text(fixture)
            binary = path.with_suffix('')
            args = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-parameter', '-Wno-unused-function']
            if original:
                args.append('-DORIGINAL')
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

    def test_both_panel_and_firmware_selections_are_preserved(self):
        result = self.run_case('valid')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_malformed_and_unknown_properties_fail_without_stale_selection(self):
        for case in ('missing', 'truncated', 'negative-size', 'no-terminator',
                     'oversize', 'unknown-after-valid', 'node-balance'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_panel_provider_errors_defer_and_release_node_references(self):
        for case in ('dt-absent', 'dt-missing-node', 'dt-defer', 'dt-valid'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_hardware_info_publication_errors_abort_without_node_or_panel_leaks(self):
        for case in ('publication-clear-error', 'publication-value-error'):
            with self.subTest(case=case):
                result = self.run_case(case)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_source_reproduces_parser_and_lookup_defects(self):
        for case in ('truncated', 'no-terminator', 'oversize',
                     'unknown-after-valid', 'node-balance', 'dt-absent'):
            with self.subTest(case=case):
                result = self.run_case(case, original=True)
                self.assertNotEqual(result.returncode, 0, 'Stock unexpectedly passes ' + case)
                self.assertRegex(result.stderr.lower(), r'assert|addresssanitizer')


if __name__ == '__main__':
    unittest.main(verbosity=2)
