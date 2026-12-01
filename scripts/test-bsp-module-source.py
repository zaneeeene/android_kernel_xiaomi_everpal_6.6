#!/usr/bin/env python3
"""Exercise exact-revision BSP module-loader source verification."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    'verify_module_source', ROOT / 'scripts/verify-bsp-module-source.py')
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)
MANIFEST = ROOT / 'evidence/module-export-audit/ack/sources.json'


class ModuleSourceChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tree = Path(self.temp.name) / 'source'
        self.tree.mkdir()
        self.manifest = json.loads(MANIFEST.read_text())
        for row in self.manifest['files']:
            target = self.tree / row['path']
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / 'evidence/module-export-audit/ack' /
                                row['path']).read_bytes())
        self.git('init', '-q')
        self.git('config', 'user.name', 'Source fixture')
        self.git('config', 'user.email', 'source-fixture@example.invalid')
        self.git('add', '.')
        self.git('commit', '-qm', 'pinned source fixture')

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.tree), *args], check=True,
                              capture_output=True, text=True)

    def test_exact_pinned_blobs_are_verified_and_revision_is_retained(self):
        report = VERIFY.verify(self.tree)
        self.assertEqual(report['revision'], self.git('rev-parse', 'HEAD').stdout.strip())
        self.assertEqual(report['verified_against']['revision'], self.manifest['revision'])
        self.assertTrue(report['unpatched_head_verified'])
        self.assertEqual(report['file_blobs'],
                         {row['path']: row['blob'] for row in self.manifest['files']})
        output = Path(self.temp.name) / 'verification.json'
        env = os.environ.copy()
        result = subprocess.run(
            ['python3', str(ROOT / 'scripts/verify-bsp-module-source.py'),
             str(self.tree), str(output)], capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(output.read_text()), report)

    def test_changed_loader_source_is_rejected(self):
        target = self.tree / self.manifest['files'][0]['path']
        target.write_bytes(target.read_bytes() + b'\n/* changed */\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'changed loader source')
        with self.assertRaisesRegex(ValueError, 'differs from pinned ACK'):
            VERIFY.verify(self.tree)


if __name__ == '__main__':
    unittest.main(verbosity=2)
