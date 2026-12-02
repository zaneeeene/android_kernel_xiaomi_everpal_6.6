#!/usr/bin/env python3
"""Exercise the K16A artifact verifier with synthetic AArch64 ELF, not hardware."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('k16a_link', ROOT / 'scripts/verify-k16a-link.py')
link = importlib.util.module_from_spec(spec)
spec.loader.exec_module(link)
REVISION = 'e' * 40
NAMESPACE = 'K16A_FIXTURE_NAMESPACE'


class PanelLinkEvidenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-k16a-link-fixture-', dir=os.environ.get('TMPDIR'))
        cls.addClassCleanup(cls.directory.cleanup)
        cls.fixture = Path(cls.directory.name)
        include = cls.fixture / 'include/linux'
        include.mkdir(parents=True)
        for name in ('compiler.h', 'types.h'):
            (include / name).write_text('')
        shutil.copyfile(ROOT / 'evidence/touch-export-audit/ack/include/linux/export-internal.h',
                        include / 'export-internal.h')
        cls.records = {
            name: {'exports': {}, 'imports': {'module_layout': '0x12345678'},
                   'modinfo': {'name': link.normalized(name), 'vermagic': '6.6 fixture',
                               'depends': '', 'import_ns': NAMESPACE}}
            for name in link.MODULES
        }
        cls.symbols = [
            {'symbol': 'module_layout', 'crc': '0x12345678', 'provider': 'vmlinux', 'namespace': ''},
            {'symbol': 'fixture_kernel_api', 'crc': '0x23456789',
             'provider': 'vmlinux', 'namespace': NAMESPACE},
        ]
        for number, (symbol, provider) in enumerate(link.CONTRACT.items(), 1):
            crc = '0x' + format(number, '08x')
            cls.records[provider]['exports'][symbol] = crc
            cls.symbols.append({'symbol': symbol, 'crc': crc,
                                'provider': 'fixture/' + provider, 'namespace': ''})
            for panel in link.PANELS:
                cls.records[panel]['imports'][symbol] = crc
        for panel in link.PANELS:
            cls.records[panel]['imports']['fixture_kernel_api'] = '0x23456789'
            cls.records[panel]['modinfo']['depends'] = ','.join(sorted(
                {link.normalized(provider) for provider in link.CONTRACT.values()}))
        (cls.fixture / 'module-orchestration-revision.txt').write_text(REVISION + '\n')
        phases = {name: 0 for name in ('kernel_image_and_core_modules', 'bsp_device_modules',
                                      'hardware_info_module', 'nt36672c_module')}
        phases.update(everpal_coverage=1, module_loading_validated=False,
                      boot_or_hardware_validated=False)
        (cls.fixture / 'module-phase-results.json').write_text(json.dumps(phases))
        config = '\n'.join('CONFIG_' + name + '=m' for name in (
            'DRM_PANEL_K16A_36_02_0A_VDO', 'DRM_PANEL_K16A_42_02_0B_VDO',
            'EVERPAL_LM36273', 'EVERPAL_NT36672C', 'EVERPAL_HARDWARE_INFO')) + '\n'
        for name in ('resolved.config', 'module-final.config'):
            (cls.fixture / name).write_text(config)
        (cls.fixture / 'panel-module-link-evidence').mkdir()
        cls.write_symbols(cls.fixture, cls.symbols)
        for name, record in cls.records.items():
            cls.compile_module(cls.fixture, name, record)
        cls.write_hashes(cls.fixture)

    @staticmethod
    def write_symbols(tree, symbols):
        for name, core in (('Module.symvers', True), ('device-Module.symvers', False)):
            (tree / name).write_text(''.join(
                f"{r['crc']}\t{r['symbol']}\t{r['provider']}\tEXPORT_SYMBOL_GPL\t{r['namespace']}\n"
                for r in symbols if (r['provider'] == 'vmlinux') == core))

    @staticmethod
    def write_hashes(tree):
        (tree / 'panel-module-link-objects.sha256').write_text(''.join(
            hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + str(path) + '\n'
            for path in sorted((tree / 'panel-module-link-evidence').glob('*.ko'))))

    @classmethod
    def compile_module(cls, tree, name, record):
        source = '#include <linux/export-internal.h>\n'
        for index, (key, value) in enumerate(record['modinfo'].items()):
            source += (f'static const char info{index}[] __attribute__((used,section(".modinfo")))'
                       f' = "{key}={value}";\n')
        for symbol, crc in record['exports'].items():
            source += (f'int {symbol}(void) {{ return 0; }}\n'
                       f'KSYMTAB_FUNC({symbol}, "", "");\nSYMBOL_CRC({symbol}, {crc}, "");\n')
        strong = [symbol for symbol in record['imports'] if symbol != 'module_layout']
        for symbol in strong:
            source += f'extern int {symbol}(void);\n'
        if strong:
            source += 'int fixture_probe(void) { return ' + ' + '.join(
                symbol + '()' for symbol in strong) + '; }\n'
        source += ('struct version { unsigned long crc; char name[56]; };\n'
                   'static const struct version imports[] __attribute__((used,section("__versions"))) = {\n')
        source += ''.join(f'{{{crc}, "{symbol}"}},\n'
                          for symbol, crc in record['imports'].items()) + '};\n'
        path = tree / (name + '.c')
        path.write_text(source)
        result = subprocess.run([
            'clang', '--target=aarch64-linux-gnu', '-Wall', '-Wextra', '-Werror',
            '-DCONFIG_64BIT=1', '-DCONFIG_HAVE_ARCH_PREL32_RELOCATIONS=1',
            '-I', str(cls.fixture / 'include'), '-c', str(path), '-o',
            str(tree / 'panel-module-link-evidence' / (name + '.ko')),
        ], capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def setUp(self):
        directory = tempfile.TemporaryDirectory(
            prefix='everpal-k16a-link-check-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(directory.cleanup)
        self.tree = Path(directory.name)
        shutil.copytree(self.fixture, self.tree, dirs_exist_ok=True)

    def verify(self, revision=REVISION):
        return link.verify(self.tree, revision)

    def test_complete_nine_module_group_checks_bindings_without_hardware_claims(self):
        result = self.verify()
        self.assertTrue(result['passed'])
        self.assertEqual(result['module_count'], 9)
        self.assertEqual(len(result['panel_provider_bindings']), 28)
        self.assertEqual(result['checked_import_modversions'], 39)
        self.assertEqual(result['required_everpal_coverage_result'], 1)
        self.assertEqual(result['modules_with_signature_trailer'], [])
        self.assertFalse(result['module_load_set_validated'])
        self.assertFalse(result['dt_boot_or_hardware_validated'])

    def test_revision_failed_phase_and_final_config_drift_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'source revision mismatch'):
            self.verify('f' * 40)
        path = self.tree / 'module-phase-results.json'
        original = path.read_bytes()
        phases = json.loads(original)
        phases['bsp_device_modules'] = 1
        path.write_text(json.dumps(phases))
        with self.assertRaisesRegex(ValueError, 'build phase failed'):
            self.verify()
        path.write_bytes(original)
        (self.tree / 'module-final.config').write_text('CONFIG_DIFFERENT=y\n')
        with self.assertRaisesRegex(ValueError, 'Final BSP configuration differs'):
            self.verify()

    def test_missing_genuine_panel_selection_is_rejected(self):
        path = self.tree / 'resolved.config'
        path.write_text(path.read_text().replace('CONFIG_DRM_PANEL_K16A_36_02_0A_VDO=m\n', ''))
        with self.assertRaisesRegex(ValueError, 'Missing resolved K16A/provider selection'):
            self.verify()

    def test_missing_module_hash_drift_and_duplicate_hash_are_rejected(self):
        path = self.tree / 'panel-module-link-evidence/mtk_disp_notify.ko'
        original = path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'Incomplete K16A/provider module group'):
            self.verify()
        path.write_bytes(original + b'\0')
        with self.assertRaisesRegex(ValueError, 'K16A module hashes differ'):
            self.verify()
        path.write_bytes(original)
        manifest = self.tree / 'panel-module-link-objects.sha256'
        manifest.write_text(manifest.read_text() + manifest.read_text().splitlines()[0] + '\n')
        with self.assertRaisesRegex(ValueError, 'Duplicate retained module hash'):
            self.verify()

    def test_symlinked_module_and_wrong_architecture_are_rejected(self):
        path = self.tree / 'panel-module-link-evidence/mtk_disp_notify.ko'
        original = path.read_bytes()
        path.unlink()
        path.symlink_to(self.fixture / 'panel-module-link-evidence/mtk_disp_notify.ko')
        with self.assertRaisesRegex(ValueError, 'symbolic link'):
            self.verify()
        path.unlink()
        data = bytearray(original)
        data[18:20] = (62).to_bytes(2, 'little')
        path.write_bytes(data)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'Non-AArch64'):
            self.verify()

    def test_wrong_module_name_and_mixed_vermagic_are_rejected(self):
        name = 'mtk_disp_notify'
        record = copy.deepcopy(self.records[name])
        record['modinfo']['name'] = 'unrelated'
        self.compile_module(self.tree, name, record)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'Module identity differs'):
            self.verify()
        record = copy.deepcopy(self.records[name])
        record['modinfo']['vermagic'] = '6.6 different fixture'
        self.compile_module(self.tree, name, record)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'Mixed module vermagic'):
            self.verify()

    def test_export_crc_drift_and_duplicate_owner_are_rejected(self):
        rows = copy.deepcopy(self.symbols)
        target = next(row for row in rows if row['symbol'] == 'lm36273_bias_enable')
        target['crc'] = '0xffffffff'
        self.write_symbols(self.tree, rows)
        with self.assertRaisesRegex(ValueError, 'ELF exports/CRCs|mismatched export'):
            self.verify()
        rows = copy.deepcopy(self.symbols)
        target = next(row for row in rows if row['symbol'] == 'lm36273_bias_enable')
        rows.append(dict(target, provider='fixture/unrelated'))
        self.write_symbols(self.tree, rows)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.verify()

    def test_missing_import_namespace_is_rejected(self):
        panel = link.PANELS[0]
        record = copy.deepcopy(self.records[panel])
        del record['modinfo']['import_ns']
        self.compile_module(self.tree, panel, record)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'missing import namespace'):
            self.verify()

    def test_real_mdp_duplicate_owner_shape_remains_fatal_even_with_matching_crcs(self):
        name = 'mediatek-drm'
        record = copy.deepcopy(self.records[name])
        record['imports']['mdp_set_resource_callback'] = '0x2811d5f8'
        self.compile_module(self.tree, name, record)
        self.write_hashes(self.tree)
        rows = copy.deepcopy(self.symbols)
        for provider in ('cmdq_helper_inf', 'mdp_drv_dummy'):
            rows.append({'symbol': 'mdp_set_resource_callback', 'crc': '0x2811d5f8',
                         'provider': 'kernel_device_modules-6.6/drivers/misc/mediatek/mdp/' + provider,
                         'namespace': ''})
        self.write_symbols(self.tree, rows)
        with self.assertRaisesRegex(ValueError, 'ambiguous.*mdp_set_resource_callback') as failure:
            self.verify()
        self.assertIn('cmdq_helper_inf', str(failure.exception))
        self.assertIn('mdp_drv_dummy', str(failure.exception))
        self.assertIn('0x2811d5f8', str(failure.exception))

    def test_real_hyphenated_dependency_names_match_normalized_module_identities(self):
        for panel in link.PANELS:
            record = copy.deepcopy(self.records[panel])
            record['modinfo']['depends'] = ','.join(sorted(set(link.CONTRACT.values())))
            self.compile_module(self.tree, panel, record)
        self.write_hashes(self.tree)
        self.assertTrue(self.verify()['passed'])

    def test_panel_dependency_and_required_provider_import_are_rejected_when_missing(self):
        panel = link.PANELS[0]
        record = copy.deepcopy(self.records[panel])
        record['modinfo']['depends'] = 'mtk_panel_ext'
        self.compile_module(self.tree, panel, record)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'missing dependency'):
            self.verify()
        record = copy.deepcopy(self.records[panel])
        del record['imports']['nvt_panel_vdd_recover']
        self.compile_module(self.tree, panel, record)
        self.write_hashes(self.tree)
        with self.assertRaisesRegex(ValueError, 'missing provider import'):
            self.verify()


if __name__ == '__main__':
    unittest.main(verbosity=2)
