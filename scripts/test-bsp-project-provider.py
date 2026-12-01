#!/usr/bin/env python3
"""Exercise the actual imported OPPO boot provider's Kbuild selection.

Checks selection and preserved source identity, not ARM64 compilation, procfs
lifetime, everpal boot parameters, charging policy or hardware compatibility.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/bsp-modpost-audit'
BOOT = EVIDENCE / 'vendor/oplus/kernel/boot'


class ProjectProviderChecks(unittest.TestCase):
    def selected_objects(self, enabled):
        fragment = ROOT / 'configs/mt6833-project-provider-diagnostic.config'
        kbuild = ROOT / 'evidence/bsp-compile-inputs/kernel_device_modules-6.6/Kbuild'
        program = f'''CONFIG_DEVICE_MODULES_ALLOW_BUILTIN :=
CONFIG_OPLUS_SYSTEM_KERNEL_QCOM :=
'''
        if enabled:
            program += f'include {fragment}\n'
        program += f'''include {kbuild}
ifneq ($(filter drivers/soc/oplus/boot/,$(obj-y)),)
obj-y :=
obj-m :=
include {BOOT / 'Makefile'}
$(info BOOT_DIRS=$(obj-y))
ifneq ($(filter oplus_projectinfo/,$(obj-y)),)
obj-y :=
obj-m :=
include {BOOT / 'oplus_projectinfo/Makefile'}
$(info PROJECT_MODULES=$(obj-m))
$(info PROJECT_COMPONENTS=$(oplus_bsp_boot_projectinfo-objs))
endif
obj-y :=
obj-m :=
include {BOOT / 'cmdline_parser/Makefile'}
$(info PARSER_MODULES=$(obj-m))
endif
.PHONY: check
check:
\t@:
'''
        result = subprocess.run(['make', '--no-print-directory', '-f', '-', 'check'],
                                input=program, cwd=ROOT, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines()
                    if '=' in line)

    def test_preserved_boot_source_identities(self):
        manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        entries = [item for item in manifest['files']
                   if item['path'].startswith('vendor/oplus/kernel/boot/')
                   and 'blob' in item]
        self.assertGreaterEqual(len(entries), 11)
        for item in entries:
            with self.subTest(path=item['path']):
                data = (EVIDENCE / item['path']).read_bytes()
                actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                self.assertEqual(actual, item['blob'])

    def test_disabled_features_do_not_select_provider_or_parsers(self):
        selected = self.selected_objects(False)
        self.assertIn('oplus_projectinfo/', selected['BOOT_DIRS'].split())
        self.assertEqual(selected['PROJECT_MODULES'], '')
        self.assertEqual(selected['PARSER_MODULES'], '')

    def test_opt_in_selects_real_mtk_provider_and_dependency_parsers(self):
        selected = self.selected_objects(True)
        self.assertEqual(selected['PROJECT_MODULES'].split(),
                         ['oplus_bsp_boot_projectinfo.o'])
        self.assertEqual(selected['PROJECT_COMPONENTS'].split(),
                         ['mtk/oplus_project.o'])
        self.assertEqual(set(selected['PARSER_MODULES'].split()),
                         {'buildvariant.o', 'oplusboot.o'})
        source = (BOOT / 'oplus_projectinfo/mtk/oplus_project.c').read_text()
        for symbol in ('get_project', 'get_PCB_Version', 'get_eng_version', 'is_project'):
            self.assertIn('EXPORT_SYMBOL(' + symbol + ');', source)
        for symbol, filename in (('serial_no', 'oplusboot.c'),
                                  ('build_variant', 'buildvariant.c')):
            self.assertIn('extern char ' + symbol + '[];', source)
            parser = (BOOT / 'cmdline_parser' / filename).read_text()
            self.assertIn('EXPORT_SYMBOL(' + symbol + ');', parser)
        self.assertIn('of_find_node_by_name(NULL, "oplus_project")', source)


if __name__ == '__main__':
    unittest.main()
