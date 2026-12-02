#!/usr/bin/env python3
"""Exercise the real patched MTK request, worker, IRQ and teardown paths."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
BASE = Path('kernel_device_modules-6.6/drivers/gpu/drm/mediatek/mediatek_v2')
EVIDENCE = ROOT / 'evidence/nt36672c-esd-api'


def function(source, name):
    match = re.search(r'^(?:static )?(?:inline )?(?:int|void|bool|long) ' + name +
                      r'\([^;]*?\)\n\{.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError('Missing actual function ' + name)
    return match[0]


class RecoveryChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-touch-recovery-', dir=os.environ.get('TMPDIR'))
        cls.tree = Path(cls.directory.name)
        shutil.copytree(EVIDENCE / BASE, cls.tree / BASE)
        for patch in ('bsp-panel-esd-request.patch', 'bsp-panel-recovery-state.patch'):
            result = subprocess.run(['git', 'apply', '--whitespace=error',
                                     str(ROOT / 'patches' / patch)],
                                    cwd=cls.tree, capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
        provider = (cls.tree / BASE / 'mtk_disp_recovery.c').read_text()
        crtc = (cls.tree / BASE / 'mtk_drm_crtc.c').read_text()
        header = (cls.tree / BASE / 'mtk_disp_recovery.h').read_text()
        context = header
        names = ['mtk_disp_request_esd_recovery', 'mtk_disp_panel_recovery_state',
                 'mtk_disp_take_touch_recovery',
                 '_set_state', '_lcm_need_esd_check', 'mtk_drm_request_eint',
                 'mtk_drm_esd_testing_process', 'mtk_esd_timer_do', 'init_esd_timer',
                 'mtk_drm_esd_check_worker_kthread', 'mtk_disp_esd_check_switch',
                 'mtk_disp_esd_chk_deinit', 'mtk_disp_esd_chk_init',
                 'mtk_disp_chk_recover_deinit']
        functions = '\n\n'.join([function(provider, name) for name in names] +
                                [function(crtc, 'mtk_drm_crtc_destroy')])
        cls.binaries = {}
        for control in (False, True):
            source = functions
            if control:
                source = source.replace('mtk_disp_take_touch_recovery(esd_ctx, crtc) ?\n\t\t\t\t-EIO : ', '')
            fixture = (ROOT / 'scripts/fixtures/bsp-touch-recovery-host.c').read_text()
            fixture = fixture.replace('/* DRIVER_CONTEXT */', context)
            fixture = fixture.replace('/* DRIVER_FUNCTIONS */', source)
            path = cls.tree / ('control.c' if control else 'port.c')
            path.write_text(fixture)
            binary = path.with_suffix('')
            result = subprocess.run([
                'cc', '-std=gnu11', '-pthread', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', '-Wno-unused-function',
                *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                str(path), '-o', str(binary)], capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[control] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        result = subprocess.run([str(self.binaries[False]), case], capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_all_original_provider_and_crtc_source_identities(self):
        for row in json.loads((EVIDENCE / 'sources.json').read_text()):
            raw = (EVIDENCE / row['path']).read_bytes()
            self.assertEqual(len(raw), row['bytes'])
            self.assertEqual(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
                             row['git_blob'])

    def test_exact_panel_matching_availability_duplicate_contexts_and_coalescing(self):
        self.run_case('requests')

    def test_pending_requests_survive_suspend_and_reach_the_real_recovery_dispatch(self):
        self.run_case('dispatch')

    def test_allocation_irq_pinctrl_thread_failures_and_lcm_mode_ownership(self):
        self.run_case('faults')

    def test_worker_stop_during_sleep_wait_and_disabled_check(self):
        self.run_case('worker')

    def test_actual_crtc_destroy_unpublishes_and_drains_before_cleanup(self):
        self.run_case('destroy')

    def test_panel_dead_state_survives_failed_rechecks_and_is_visible_in_panel_callback(self):
        self.run_case('panel-state')

    def test_requests_racing_repeated_context_removal_never_touch_freed_state(self):
        self.run_case('race')

    def test_control_without_touch_dispatch_cannot_claim_recovery(self):
        result = subprocess.run([str(self.binaries[True]), 'dispatch'], capture_output=True,
                                text=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('assert', result.stderr.lower())


if __name__ == '__main__':
    unittest.main(verbosity=2)
