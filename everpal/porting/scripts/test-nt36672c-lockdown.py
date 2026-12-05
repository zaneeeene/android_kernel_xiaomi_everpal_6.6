#!/usr/bin/env python3
"""Check the real boot-metadata parser, module OF fallback and proc formatter."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
PORT = ROOT / 'drivers/nt36672c/nt36xxx_mp_ctrlram.c'
STOCK = ROOT / 'evidence/nt36672c-spi-port/stock/drivers/input/touchscreen/NT36672C/nt36xxx_mp_ctrlram.c'


def function(source, name):
    match = re.search(r'^static (?:int32_t|void|int(?: __init)?)\s+' + name
                      + r'\(.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class LockdownChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-lockdown-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        cls.binaries = {}
        for original, module in ((False, False), (False, True), (True, False)):
            source = (STOCK if original else PORT).read_text()
            declarations = [re.search(r'^static char [^;]*\blockdown_infor[^;]*;', source, re.M)[0]]
            functions = []
            if not original:
                declarations.insert(0, re.search(r'^#define NVT_LOCKDOWN_HEX_LEN\s+\d+', source, re.M)[0])
                declarations += [re.search(r'^static bool ' + name + r';', source, re.M)[0]
                                 for name in ('lockdown_info_present', 'lockdown_info_valid')]
                functions += [function(source, 'nvt_parse_lockdown_info'),
                              function(source, 'nvt_lockdown_info_init')]
            # Retain the real module guard around the built-in setup hook.
            setup = function(source, 'lockdowninfo_setup')
            functions += ['#ifndef MODULE\n' + setup + '\n'
                          '__setup("androidboot.lcm_tp_lockdowninfo=", lockdowninfo_setup);\n#endif',
                          function(source, 'c_show_lockdown_info')]
            fixture = (ROOT / 'scripts/fixtures/nt36672c-lockdown-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_DECLARATIONS */', '\n'.join(declarations))
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
            name = 'stock' if original else ('module' if module else 'builtin')
            path = cls.tree / (name + '.c'); path.write_text(fixture)
            binary = cls.tree / name
            args = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-parameter', '-Wno-unused-function']
            if original:
                args.append('-DORIGINAL')
            if module:
                args.append('-DMODULE')
            args += os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()
            result = subprocess.run([*args, str(path), '-o', str(binary)],
                                    capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[name] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case, binary):
        return subprocess.run([str(self.binaries[binary]), case], cwd=self.tree,
                              capture_output=True, text=True, timeout=15)

    def test_builtin_and_module_values_bounds_and_output(self):
        for binary in ('builtin', 'module'):
            for case in ('valid', 'short', 'long', 'hex', 'missing'):
                with self.subTest(binary=binary, case=case):
                    result = self.run_case(case, binary)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_module_of_errors_token_boundaries_duplicates_and_references(self):
        for case in ('of-missing', 'of-error', 'of-malformed', 'prefix', 'duplicate'):
            with self.subTest(case=case):
                result = self.run_case(case, 'module')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_builtin_value_outlives_setup_input(self):
        result = self.run_case('lifetime', 'builtin')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_source_reproduces_bounds_validation_and_lifetime_failures(self):
        for case in ('short', 'long', 'hex', 'lifetime'):
            with self.subTest(case=case):
                result = self.run_case(case, 'stock')
                self.assertNotEqual(result.returncode, 0, 'Stock unexpectedly passes ' + case)
                self.assertRegex(result.stderr.lower(), r'assert|addresssanitizer')


if __name__ == '__main__':
    unittest.main(verbosity=2)
