#!/usr/bin/env python3
"""Reject incomplete, mixed or incompatible final-module evidence records."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('touch_link', ROOT / 'scripts/verify-nt36672c-link.py')
link = importlib.util.module_from_spec(spec)
spec.loader.exec_module(link)


class LinkEvidenceChecks(unittest.TestCase):
    def setUp(self):
        self.records = {}
        self.symbols = [{'symbol': 'module_layout', 'provider': 'vmlinux',
                         'crc': '0x12345678', 'namespace': ''}]
        for name in set(link.CONTRACT.values()) | {link.CLIENT}:
            self.records[name] = {
                'machine': 183, 'exported_symbols': [], 'export_crcs': {},
                'undefined_symbols': {}, 'import_versions': {},
                'modinfo': {'name': [link.normalized(name)], 'vermagic': ['6.6 fixture'],
                            'import_ns': [link.NAMESPACED_IMPORTS['filp_open']],
                            'depends': [','.join(link.normalized(p) for p in set(link.CONTRACT.values()))]},
                'signature': {'trailer_present': False},
            }
        client = self.records[link.CLIENT]
        client['import_versions']['module_layout'] = '0x12345678'
        for number, (symbol, namespace) in enumerate(link.NAMESPACED_IMPORTS.items(), 0x100):
            crc = '0x' + format(number, '08x')
            client['undefined_symbols'][symbol] = 'global'
            client['import_versions'][symbol] = crc
            self.symbols.append({'symbol': symbol, 'provider': 'vmlinux', 'crc': crc,
                                 'namespace': namespace})
        for number, (symbol, provider) in enumerate(link.CONTRACT.items(), 1):
            crc = '0x' + format(number, '08x')
            self.records[provider]['exported_symbols'].append(symbol)
            self.records[provider]['export_crcs'][symbol] = crc
            client['undefined_symbols'][symbol] = 'global'
            client['import_versions'][symbol] = crc
            if provider != 'hardware_info':
                self.symbols.append({'symbol': symbol, 'provider': 'fixture/' + provider,
                                     'crc': crc, 'namespace': ''})

    def verify(self):
        return link.verify_records(self.records, self.symbols)

    def test_controller_declares_namespaces_used_by_factory_and_dump_paths(self):
        controller = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
        manufacturing = (ROOT / 'drivers/nt36672c/nt36xxx_mp_ctrlram.c').read_text()
        firmware = (ROOT / 'drivers/nt36672c/nt36xxx_fw_update.c').read_text()
        writer = (ROOT / 'drivers/nt36672c/nt36xxx_io.h').read_text()
        self.assertIn('#include <linux/module.h>', controller)
        for symbol, namespace in link.NAMESPACED_IMPORTS.items():
            self.assertIn(f'MODULE_IMPORT_NS({namespace});', controller)
            if symbol == 'kernel_write':
                self.assertIn('kernel_write(', writer)
                self.assertIn('nvt_write_all(', manufacturing)
            elif symbol == 'filp_open':
                self.assertIn('filp_open(', firmware)

    def test_complete_matching_records_retain_hardware_and_loading_limits(self):
        result = self.verify()
        self.assertTrue(result['passed'])
        self.assertEqual(result['checked_import_modversions'], 11)
        self.assertEqual(len(result['required_provider_bindings']), 8)
        self.assertEqual(len(result['required_namespace_imports']), 2)
        self.assertFalse(result['load_set_validated'])
        self.assertFalse(result['boot_or_hardware_validated'])
        self.assertEqual(len(result['modules_without_signature_trailers']), 5)

    def test_missing_provider_mixed_architecture_or_vermagic_is_rejected(self):
        original = copy.deepcopy(self.records)
        del self.records['hardware_info']
        with self.assertRaisesRegex(ValueError, 'Missing or unexpected'):
            self.verify()
        self.records = copy.deepcopy(original)
        self.records['mediatek-drm']['machine'] = 62
        with self.assertRaisesRegex(ValueError, 'Non-AArch64'):
            self.verify()
        self.records = copy.deepcopy(original)
        self.records['mediatek-drm']['modinfo']['vermagic'] = ['different fixture']
        with self.assertRaisesRegex(ValueError, 'Mixed provider/client vermagic'):
            self.verify()

    def test_legacy_global_and_absent_recovery_import_are_rejected(self):
        client = self.records[link.CLIENT]
        client['undefined_symbols']['g_trigger_disp_esd_recovery'] = 'global'
        with self.assertRaisesRegex(ValueError, 'Unported legacy global'):
            self.verify()
        del client['undefined_symbols']['g_trigger_disp_esd_recovery']
        del client['undefined_symbols']['mtk_disp_request_esd_recovery']
        with self.assertRaisesRegex(ValueError, 'Required real provider import is absent'):
            self.verify()

    def test_required_vfs_namespace_imports_are_present_and_match_exports(self):
        client = self.records[link.CLIENT]
        original = copy.deepcopy(client['modinfo']['import_ns'])
        client['modinfo']['import_ns'] = []
        with self.assertRaisesRegex(ValueError, 'does not import required kernel namespace'):
            self.verify()
        client['modinfo']['import_ns'] = original
        vfs = link.NAMESPACED_IMPORTS['filp_open']
        owner = next(row for row in self.symbols if row['symbol'] == 'filp_open')
        owner['namespace'] = ''
        with self.assertRaisesRegex(ValueError, 'namespace does not match'):
            self.verify()
        owner['namespace'] = vfs
        original_crc = client['import_versions']['filp_open']
        client['import_versions']['filp_open'] = '0xffffffff'
        with self.assertRaisesRegex(ValueError, 'Namespaced kernel import CRC mismatch'):
            self.verify()
        client['import_versions']['filp_open'] = original_crc

    def test_wrong_crc_missing_modversion_and_dependency_are_rejected(self):
        client = self.records[link.CLIENT]
        original = copy.deepcopy(client)
        client['import_versions']['mtk_disp_request_esd_recovery'] = '0xffffffff'
        with self.assertRaisesRegex(ValueError, 'Provider/import CRC mismatch'):
            self.verify()
        self.records[link.CLIENT] = copy.deepcopy(original)
        del self.records[link.CLIENT]['import_versions']['mtk_disp_request_esd_recovery']
        with self.assertRaisesRegex(ValueError, 'lacks a modversion'):
            self.verify()
        self.records[link.CLIENT] = copy.deepcopy(original)
        self.records[link.CLIENT]['modinfo']['depends'] = ['hardware_info,xiaomi_touch,mtk_disp_notify']
        with self.assertRaisesRegex(ValueError, 'missing from module dependencies'):
            self.verify()

    def test_table_drift_duplicate_critical_owner_and_hardware_collision_are_rejected(self):
        original = copy.deepcopy(self.symbols)
        target = next(row for row in self.symbols
                      if row['symbol'] == 'mtk_disp_request_esd_recovery')
        target['crc'] = '0xffffffff'
        with self.assertRaisesRegex(ValueError, 'Provider ELF exports differ'):
            self.verify()
        self.symbols = copy.deepcopy(original)
        target = next(row for row in self.symbols
                      if row['symbol'] == 'mtk_disp_request_esd_recovery')
        duplicate = dict(target, provider='fixture/other_module')
        self.symbols.append(duplicate)
        with self.assertRaisesRegex(ValueError, 'missing or ambiguous'):
            self.verify()
        self.symbols = copy.deepcopy(original)
        self.symbols.append({'symbol': 'hardwareinfo_set_prop', 'provider': 'fixture/old_hardware',
                             'crc': '0x00000004'})
        with self.assertRaisesRegex(ValueError, 'conflicting BSP/core owner'):
            self.verify()

    def test_noncritical_missing_exports_and_crc_mismatches_are_rejected(self):
        client = self.records[link.CLIENT]
        client['undefined_symbols']['missing_kernel_function'] = 'global'
        with self.assertRaisesRegex(ValueError, 'Strong imports lack retained exports'):
            self.verify()
        del client['undefined_symbols']['missing_kernel_function']
        client['import_versions']['module_layout'] = '0xffffffff'
        with self.assertRaisesRegex(ValueError, 'No retained owner matches import CRC'):
            self.verify()

    def test_unresolved_weak_symbols_remain_visible_without_loading_claim(self):
        self.records[link.CLIENT]['undefined_symbols']['optional_weak'] = 'weak'
        report = self.verify()
        self.assertEqual(report['unresolved_weak_imports'], ['optional_weak'])
        self.assertFalse(report['load_set_validated'])

    def test_matching_hardware_info_table_is_checked_when_retained(self):
        owner = {'symbol': 'hardwareinfo_set_prop',
                 'provider': 'drivers/hardware-info-everpal/hardware_info',
                 'crc': self.records['hardware_info']['export_crcs']['hardwareinfo_set_prop']}
        self.symbols.append(owner)
        self.assertTrue(self.verify()['passed'])
        owner['crc'] = '0xffffffff'
        with self.assertRaisesRegex(ValueError, 'Hardware-info ELF differs'):
            self.verify()

    def test_real_arm64_fixture_artifact_hashes_source_identity_and_crc_bindings(self):
        with tempfile.TemporaryDirectory(prefix='everpal-link-evidence-',
                                         dir=os.environ.get('TMPDIR')) as temporary:
            tree = Path(temporary)
            include = tree / 'include/linux'
            include.mkdir(parents=True)
            for name in ('compiler.h', 'types.h'):
                (include / name).write_text('')
            (include / 'export-internal.h').write_bytes(
                (ROOT / 'evidence/touch-export-audit/ack/include/linux/export-internal.h').read_bytes())
            revision = 'e' * 40
            for name in ('module-orchestration-revision.txt', 'orchestration-revision.txt'):
                (tree / name).write_text(revision + '\n')
            phases = {name: 0 for name in ('kernel_image_and_core_modules', 'bsp_device_modules',
                                            'hardware_info_module', 'nt36672c_module')}
            phases.update(everpal_coverage=1, module_loading_validated=False,
                          boot_or_hardware_validated=False)
            (tree / 'module-phase-results.json').write_text(json.dumps(phases))
            core_rows = [row for row in self.symbols if row['provider'] == 'vmlinux']
            device_rows = [row for row in self.symbols if row['provider'] != 'vmlinux']
            for name, rows in (('Module.symvers', core_rows),
                               ('device-Module.symvers', device_rows)):
                (tree / name).write_text(''.join(
                    f"{r['crc']}\t{r['symbol']}\t{r['provider']}\t"
                    f"{'EXPORT_SYMBOL_GPL' if r['symbol'] not in link.NAMESPACED_IMPORTS else 'EXPORT_SYMBOL'}\t"
                    f"{r.get('namespace', '')}\n" for r in rows))
            modules = tree / 'module-link-evidence'
            modules.mkdir()
            hashes = []
            for name, record in self.records.items():
                source = '#include <linux/export-internal.h>\n'
                for index, (key, values) in enumerate(record['modinfo'].items()):
                    source += (f'static const char info{index}[] __attribute__((used,section(".modinfo")))'
                               f' = "{key}={values[0]}";\n')
                for symbol, crc in record['export_crcs'].items():
                    source += (f'int {symbol}(void) {{ return 0; }}\n'
                               f'KSYMTAB_FUNC({symbol}, "", "");\nSYMBOL_CRC({symbol}, {crc}, "");\n')
                if name == link.CLIENT:
                    for symbol in record['undefined_symbols']:
                        source += f'extern int {symbol}(void);\n'
                    source += 'int fixture_probe(void) { return ' + ' + '.join(
                        symbol + '()' for symbol in record['undefined_symbols']) + '; }\n'
                    source += ('struct version { unsigned long crc; char name[56]; };\n'
                               'static const struct version imports[] __attribute__((used,section("__versions"))) = {\n')
                    source += ''.join(f'{{{crc}, "{symbol}"}},\n'
                                      for symbol, crc in record['import_versions'].items()) + '};\n'
                path = tree / (name + '.c')
                path.write_text(source)
                binary = modules / (name + '.ko')
                result = subprocess.run([
                    'clang', '--target=aarch64-linux-gnu', '-Wall', '-Wextra', '-Werror',
                    '-DCONFIG_64BIT=1', '-DCONFIG_HAVE_ARCH_PREL32_RELOCATIONS=1',
                    '-I', str(include.parent), '-c', str(path), '-o', str(binary)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                hashes.append(hashlib.sha256(binary.read_bytes()).hexdigest() + '  ' + str(binary))
            (tree / 'module-link-objects.sha256').write_text('\n'.join(hashes) + '\n')
            report = link.verify(tree, revision)
            self.assertTrue(report['passed'])
            self.assertEqual(report['phase_results']['everpal_coverage'], 1)
            self.assertFalse(report['boot_or_hardware_validated'])
            with self.assertRaisesRegex(ValueError, 'source revision differs'):
                link.verify(tree, 'f' * 40)
            target = modules / 'hardware_info.ko'
            target.write_bytes(target.read_bytes() + b'\0')
            with self.assertRaisesRegex(ValueError, 'module hashes or complete file set differ'):
                link.verify(tree, revision)


if __name__ == '__main__':
    unittest.main(verbosity=2)
