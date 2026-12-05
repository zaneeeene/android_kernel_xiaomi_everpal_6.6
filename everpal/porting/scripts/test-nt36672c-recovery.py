#!/usr/bin/env python3
"""Run actual touchscreen ESD and firmware retry functions with service recorders."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


def function(source, name):
    match = re.search(r'^(?:static )?(?:int|void|int32_t) ' + name +
                      r'\([^;]*?\)\n\{.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function ' + name)
    return match[0]


class TouchRecoveryChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-touch-consumer-', dir=os.environ.get('TMPDIR'))
        tree = Path(cls.directory.name)
        controller = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
        firmware = (ROOT / 'drivers/nt36672c/nt36xxx_fw_update.c').read_text()
        source = '#if NVT_TOUCH_ESD_DISP_RECOVERY\n' + function(
            controller, 'nvt_request_display_recovery') + '\n#endif\n'
        source += '\n\n'.join(function(controller, name) for name in
                                ('nvt_esd_check_enable', 'nvt_esd_check_func'))
        source += '\n' + function(firmware, 'nvt_download_firmware_hw_crc')
        fixture = (ROOT / 'scripts/fixtures/nt36672c-recovery-host.c').read_text()
        cls.binaries = {}
        for enabled in (False, True):
            path = tree / ('enabled.c' if enabled else 'disabled.c')
            path.write_text(fixture.replace('/* DRIVER_FUNCTIONS */', source))
            binary = path.with_suffix('')
            result = subprocess.run([
                'cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', '-Wno-unused-function',
                '-DNVT_TOUCH_ESD_DISP_RECOVERY=' + str(int(enabled)),
                *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                str(path), '-o', str(binary)], capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[enabled] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        for enabled, binary in self.binaries.items():
            with self.subTest(case=case, display_recovery=enabled):
                result = subprocess.run([str(binary), case], capture_output=True,
                                        text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_disabled_checks_and_deadline_do_not_request_recovery(self):
        self.run_case('idle')

    def test_firmware_retries_precede_panel_matched_display_request(self):
        self.run_case('retry')

    def test_unavailable_provider_keeps_esd_enabled_and_retries(self):
        self.run_case('unavailable')

    def test_firmware_failure_keeps_original_error_and_checks_crc(self):
        self.run_case('firmware')


if __name__ == '__main__':
    unittest.main(verbosity=2)
