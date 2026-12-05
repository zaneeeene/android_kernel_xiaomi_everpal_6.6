#!/usr/bin/env python3
"""Execute the real MTK dispatch/ownership code with a host blocking chain."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
PROVIDER = ROOT / 'evidence/nt36672c-controller-api/bsp/kernel_device_modules-6.6/drivers/gpu/drm/mediatek/mediatek_v2'


def function(source, name):
    match = re.search(r'^(?:static )?(?:int|void) ' + name + r'\([^;]*?\)\n\{.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class DisplayChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nt36672c-display-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        client = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
        provider = (PROVIDER / 'mtk_disp_notify.c').read_text()
        header = (PROVIDER / 'mtk_disp_notify.h').read_text()
        constants = re.findall(r'^#define MTK_DISP_[^\n]+', header, re.M)
        constants.append(re.search(r'enum \{.*?\};', header, re.S)[0])
        functions = [function(provider, name) for name in
                     ('mtk_disp_notifier_register', 'mtk_disp_notifier_unregister', 'mtk_disp_notifier_call_chain')]
        functions += [function(client, name) for name in
                      ('nvt_mtk_display_register', 'nvt_mtk_display_unregister', 'nvt_mtk_display_callback')]
        fixture = (ROOT / 'scripts/fixtures/nt36672c-display-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_CONSTANTS */', '\n'.join(constants))
        fixture = fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(functions))
        path = cls.tree / 'display.c'; path.write_text(fixture)
        cls.binary = cls.tree / 'display'
        result = subprocess.run(['cc', '-std=c11', '-pthread', '-Wall', '-Wextra', '-Werror',
                                 *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                                 str(path), '-o', str(cls.binary)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_bsp_header_matches_the_pinned_real_provider(self):
        self.assertEqual((ROOT / 'drivers/nt36672c/mtk_disp_notify.h').read_bytes(),
                         (PROVIDER / 'mtk_disp_notify.h').read_bytes())

    def test_event_order_payload_filtering_and_duplicate_notifications(self):
        self.run_case('events')

    def test_registration_errors_dispatch_errors_and_owned_cleanup(self):
        self.run_case('errors')

    def test_unregister_waits_for_the_active_callback(self):
        self.run_case('drain')


if __name__ == '__main__':
    unittest.main(verbosity=2)
