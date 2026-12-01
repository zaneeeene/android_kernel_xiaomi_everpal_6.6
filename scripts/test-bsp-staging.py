#!/usr/bin/env python3
"""Exercise the import workflow's real assembly shell against a local Git remote."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


def assembly_shell():
    lines = (ROOT / 'kernel-overlay/.github/workflows/mt6833-bsp.yml').read_text().splitlines()
    start = lines.index('      - name: Assemble attributed BSP history (runner only)')
    assert lines[start + 1] == '        run: |'
    body = []
    for line in lines[start + 2:]:
        if line and not line.startswith('          '):
            break
        body.append(line[10:])
    return '\n'.join(body) + '\n'


class StagingChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='everpal-staging-',
                                                      dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)
        self.seed = self.tree / 'seed'
        self.remote = self.tree / 'remote.git'
        self.git('init', '-q', '-b', 'mt6833-bsp', str(self.seed))
        self.git('-C', str(self.seed), 'config', 'user.name', 'Staging fixture')
        self.git('-C', str(self.seed), 'config', 'user.email', 'staging@example.invalid')
        misc = self.seed / 'drivers/input/misc'
        misc.mkdir(parents=True)
        (misc / 'Kconfig').write_text('if INPUT_MISC\n\nendif\n')
        # Simulate the already-integrated staging branch before the symbol
        # rename; the overlay must migrate this line, not append beside it.
        (misc / 'Makefile').write_text(
            'obj-y += existing/\n'
            'obj-$(CONFIG_AW8697_HAPTIC) += aw8697-everpal/\n')
        (self.seed / 'vendor-source').write_text('preserve this source and its history\n')
        self.git('-C', str(self.seed), 'add', '.')
        self.git('-C', str(self.seed), 'commit', '-qm', 'Existing attributed BSP fixture')
        self.parent = self.git('-C', str(self.seed), 'rev-parse', 'HEAD').stdout.strip()
        self.git('clone', '-q', '--bare', str(self.seed), str(self.remote))
        self.config = self.tree / 'gitconfig'
        self.git('config', '--file', str(self.config),
                 f'url.{self.remote.as_uri()}.insteadOf', 'https://github.com/fixture/kernel.git')
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.config),
                        GIT_CONFIG_NOSYSTEM='1', GITHUB_REPOSITORY='fixture/kernel')

    def git(self, *args):
        return subprocess.run(['git', *args], text=True, capture_output=True, check=True,
                              env=getattr(self, 'env', None))

    def assemble(self, name):
        work = self.tree / name
        work.mkdir()
        (work / 'porting').symlink_to(ROOT, target_is_directory=True)
        result = subprocess.run(['bash', '-euo', 'pipefail', '-c', assembly_shell()],
                                cwd=work, env=self.env, text=True, capture_output=True)
        return work, result

    def test_existing_staging_history_and_idempotent_overlay(self):
        work, result = self.assemble('first')
        self.assertEqual(result.returncode, 0, result.stderr)
        kernel = work / 'kernel'
        self.assertEqual(self.git('-C', str(kernel), 'rev-parse', 'HEAD^').stdout.strip(),
                         self.parent)
        changed = self.git('-C', str(kernel), 'diff', '--name-only', 'HEAD^', 'HEAD').stdout.splitlines()
        for path in changed:
            self.assertTrue(path.startswith(('everpal/', 'drivers/input/misc/aw8697-everpal/')) or
                            path in ('drivers/input/misc/Kconfig', 'drivers/input/misc/Makefile'), path)
        self.assertEqual((kernel / 'vendor-source').read_text(),
                         (self.seed / 'vendor-source').read_text())
        for path in (ROOT / 'drivers/aw8697').iterdir():
            if path.is_file():
                self.assertEqual((kernel / 'drivers/input/misc/aw8697-everpal' / path.name).read_bytes(),
                                 path.read_bytes())
        overlay_kconfig = (kernel / 'drivers/input/misc/aw8697-everpal/Kconfig').read_text()
        overlay_makefile = (kernel / 'drivers/input/misc/aw8697-everpal/Makefile').read_text()
        self.assertIn('config EVERPAL_AW8697_HAPTIC', overlay_kconfig)
        self.assertNotIn('config AW8697_HAPTIC', overlay_kconfig)
        self.assertIn('CONFIG_EVERPAL_AW8697_HAPTIC', overlay_makefile)
        self.assertNotIn('CONFIG_AW8697_HAPTIC)', overlay_makefile)
        root_makefile = (kernel / 'drivers/input/misc/Makefile').read_text()
        self.assertIn('obj-$(CONFIG_EVERPAL_AW8697_HAPTIC) += aw8697-everpal/', root_makefile)
        self.assertNotIn('obj-$(CONFIG_AW8697_HAPTIC) += aw8697-everpal/', root_makefile)
        # A normal push must be a fast-forward from the pre-existing branch.
        self.git('-C', str(kernel), 'push', 'staging', 'mt6833-bsp')
        tip = self.git('-C', str(kernel), 'rev-parse', 'HEAD').stdout.strip()
        second, result = self.assemble('second')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git('-C', str(second / 'kernel'), 'rev-parse', 'HEAD').stdout.strip(), tip)
        self.assertEqual(self.git('-C', str(second / 'kernel'), 'status', '--porcelain').stdout, '')

    def test_remote_failure_does_not_attempt_fresh_import(self):
        self.git('config', '--file', str(self.config), '--unset-all',
                 f'url.{self.remote.as_uri()}.insteadOf')
        self.git('config', '--file', str(self.config),
                 f'url.{(self.tree / "missing.git").as_uri()}.insteadOf',
                 'https://github.com/fixture/kernel.git')
        work, result = self.assemble('unavailable')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('refusing to re-import after a remote error', result.stderr)
        remotes = self.git('-C', str(work / 'kernel'), 'remote').stdout.splitlines()
        self.assertEqual(remotes, ['staging'])

    def test_aw8697_replacement_config_is_exclusive(self):
        diagnostic = (ROOT / 'configs/mt6833-diagnostic.config').read_text()
        required = (ROOT / 'configs/everpal-required.config').read_text()
        for text in (diagnostic, required):
            self.assertIn('CONFIG_AW8697_HAPTIC=n', text)
            self.assertIn('CONFIG_EVERPAL_AW8697_HAPTIC=m', text)
        external_kconfig = (ROOT / 'evidence/bsp-build-inputs/'
                            'kernel_device_modules-6.6/Kconfig.ext').read_text()
        external_kbuild = (ROOT / 'evidence/bsp-build-inputs/'
                           'kernel_device_modules-6.6/Kbuild').read_text()
        self.assertIn('drivers/misc/oplus/vibrator/aw8697_haptic/Kconfig',
                      external_kconfig)
        self.assertIn('drivers/misc/oplus/vibrator/aw8697_haptic/', external_kbuild)
        for workflow in ('.github/workflows/aw8697-compile.yml',
                         '.github/workflows/aw8697-module.yml'):
            text = (ROOT / workflow).read_text()
            self.assertIn('CONFIG_EVERPAL_AW8697_HAPTIC=m', text)
            self.assertNotIn('CONFIG_AW8697_HAPTIC=m', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
