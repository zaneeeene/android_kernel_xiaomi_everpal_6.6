#!/usr/bin/env python3
"""Execute the complete hardware-info source with host service recorders."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class HardwareInfoChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-hardware-info-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        source = (ROOT / 'drivers/hardware-info/hardware_info.c').read_text()
        source = re.sub(r'^#include[^\n]*', '', source, flags=re.M)
        header = (ROOT / 'drivers/hardware-info/hardware_info.h').read_text()
        fixture = (ROOT / 'scripts/fixtures/hardware-info-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_ABI */', header)
        fixture = fixture.replace('/* DRIVER_SOURCE */', source)
        stock = (ROOT / 'evidence/nt36672c-spi-port/stock/drivers/misc/hardware_info.c').read_text()
        contract = []
        for match in re.finditer(r'case (HARDWARE_\w+_GET):(.*?)(?=\n\s*case |\n\s*default:)',
                                 stock, re.S):
            item = re.search(r'hardwareinfo_num\s*=\s*(HARDWARE_\w+)', match[2])
            if item:
                contract.append('{ ' + match[1] + ', ' + item[1] + ' }')
        if len(contract) != 38:
            raise AssertionError('Unexpected original GET contract size: ' + str(len(contract)))
        fixture = fixture.replace('/* STOCK_GET_CONTRACT */', ',\n'.join(contract))
        path = cls.tree / 'hardware-info.c'
        path.write_text(fixture)
        cls.binaries = {}
        for module in (False, True):
            binary = cls.tree / ('module' if module else 'builtin')
            command = ['cc', '-std=c11', '-pthread', '-Wall', '-Wextra', '-Werror',
                       '-Wno-unused-parameter', '-Wno-unused-function',
                       '-DCONFIG_COMPAT=1', *(['-DMODULE=1'] if module else []),
                       *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                       str(path), '-o', str(binary)]
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[module] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        for module, binary in self.binaries.items():
            with self.subTest(case=case, module=module):
                result = subprocess.run([str(binary), case], capture_output=True,
                                        text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_userspace_abi_header_is_byte_identical(self):
        path = ROOT / 'drivers/hardware-info/hardware_info.h'
        original = ROOT / 'evidence/nt36672c-spi-port/stock/include/linux/hardware_info.h'
        self.assertEqual(path.read_bytes(), original.read_bytes())
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
                         'b4ed56a7ab862c0bf28efd9d8308e5215ca956df')

    def test_all_stock_get_commands_and_bounded_publication(self):
        self.run_case('publication')

    def test_fixed_size_set_copies_and_userspace_faults(self):
        self.run_case('ioctl')

    def test_bounded_boot_tokens_and_real_node_reference_cleanup(self):
        self.run_case('boot')

    def test_all_sysfs_labels_values_and_full_page_bounds(self):
        self.run_case('sysfs')

    def test_registration_unwind_and_device_attribute_ownership(self):
        self.run_case('lifetime')

    def test_readers_never_observe_torn_published_values(self):
        self.run_case('concurrency')


if __name__ == '__main__':
    unittest.main(verbosity=2)
