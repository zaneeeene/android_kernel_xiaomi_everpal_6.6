#!/usr/bin/env python3
"""Execute panel-facing Novatek recovery helpers, faults and removal drain."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()


def function(name):
    match = re.search(r'(?m)^(?:static )?(?:int|void|bool) ' + re.escape(name) +
                      r'\([^;]*?\)\n\{.*?^\}', SOURCE, re.S)
    if not match:
        raise AssertionError('Missing panel helper ' + name)
    return match[0]


class PanelApiChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-nvt-panel-api-', dir=os.environ.get('TMPDIR'))
        tree = Path(cls.directory.name)
        names = ('nvt_set_gesture_wakeup_requested', 'nvt_touch_gesture_wakeup_enabled',
                 'nvt_panel_reset_locked', 'nvt_panel_bootloader_reset',
                 'nvt_panel_vdd_recover_locked', 'nvt_panel_vdd_recover',
                 'nvt_panel_gesture_enabled', 'nvt_unpublish_panel')
        fixture = (ROOT / 'scripts/fixtures/nt36672c-panel-api-host.c').read_text()
        path = tree / 'panel-api.c'
        path.write_text(fixture.replace('/* DRIVER_FUNCTIONS */', '\n\n'.join(map(function, names))))
        cls.binary = tree / 'panel-api'
        result = subprocess.run([
            'cc', '-std=c11', '-pthread', '-Wall', '-Wextra', '-Werror',
            *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
            str(path), '-o', str(cls.binary),
        ], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_absent_wrong_panel_and_gesture_queries(self):
        self.run_case('availability')

    def test_stock_reset_and_vdd_commands_preserve_exact_order(self):
        self.run_case('sequence')

    def test_every_spi_failure_stops_recovery_restores_page_and_keeps_first_error(self):
        self.run_case('faults')

    def test_unpublish_waits_for_inflight_recovery_and_rejects_late_calls(self):
        self.run_case('race')

    def test_probe_claim_and_remove_shutdown_publication_order(self):
        probe = SOURCE[SOURCE.index('static int32_t nvt_ts_probe('):SOURCE.index('static void nvt_ts_remove(')]
        self.assertLess(probe.index('nvt_controller_claimed = true'), probe.index('mtk_drm_lcm_info_get()'))
        self.assertLess(probe.index('nvt_controller_claimed = true'), probe.index('kzalloc(sizeof(struct nvt_ts_data)'))
        self.assertLess(probe.index('nvt_panel_provider = ts'), probe.index('\n\treturn 0;'))
        self.assertIn('err_release_controller:', probe)
        for start, end in (('static void nvt_ts_remove(', 'static void nvt_ts_shutdown('),
                           ('static void nvt_ts_shutdown(', 'static int32_t nvt_ts_suspend(')):
            source = SOURCE[SOURCE.index(start):SOURCE.index(end)]
            self.assertLess(source.index('nvt_unpublish_panel(ts)'), source.index('nvt_mtk_display_unregister(ts)'))
            if 'kfree(ts)' in source:
                self.assertLess(source.index('nvt_unpublish_panel(ts)'), source.index('kfree(ts)'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
