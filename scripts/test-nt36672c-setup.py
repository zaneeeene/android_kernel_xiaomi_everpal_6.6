#!/usr/bin/env python3
"""Compare actual stock/6.6 SPI registers and fault the port's real setup path."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / 'evidence/nt36672c-controller-api'


def function(source, name):
    match = re.search(r'^static (?:int|void) ' + name + r'\(.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class SetupChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-setup-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        port = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
        stock = (API / 'stock/drivers/spi/spi-mt65xx.c').read_text()
        ack = (API / 'ack/drivers/spi/spi-mt65xx.c').read_text()
        bsp = (API / 'bsp/kernel_device_modules-6.6/drivers/spi/spi-mt65xx.c').read_text()
        functions = [function(port, name) for name in ('nvt_spi_delay_from_cycles', 'nvt_setup_spi')]
        for kind, source, name in (('stock', stock, 'mtk_spi_prepare_transfer'),
                                   ('ack', ack, 'mtk_spi_set_hw_cs_timing'),
                                   ('bsp', bsp, 'mtk_spi_set_hw_cs_timing')):
            # Only disambiguate the function name, leaving its real body intact.
            functions.append(function(source, name).replace(name + '(', kind + '_' + name + '(', 1))
        identifiers = sorted(set(re.findall(r'\bSPI_(?:CFG|ADJUST_CFG)\w+', '\n'.join(functions))))
        constants = []
        for name in identifiers:
            match = re.search(r'^#define\s+' + name + r'\s+[^\n]+', stock, re.M)
            if not match:
                raise AssertionError('Missing stock register definition: ' + name)
            constants.append(match[0])
        fixture = (ROOT / 'scripts/fixtures/nt36672c-setup-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_CONSTANTS */', '\n'.join(constants))
        fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
        path = cls.tree / 'setup.c'; path.write_text(fixture)
        cls.binary = cls.tree / 'setup'
        result = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                 *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                                 str(path), '-o', str(cls.binary)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_pinned_controller_source_identities(self):
        for row in json.loads((API / 'sources.json').read_text()):
            kind = ('stock' if row['repository'].startswith('Xiaomi-') else
                    'ack' if row['repository'].startswith('aosp-') else 'bsp')
            raw = (API / kind / row['path']).read_bytes()
            self.assertEqual(len(raw), row['bytes'])
            self.assertEqual(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
                             row['git_blob'])

    def test_actual_register_counts_and_controller_ownership(self):
        result = subprocess.run([str(self.binary), 'timing'], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('16 actual-source timing/ownership cases passed', result.stdout)

    def test_clock_capability_quantization_and_setup_error_unwind(self):
        result = subprocess.run([str(self.binary), 'faults'], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
