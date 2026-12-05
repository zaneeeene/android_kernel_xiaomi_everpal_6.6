#!/usr/bin/env python3
"""Exercise actual shell artifact lookup across output/source Kbuild layouts."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class ArtifactLocationChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(
            prefix='everpal-artifact-paths-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.temporary.cleanup)
        self.tree = Path(self.temporary.name)
        self.source = self.tree / 'kernel source'
        self.output = self.tree / 'kernel output'
        self.relative = 'kernel_device_modules-6.6/Module.symvers'
        for root in (self.source, self.output):
            (root / self.relative).parent.mkdir(parents=True)

    def lookup(self):
        return subprocess.run([
            'bash', '-c', 'source "$1"; bsp_artifact "$2" "$3" "$4"',
            'artifact-location-test', str(ROOT / 'scripts/bsp-artifacts.sh'),
            str(self.source), str(self.output), self.relative],
            capture_output=True, text=True)

    def test_output_only_symbol_table_is_found(self):
        path = self.output / self.relative
        path.write_text('output export fixture\n')
        result = self.lookup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(path))

    def test_source_only_module_is_found(self):
        self.relative = 'kernel_device_modules-6.6/mediatek-drm.ko'
        path = self.source / self.relative
        path.write_bytes(b'source module fixture')
        result = self.lookup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(path))

    def test_identical_artifacts_prefer_the_output_tree(self):
        for root in (self.source, self.output):
            (root / self.relative).write_text('identical fixture\n')
        result = self.lookup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.output / self.relative))

    def test_conflicting_artifacts_fail_instead_of_using_a_stale_copy(self):
        (self.source / self.relative).write_text('stale source fixture\n')
        (self.output / self.relative).write_text('new output fixture\n')
        result = self.lookup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Conflicting BSP artifacts', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_missing_empty_or_directory_artifacts_fail(self):
        for state in ('missing', 'empty', 'directory'):
            with self.subTest(state=state):
                path = self.output / self.relative
                if state == 'empty':
                    path.touch()
                elif state == 'directory':
                    path.unlink()
                    path.mkdir()
                result = self.lookup()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Missing nonempty BSP artifact', result.stderr)


class ModuleDiagnosticLocationChecks(unittest.TestCase):
    """Exercise the real pre-link shell with recorded-layout artifact fixtures.

    make only records its arguments here; these tests check orchestration and
    fail-fast provenance, not kernel compilation or actual module ELF contents.
    """

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(
            prefix='everpal-module-locations-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(temporary.cleanup)
        self.tree = Path(temporary.name)
        self.kernel = self.tree / 'kernel source'
        self.output = self.tree / 'kernel output'
        self.bridge = Path('drivers/input/touchscreen/xiaomi-everpal')
        self.device = Path('kernel_device_modules-6.6')
        self.display = self.device / 'drivers/gpu/drm/mediatek/mediatek_v2'
        self.calls = self.tree / 'make-calls.txt'
        (self.kernel / self.bridge).mkdir(parents=True)
        self.output.mkdir()
        for name in ('xiaomi_touch.c', 'xiaomi_touch.h', 'Kconfig', 'Makefile'):
            shutil.copyfile(ROOT / 'drivers/xiaomi-touch' / name,
                            self.kernel / self.bridge / name)
        for name in ('.config', 'resolved.config'):
            (self.output / name).write_text('CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=m\n')
        self.put(self.output / 'Module.symvers', b'core export fixture\n')
        self.put(self.output / self.device / 'Module.symvers', b'device export fixture\n')
        self.put(self.output / self.bridge / 'xiaomi_touch.ko', b'core bridge fixture\n')
        self.put(self.output / self.display / 'mediatek-drm.ko', b'device DRM fixture\n')
        self.put(self.output / self.display / 'mtk_disp_notify.ko', b'device notifier fixture\n')

    @staticmethod
    def put(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def run_setup(self):
        script = ROOT / 'scripts/check-nt36672c-module.sh'
        prefix, marker, _ = script.read_text().partition('stage=hardware-info-module\n')
        self.assertTrue(marker, 'Cannot locate the end of provider artifact collection')
        env = dict(os.environ, MODULE_DIAGNOSTIC_SETUP=prefix,
                   MODULE_DIAGNOSTIC_MAKE_LOG=str(self.calls))
        return subprocess.run([
            'bash', '-c',
            'make() { printf "<%s>\\n" "$@" >> "$MODULE_DIAGNOSTIC_MAKE_LOG"; }; '
            'eval "$MODULE_DIAGNOSTIC_SETUP"',
            str(script), str(self.kernel), str(self.output)],
            env=env, text=True, capture_output=True)

    def test_core_bridge_and_external_display_modules_are_collected(self):
        # A stale bridge in the unrelated device tree must never win lookup.
        self.put(self.output / self.device / self.bridge / 'xiaomi_touch.ko',
                 b'wrong-root bridge fixture\n')
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        for relative in (self.bridge / 'xiaomi_touch.ko',
                         self.display / 'mediatek-drm.ko',
                         self.display / 'mtk_disp_notify.ko'):
            self.assertEqual((self.output / 'module-link-evidence' / relative.name).read_bytes(),
                             (self.output / relative).read_bytes())
        self.assertEqual((self.output / 'device-Module.symvers').read_bytes(),
                         (self.output / self.device / 'Module.symvers').read_bytes())
        calls = self.calls.read_text()
        self.assertIn('<Image>\n<modules>', calls)
        self.assertIn('<M=kernel_device_modules-6.6>\n<modules>', calls)

    def test_core_bridge_source_tree_fallback_ignores_device_tree_copy(self):
        (self.output / self.bridge / 'xiaomi_touch.ko').unlink()
        source = self.kernel / self.bridge / 'xiaomi_touch.ko'
        source.write_bytes(b'core source-tree bridge fixture\n')
        self.put(self.kernel / self.device / self.bridge / 'xiaomi_touch.ko',
                 b'wrong device-tree bridge fixture\n')
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.output / 'module-link-evidence' / 'xiaomi_touch.ko')
                         .read_bytes(), source.read_bytes())

    def test_bridge_in_only_the_wrong_tree_cannot_satisfy_collection(self):
        self.put(self.output / self.device / self.bridge / 'xiaomi_touch.ko',
                 b'wrong-root bridge fixture\n')
        (self.output / self.bridge / 'xiaomi_touch.ko').unlink()
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Missing nonempty BSP artifact: ' + str(self.bridge), result.stderr)
        self.assertIn('bsp-artifact-lookup', (self.output / 'module-STATUS.txt').read_text())

    def test_bridge_module_gate_must_be_enabled_before_rebuilding(self):
        for name in ('.config', 'resolved.config'):
            (self.output / name).write_text('# CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE is not set\n')
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('must select the staged Xiaomi bridge as a module', result.stderr)
        self.assertFalse(self.calls.exists(), 'Disabled bridge gate reached a kernel build')
        self.assertIn('xiaomi-provider-source-and-config',
                      (self.output / 'module-STATUS.txt').read_text())

    def test_source_and_build_gate_drift_fail_before_any_rebuild(self):
        for name in ('xiaomi_touch.c', 'xiaomi_touch.h', 'Kconfig', 'Makefile'):
            with self.subTest(name=name):
                path = self.kernel / self.bridge / name
                original = path.read_bytes()
                path.write_bytes(original + b'\n/* changed fixture */\n')
                result = self.run_setup()
                path.write_bytes(original)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.calls.exists(), 'Source drift reached a kernel build')
                self.assertIn('xiaomi-provider-source-and-config',
                              (self.output / 'module-STATUS.txt').read_text())


if __name__ == '__main__':
    unittest.main(verbosity=2)
