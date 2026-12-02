#!/usr/bin/env python3
"""Fault the real DT GPIO parsing and request/unwind paths, including GPIO zero."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class GpioChecks(unittest.TestCase):
    def test_required_gpio_errors_and_request_ownership(self):
        source = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
        bodies = []
        for name in ('nvt_parse_dt', 'nvt_gpio_config', 'nvt_gpio_deconfig'):
            match = re.search(r'^static (?:int32_t|int|void) ' + name +
                              r'\([^;]*?\)\n\{.*?^\}', source, re.M | re.S)
            self.assertIsNotNone(match, name)
            bodies.append(match[0])
        fixture = (ROOT / 'scripts/fixtures/nt36672c-gpio-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(bodies))
        with tempfile.TemporaryDirectory(prefix='everpal-nt36672c-gpio-',
                                         dir=os.environ.get('TMPDIR')) as directory:
            path = Path(directory) / 'gpio.c'
            path.write_text(fixture)
            for reset in (0, 1):
                with self.subTest(hardware_reset=reset):
                    binary = path.with_suffix('')
                    built = subprocess.run([
                        'cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        '-DNVT_TOUCH_SUPPORT_HW_RST=' + str(reset),
                        *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                        str(path), '-o', str(binary)], capture_output=True, text=True)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    result = subprocess.run([str(binary)], capture_output=True,
                                            text=True, timeout=15)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
