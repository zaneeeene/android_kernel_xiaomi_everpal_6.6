#!/usr/bin/env python3
"""Execute actual K16A power, DCS, mode and extension callbacks for both panels."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = (ROOT / 'drivers/k16a/panel-k16a-common.h').read_text()


def function(name):
    pattern = r'(?m)^static (?:inline )?[^;\n]+\b' + re.escape(name) + r'\([^;]*?\)\n\{.*?^\}'
    match = re.search(pattern, SOURCE, re.S)
    if not match:
        raise AssertionError('Missing actual panel function: ' + name)
    return match[0]


class PanelPortChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-k16a-port-', dir=os.environ.get('TMPDIR'))
        tree = Path(cls.directory.name)
        declarations = SOURCE[SOURCE.index('struct k16a {'):SOURCE.index('static inline struct k16a *')]
        modes = SOURCE[SOURCE.index('#define K16A_MODE('):SOURCE.index('static int k16a_get_modes(')]
        names = ('to_k16a', 'k16a_write', 'k16a_recovery_state', 'k16a_init_commands',
                 'k16a_bias_off', 'k16a_power_off', 'k16a_prepare', 'k16a_unprepare',
                 'k16a_disable', 'k16a_enable', 'k16a_get_modes', 'k16a_mode_index',
                 'k16a_ext_param_set', 'k16a_ext_param_get', 'k16a_reset',
                 'k16a_ata_check', 'k16a_set_backlight')
        code = declarations + '\n' + modes + '\n' + '\n\n'.join(map(function, names))
        macro = SOURCE[SOURCE.index('#define k16a_write_seq('):SOURCE.index('static int k16a_recovery_state(')]
        code = macro + '\n' + code
        fixture = (ROOT / 'scripts/fixtures/k16a-port-host.c').read_text()
        path = tree / 'panels.c'
        path.write_text(fixture.replace('/* DRIVER_SOURCE */', code))
        cls.binaries = {}
        for tianma in (False, True):
            binary = tree / ('tianma' if tianma else 'csot')
            result = subprocess.run([
                'cc', '-std=gnu11', '-pthread', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', '-DK16A_TIANMA=' + str(int(tianma)),
                *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                str(path), '-o', str(binary),
            ], capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries[tianma] = binary

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, name):
        output = {}
        for tianma, binary in self.binaries.items():
            result = subprocess.run([str(binary), name], capture_output=True,
                                    text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            output[tianma] = result.stdout
        return output

    def test_executed_initialization_commands_match_each_original_panel_byte_for_byte(self):
        output = self.run_case('commands')
        for tianma, actual in output.items():
            variant = '36-02-0a' if tianma else '42-02-0b'
            prefix = 'tianma' if tianma else 'csot'
            stock = (ROOT / f'evidence/stock/k16a-panels/panel-k16a-{variant}-vdo.c').read_text()
            init = re.search(r'static void ' + prefix + r'_panel_init\([^;]*?\)\s*\{.*?^\}', stock, re.M | re.S)[0]
            init = re.sub(r'/\*.*?\*/|//[^\n]*', '', init, flags=re.S)
            start = init.index(prefix + '_dcs_write_seq_static(ctx, 0xFF, 0x10)')
            expected = [bytes(int(x.strip(), 16) for x in command.split(',')) for command in
                        re.findall(prefix + r'_dcs_write_seq_static\(ctx,(.*?)\);', init[start:], re.S)]
            self.assertEqual([bytes.fromhex(line) for line in actual.splitlines()], expected)

    def test_dcs_generic_dispatch_and_partial_write_failures(self):
        self.run_case('transport')

    def test_prepare_failure_at_each_resource_and_dcs_stage_unwinds_partial_power(self):
        self.run_case('prepare-faults')

    def test_gesture_retains_bias_and_recovery_forces_complete_bias_cycle(self):
        self.run_case('gesture')

    def test_recovery_hook_errors_never_publish_prepared_state(self):
        self.run_case('recovery')

    def test_all_refresh_modes_extension_pointer_output_and_unknown_mode_rejection(self):
        self.run_case('modes')

    def test_backlight_callback_bounds_error_publication_and_real_ata_status(self):
        self.run_case('backlight')

    def test_unprepare_attempts_poweroff_after_dcs_fault_and_balances_regulator_reference(self):
        self.run_case('unprepare')


class OverlayChecks(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('k16a_overlay', ROOT / 'scripts/integrate-k16a-overlay.py')
        self.overlay = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.overlay)
        self.directory = tempfile.TemporaryDirectory(
            prefix='everpal-k16a-overlay-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)
        self.dm = self.tree / self.overlay.DM
        self.panel = self.dm / 'drivers/gpu/drm/panel'
        self.panel.mkdir(parents=True)
        self.pinned = ROOT / 'evidence/k16a-panel-api/bsp'
        shutil.copyfile(self.pinned / 'Kbuild', self.dm / 'Kbuild')
        for name in ('Kconfig', 'Makefile'):
            shutil.copyfile(self.pinned / name, self.panel / name)

    def snapshot(self):
        return {str(p.relative_to(self.tree)): p.read_bytes()
                for p in self.tree.rglob('*') if p.is_file()}

    def test_overlay_is_idempotent_and_keeps_every_driver_source_byte_identical(self):
        first = self.overlay.integrate(self.tree)
        snapshot = self.snapshot()
        self.assertEqual(first, self.overlay.integrate(self.tree))
        self.assertEqual(snapshot, self.snapshot())
        self.assertFalse((self.dm / 'drivers/Makefile').exists())
        for name in ('panel-k16a-common.h', 'panel-k16a-36-02-0a-vdo.c', 'panel-k16a-42-02-0b-vdo.c'):
            self.assertEqual((self.panel / name).read_bytes(), (ROOT / 'drivers/k16a' / name).read_bytes())
        for source, destination in (('nt36672c', 'drivers/input/touchscreen/nt36672c-everpal'),
                                    ('hardware-info', 'drivers/misc/everpal-hardware-info'),
                                    ('lm36273', 'drivers/gpu/drm/panel/lm36273-everpal')):
            for p in (ROOT / 'drivers' / source).iterdir():
                if p.is_file():
                    self.assertEqual(p.read_bytes(), (self.dm / destination / p.name).read_bytes())

    def test_real_kbuild_selects_all_three_provider_directories_and_preserves_its_guard(self):
        self.overlay.integrate(self.tree)
        expected = [directory for _, directory in self.overlay.PROVIDERS]
        for allow_builtin, enabled in (('n', True), ('n', False), ('y', True)):
            with self.subTest(allow_builtin=allow_builtin, enabled=enabled):
                result = subprocess.run([
                    'make', '--no-print-directory', '-s', '-f', '-', 'show',
                    'CONFIG_DEVICE_MODULES_ALLOW_BUILTIN=' + allow_builtin,
                    *['CONFIG_' + symbol + '=' + ('m' if enabled else 'n')
                      for symbol, _ in self.overlay.PROVIDERS],
                ], input='include ' + str(self.dm / 'Kbuild') +
                   '\n.PHONY: show\nshow:\n\t@printf "%s\\n" $(obj-m)\n',
                   capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.split(), expected if enabled and allow_builtin == 'n' else [])
        additions = '\n'.join('obj-$(CONFIG_' + symbol + ') += ' + directory
                              for symbol, directory in self.overlay.PROVIDERS)
        self.assertEqual((self.dm / 'Kbuild').read_text().replace('\n\n' + additions, '', 1),
                         (self.pinned / 'Kbuild').read_text())

    def test_absent_root_kbuild_is_rejected_before_copying_sources(self):
        (self.dm / 'Kbuild').unlink()
        before = self.snapshot()
        with self.assertRaises(FileNotFoundError):
            self.overlay.integrate(self.tree)
        self.assertEqual(before, self.snapshot())

    def test_missing_real_traversal_is_rejected_before_copying_sources(self):
        path = self.dm / 'Kbuild'
        path.write_text(path.read_text().replace(self.overlay.KBUILD_ANCHOR, ''))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'panel traversal'):
            self.overlay.integrate(self.tree)
        self.assertEqual(before, self.snapshot())

    def test_ambiguous_real_traversal_is_rejected_before_copying_sources(self):
        path = self.dm / 'Kbuild'
        path.write_text(path.read_text() + self.overlay.KBUILD_ANCHOR + '\n')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'panel traversal'):
            self.overlay.integrate(self.tree)
        self.assertEqual(before, self.snapshot())

    def test_missing_panel_build_file_is_rejected_before_copying_sources(self):
        for name in ('Kconfig', 'Makefile'):
            with self.subTest(name=name):
                (self.panel / name).unlink()
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, 'panel build file'):
                    self.overlay.integrate(self.tree)
                self.assertEqual(before, self.snapshot())
                shutil.copyfile(self.pinned / name, self.panel / name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
