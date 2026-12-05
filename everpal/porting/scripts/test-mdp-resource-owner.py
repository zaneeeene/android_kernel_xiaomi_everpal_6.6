#!/usr/bin/env python3
"""Link and execute the actual MDP wrappers without changing driver selections."""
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
EVIDENCE = ROOT / 'evidence/mdp-resource-api'
DM = Path('kernel_device_modules-6.6/drivers/misc/mediatek/mdp')


def function(text, name):
    match = re.search(r'(?m)^(?:static )?[^;\n]+\b' + re.escape(name) +
                      r'\([^;]*?\)\n\{.*?^\}', text, re.S)
    if not match:
        raise AssertionError('Missing actual function: ' + name)
    return match[0]


class ResourceOwnerChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-mdp-owner-', dir=os.environ.get('TMPDIR'))
        cls.addClassCleanup(cls.directory.cleanup)
        cls.tree = Path(cls.directory.name)
        cls.driver = cls.tree / DM
        cls.driver.mkdir(parents=True)
        cls.include = cls.tree / 'include'
        (cls.include / 'linux').mkdir(parents=True)
        for name in ('linux/kernel.h', 'linux/types.h', 'mtk_dpc.h', 'mdp_event_common.h'):
            (cls.include / name).write_text('')
        cls.header = ROOT / 'scripts/fixtures/mdp-resource-owner-host.h'
        cls.flags = ['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                     '-include', str(cls.header), '-I', str(cls.include),
                     *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split()]
        for name in ('mdp_drv_dummy.c', 'mdp_drv_dummy.h'):
            shutil.copyfile(EVIDENCE / name, cls.driver / name)
        cls.original_dummy = cls.tree / 'original-dummy.o'
        cls.command([*cls.flags, '-c', str(cls.driver / 'mdp_drv_dummy.c'),
                     '-o', str(cls.original_dummy)])
        patch = ROOT / 'patches/bsp-mdp-resource-owner.patch'
        cls.command(['git', 'apply', '--check', str(patch)], cwd=cls.tree)
        cls.command(['git', 'apply', str(patch)], cwd=cls.tree)
        cls.patched_dummy = cls.tree / 'dummy.o'
        cls.command([*cls.flags, '-c', str(cls.driver / 'mdp_drv_dummy.c'),
                     '-o', str(cls.patched_dummy)])

        public_header = (EVIDENCE / 'mdp_drv_dummy.h').read_text()
        typedefs = public_header[public_header.index('typedef s32('):
                                 public_header.index('CmdqMdpSetResourceCallback cmdqMdpSetResourceCallback;')]
        helper = (EVIDENCE / 'cmdq_helper_inf.c').read_text()
        common = cls.tree / 'common.c'
        common.write_text(typedefs + '\nstruct cmdqMDPFuncStruct mdp_funcs;\n' +
                          function(helper, 'cmdq_mdp_get_func_priv') + '\n' +
                          function(helper, 'mdp_set_resource_callback') +
                          '\nEXPORT_SYMBOL(mdp_set_resource_callback);\n')
        cls.common = cls.tree / 'common.o'
        cls.command([*cls.flags, '-c', str(common), '-o', str(cls.common)])
        cls.public_prototype = re.search(r'void mdp_set_resource_callback\([^;]+;', public_header, re.S)[0]
        display = cls.tree / 'display.c'
        display_source = (EVIDENCE / 'display-resource-excerpt.c').read_text()
        display.write_text(typedefs + '\n' + cls.public_prototype + '\n' +
                           'static int register_share_sram, is_wrot_sram_available;\n' +
                           's32 _acquire_wrot_resource(enum cmdq_event);\n' +
                           's32 _release_wrot_resource(enum cmdq_event);\n' +
                           function(display_source, 'mtk_drm_register_share_sram_callback') + '\n' +
                           function(display_source, 'mtk_drm_unregister_share_sram_callback') + '\n')
        cls.display = cls.tree / 'display.o'
        cls.command([*cls.flags, '-c', str(display), '-o', str(cls.display)])
        cls.binary = cls.tree / 'owner-check'
        cls.command([*cls.flags, str(cls.common), str(cls.patched_dummy), str(cls.display),
                     str(ROOT / 'scripts/fixtures/mdp-resource-owner-host.c'), '-o', str(cls.binary)])

    @staticmethod
    def command(args, **kwargs):
        result = subprocess.run(args, capture_output=True, text=True, timeout=25, **kwargs)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return result

    def run_case(self, name):
        self.command([str(self.binary), name])

    def test_retained_provider_sources_are_exact_pinned_blobs(self):
        manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        self.assertEqual(manifest['revision'], '90d36c202436b76a981af879832a8bf0f5e51291')
        self.assertEqual(manifest['scanned_files'], 393)
        for entry in manifest['sources']:
            data = (EVIDENCE / entry['local']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry['retained_sha256'])
            if entry.get('complete_file'):
                self.assertEqual(len(data), entry['bytes'])
                self.assertEqual(hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest(),
                                 entry['git_blob'])

    def test_patch_changes_only_dummy_header_and_preserves_both_implementations(self):
        self.assertEqual((self.driver / 'mdp_drv_dummy.c').read_bytes(),
                         (EVIDENCE / 'mdp_drv_dummy.c').read_bytes())
        patched = (self.driver / 'mdp_drv_dummy.h').read_text()
        addition = ('/* Do not export the full MDP provider\'s public resource API from this adapter. */\n'
                    '#define mdp_set_resource_callback mdp_dummy_set_resource_callback\n\n')
        self.assertEqual(patched.replace(addition, '', 1), (EVIDENCE / 'mdp_drv_dummy.h').read_text())
        patch = (ROOT / 'patches/bsp-mdp-resource-owner.patch').read_text()
        self.assertEqual(re.findall(r'^\+\+\+ b/(.+)$', patch, re.M), [str(DM / 'mdp_drv_dummy.h')])

    def test_bsp_diagnostic_build_applies_the_ownership_patch(self):
        build = (ROOT / 'scripts/build-bsp.sh').read_text()
        match = re.search(r'(?m)^for patch in (.+); do$', build)
        self.assertIsNotNone(match)
        self.assertIn('bsp-mdp-resource-owner.patch', match[1].split())

    def test_two_real_wrappers_keep_independent_callback_targets_and_arguments(self):
        self.run_case('forward')

    def test_both_original_unregister_calls_forward_null_callback_pairs(self):
        self.run_case('unregister')

    def test_actual_display_register_unregister_stays_on_the_full_provider(self):
        self.run_case('display')
        self.assertIn('#include "cmdq_helper_ext.h"',
                      (EVIDENCE / 'display-resource-excerpt.c').read_text())

    def test_original_full_provider_absent_callback_behavior_is_unchanged(self):
        self.run_case('no-real-callback')

    def test_linked_symbol_table_has_one_public_owner_and_one_separate_dummy_owner(self):
        result = self.command(['nm', '-g', '--defined-only', str(self.binary)])
        names = [line.split()[-1] for line in result.stdout.splitlines() if line.split()]
        for name in ('mdp_set_resource_callback', 'mdp_dummy_set_resource_callback',
                     '__ksymtab_mdp_set_resource_callback', '__ksymtab_mdp_dummy_set_resource_callback'):
            self.assertEqual(names.count(name), 1, result.stdout)

    def test_dummy_header_consumer_rebuild_imports_only_the_separate_symbol(self):
        source = self.tree / 'dummy-consumer.c'
        source.write_text('#include "mdp_drv_dummy.h"\nvoid fixture_client(void) {\n'
                          'mdp_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0, NULL, NULL);\n}\n')
        target = self.tree / 'dummy-consumer.o'
        self.command([*self.flags, '-I', str(self.driver), '-c', str(source), '-o', str(target)])
        result = self.command(['nm', '-u', str(target)])
        names = {line.split()[-1] for line in result.stdout.splitlines() if line.split()}
        self.assertIn('mdp_dummy_set_resource_callback', names)
        self.assertNotIn('mdp_set_resource_callback', names)

    def test_original_sources_reproduce_duplicate_public_export_link_failure(self):
        main = self.tree / 'original-main.c'
        main.write_text('int main(void) { return 0; }\n')
        result = subprocess.run([*self.flags, str(self.common), str(self.original_dummy), str(main),
                                 '-o', str(self.tree / 'original-conflict')],
                                capture_output=True, text=True, timeout=25)
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stdout + result.stderr, r'duplicate symbol|multiple definition')
        self.assertIn('mdp_set_resource_callback', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
