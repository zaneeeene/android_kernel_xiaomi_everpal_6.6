#!/usr/bin/env python3
"""Validate pinned K16A stock sources, board contract and panel-port blockers."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/stock/k16a-panels'
API = ROOT / 'evidence/k16a-panel-api'
STOCK_DTS = ROOT / 'evidence/stock/arch/arm64/boot/dts/mediatek'
EXPECTED_STOCK = 'b11b1d0b968ed95f2495e568b6c098bf92dcb18d'
EXPECTED_BSP = '90d36c202436b76a981af879832a8bf0f5e51291'
VARIANTS = {
    'panel-k16a-36-02-0a-vdo.c': {
        'driver': 'tianma', 'init_function': 'tianma_panel_init',
        'compatible': 'k16a_36_02_0a_vdo,lcm',
        'reg': 0, 'vsa': 4, 'vbp': 16, 'init_only': ('0x3B', '0xC1', '0xC2'),
        'init_commands': 38,
    },
    'panel-k16a-42-02-0b-vdo.c': {
        'driver': 'csot', 'init_function': 'csot_panel_init',
        'compatible': 'k16a_42_02_0b_vdo,lcm',
        'reg': 1, 'vsa': 8, 'vbp': 12, 'init_only': ('0xC0',),
        'init_commands': 32,
    },
}
NAMESPACE = 'VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver'


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def stock_panel_function(source, name):
    match = re.search(r'(?m)^static void ' + re.escape(name) +
                      r'\([^;]*?\)\s*\{.*?^\}', source, re.S)
    if not match:
        raise AssertionError('Missing pinned stock panel function: ' + name)
    return match.group(0)


def panel_commands(source, driver):
    commands = re.findall(r'(?m)^[ \t]*' + re.escape(driver) +
                          r'_dcs_write_seq_static\(ctx,(.*?)\);', source, re.S)
    return [re.sub(r'\s+', '', item) for item in commands]


def panel_node(dts, compatible):
    matches = re.findall(r'(?m)^\tpanel\d+: panel\d+@\d+\s*\{(.*?)^\t\};', dts, re.S)
    rows = [row for row in matches if f'compatible = "{compatible}";' in row]
    if len(rows) != 1:
        raise AssertionError(f'Expected one {compatible} panel node, got {len(rows)}')
    return rows[0]


def audit():
    manifest = json.loads((EVIDENCE / 'sources.json').read_text())
    api_manifest = json.loads((API / 'sources.json').read_text())
    api_sources = []
    for entry in api_manifest['sources']:
        data = (ROOT / entry['local']).read_bytes()
        if (len(data) != entry['bytes'] or git_blob(data) != entry['git_blob'] or
                hashlib.sha256(data).hexdigest() != entry['sha256']):
            raise AssertionError('Matched BSP/API evidence differs from its pinned source: ' +
                                 entry['path'])
        api_sources.append({
            'repository': entry['repository'], 'revision': entry['revision'],
            'path': entry['path'], 'git_blob': entry['git_blob'],
            'sha256': entry['sha256'],
        })
    report = {
        'passed': True,
        'stock_revision': manifest['revision'],
        'stock_file_blobs': {entry['path']: entry['git_blob'] for entry in manifest['files']},
        'matched_api_sources': api_sources,
        'variants': {},
        'board_contract': {},
        'port_blockers': [],
        'hardware_or_boot_validated': False,
    }
    configs = (API / 'bsp/Kconfig').read_text()
    makefile = (API / 'bsp/Makefile').read_text()
    extension = (API / 'bsp/mtk_panel_ext.h').read_text()
    stock_notifier = (API / 'stock/drm_notifier_odm.h').read_text()
    bsp_touch_notifier = (ROOT / 'drivers/nt36672c/mtk_disp_notify.h').read_text()
    for name, variant in VARIANTS.items():
        source = (EVIDENCE / name).read_bytes()
        text = source.decode()
        init = panel_commands(stock_panel_function(text, variant['init_function']),
                              variant['driver'])
        ident = next(entry for entry in manifest['files'] if entry['local'].endswith(name))
        report['variants'][variant['compatible']] = {
            'git_blob': git_blob(source),
            'sha256': hashlib.sha256(source).hexdigest(),
            'driver_variant': variant['driver'],
            'dcs_init_command_count': len(init),
            'advertised_refresh_rates_hz': sorted({int(value) for value in
                re.findall(r'\.vrefresh\s*=\s*(\d+)', text)}),
            'vsa': variant['vsa'], 'vbp': variant['vbp'],
        }
        if report['variants'][variant['compatible']]['git_blob'] != ident['git_blob']:
            raise AssertionError('Stock panel content no longer matches its pinned Git blob')
        if not (f'.compatible = "{variant["compatible"]}"' in text):
            raise AssertionError('Stock panel compatible does not match the audited variant')
        for required in ('DRM_PANEL_K16A_' + ('36_02_0A' if variant['reg'] == 0 else '42_02_0B') + '_VDO',):
            if required in configs or required in makefile:
                raise AssertionError('The recorded base unexpectedly contains K16A build integration')
        if not init:
            raise AssertionError('No DCS initialization sequence captured')
        for command in variant['init_only']:
            if not any(command in item for item in init):
                raise AssertionError(f'Variant-specific source command is missing: {command}')
        for removed in ('<drm/drmP.h>', '<drm/drm_notifier_odm.h>',
                        '../mediatek/mtk_panel_ext.h', 'lcm_cust_common.h',
                        'extern struct nvt_ts_data *ts;',
                        'extern bool g_trigger_disp_esd_recovery;'):
            if removed not in text:
                raise AssertionError(f'Expected stock dependency was not found: {removed}')
        if 'drm_notifier_call_chain' not in text or 'drm_panel_notifier_call_chain' not in text:
            raise AssertionError('Stock panel blank-notifier call sites were not captured')
        if 'struct mtk_panel_params' not in extension or 'mtk_panel_ext_create' not in extension:
            raise AssertionError('Pinned BSP panel-extension API evidence is incomplete')
        if 'drm_notifier_call_chain' in bsp_touch_notifier or 'drm_panel_notifier_call_chain' in bsp_touch_notifier:
            raise AssertionError('The BSP touch-notifier header unexpectedly matches the old stock notifier API')
        if NAMESPACE in bsp_touch_notifier:
            raise AssertionError('VFS module namespace leaked into unrelated display evidence')
    for board in ('evergo.dts', 'evergreen.dts'):
        dts = (STOCK_DTS / board).read_text()
        nodes = {}
        for variant, expected in VARIANTS.items():
            node = panel_node(dts, expected['compatible'])
            for resource in ('pm-enable-gpios = <&pio 136 0>;',
                             'lcm-bl-enable-gpios = <&pio 87 0>;',
                             'reset-gpios = <&pio 86 0>;',
                             'bias-gpios = <&pio 137 0>,\n\t\t\t<&pio 138 0>;',
                             'lcd_dvdd-supply = <&mt_pmic_vcn13_ldo_reg>;'):
                if resource not in node:
                    raise AssertionError(f'{board} {expected["compatible"]}: missing {resource}')
            if f'reg = <{expected["reg"]}>;' not in node:
                raise AssertionError(f'{board} {expected["compatible"]}: panel reg changed')
            nodes[expected['compatible']] = {
                'panel_reg': expected['reg'], 'reset_gpio': 86,
                'pm_enable_gpio': 136, 'backlight_enable_gpio': 87,
                'bias_gpios': [137, 138], 'dvdd_supply': 'mt_pmic_vcn13_ldo_reg',
            }
        report['board_contract'][board] = nodes
    report['port_blockers'] = [
        'Neither K16A config symbol nor panel object is integrated in the pinned BSP panel Kconfig/Makefile.',
        'Stock per-panel DRM and ODM notifier APIs differ from the matched MTK blocking display notifier API.',
        'Both stock panels directly dereference the touchscreen-global ts object and call panel-dead/recovery hooks whose providers need mapping.',
        'The stock panels depend on LM36273 helper/backlight ownership and panel-dead/NT36672C recovery hooks that need matched 6.6 providers.',
        'The stock DVDD helper has an uninitialized return accumulator; it must be repaired without discarding the 1.3 V resource contract.',
        'The two panels share most timing/power code but have distinct DCS initialization tables and porch timing; do not collapse them or choose one by guess.',
    ]
    return report


class K16APanelSourceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        cls.report = audit()

    def test_stock_manifest_matches_the_locked_evergo_source(self):
        lock = json.loads((ROOT / 'sources.lock.json').read_text())['stock']
        self.assertEqual(self.manifest['repository'].split('/')[-1], 'kernel_xiaomi_evergo')
        self.assertEqual(self.manifest['revision'], EXPECTED_STOCK)
        self.assertEqual(lock['revision'], self.manifest['revision'])
        self.assertEqual(len(self.manifest['files']), 2)
        for entry in self.manifest['files']:
            data = (ROOT / entry['local']).read_bytes()
            self.assertEqual(git_blob(data), entry['git_blob'])
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry['sha256'])

    def test_matched_panel_api_sources_match_their_pinned_blobs(self):
        stock_sources = [entry for entry in self.report['matched_api_sources']
                         if entry['repository'].endswith('kernel_xiaomi_evergo')]
        bsp_sources = [entry for entry in self.report['matched_api_sources']
                       if entry['repository'].endswith('android_kernel_xiaomi_everpal_6.6')]
        self.assertEqual(len(stock_sources), 3)
        self.assertEqual({entry['revision'] for entry in stock_sources}, {EXPECTED_STOCK})
        self.assertEqual(len(bsp_sources), 5)
        self.assertIn('kernel_device_modules-6.6/Kbuild',
                      {entry['path'] for entry in bsp_sources})
        self.assertEqual({entry['revision'] for entry in bsp_sources}, {EXPECTED_BSP})

    def test_both_panel_compatible_strings_are_distinct_and_stock_owned(self):
        self.assertEqual(set(self.report['variants']), {
            'k16a_36_02_0a_vdo,lcm', 'k16a_42_02_0b_vdo,lcm'})
        self.assertEqual(self.report['variants']['k16a_36_02_0a_vdo,lcm']['vsa'], 4)
        self.assertEqual(self.report['variants']['k16a_42_02_0b_vdo,lcm']['vsa'], 8)

    def test_variant_dcs_tables_and_all_three_refresh_modes_are_preserved(self):
        for variant in self.report['variants'].values():
            self.assertEqual(variant['advertised_refresh_rates_hz'], [50, 60, 90])
        for config in VARIANTS.values():
            variant = self.report['variants'][config['compatible']]
            self.assertEqual(variant['dcs_init_command_count'], config['init_commands'])
        self.assertEqual(self.report['variants']['k16a_36_02_0a_vdo,lcm']['vbp'], 16)
        self.assertEqual(self.report['variants']['k16a_42_02_0b_vdo,lcm']['vbp'], 12)

    def test_both_stock_device_trees_agree_on_each_panel_power_resource(self):
        for board in ('evergo.dts', 'evergreen.dts'):
            self.assertEqual(len(self.report['board_contract'][board]), 2)
            for node in self.report['board_contract'][board].values():
                self.assertEqual(node['reset_gpio'], 86)
                self.assertEqual(node['pm_enable_gpio'], 136)
                self.assertEqual(node['bias_gpios'], [137, 138])

    def test_matched_bsp_has_not_silently_added_unvalidated_panel_selections(self):
        self.assertNotIn('k16a', (API / 'bsp/Kconfig').read_text().lower())
        self.assertNotIn('k16a', (API / 'bsp/Makefile').read_text().lower())
        self.assertGreaterEqual(len(self.report['port_blockers']), 5)


if __name__ == '__main__':
    result = unittest.main(verbosity=2, exit=False)
    if not result.result.wasSuccessful():
        raise SystemExit(1)
    print(json.dumps(audit(), indent=2))
