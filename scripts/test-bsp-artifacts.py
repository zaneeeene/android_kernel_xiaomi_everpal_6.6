#!/usr/bin/env python3
"""Exercise actual shell artifact lookup across output/source Kbuild layouts."""
import os
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main(verbosity=2)
