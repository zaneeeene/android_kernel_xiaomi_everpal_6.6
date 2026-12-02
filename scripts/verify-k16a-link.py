#!/usr/bin/env python3
"""Verify selected K16A modules and actual provider/import CRC ownership."""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PANELS = ('panel-k16a-36-02-0a-vdo', 'panel-k16a-42-02-0b-vdo')
MODULES = set(PANELS) | {'mediatek-drm', 'mtk_disp_notify', 'mtk_panel_ext',
                         'hardware_info', 'xiaomi_touch', 'nt36672c-everpal', 'lm36273-everpal'}
CONTRACT = {
    'mtk_disp_panel_recovery_state': 'mediatek-drm',
    'nvt_panel_gesture_enabled': 'nt36672c-everpal',
    'nvt_panel_bootloader_reset': 'nt36672c-everpal',
    'nvt_panel_vdd_recover': 'nt36672c-everpal',
    'lm36273_set_panel_variant': 'lm36273-everpal',
    'lm36273_bl_bias_conf': 'lm36273-everpal',
    'lm36273_bias_enable': 'lm36273-everpal',
    'lm36273_brightness_set': 'lm36273-everpal',
    'hardwareinfo_set_prop': 'hardware_info',
    'mtk_panel_ext_create': 'mtk_panel_ext',
    'mtk_panel_detach': 'mtk_panel_ext',
    'mtk_panel_remove': 'mtk_panel_ext',
    'find_panel_ext': 'mtk_panel_ext',
    'find_panel_ctx': 'mtk_panel_ext',
}


def load(filename):
    spec = importlib.util.spec_from_file_location(filename.replace('-', '_'), ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalized(name):
    return name.replace('-', '_')


def verify(directory, revision):
    capture, audit = load('capture-bsp-module-elf.py'), load('audit-bsp-module-evidence.py')
    require((directory / 'module-orchestration-revision.txt').read_text().strip() == revision,
            'K16A source revision mismatch')
    phases = json.loads((directory / 'module-phase-results.json').read_text())
    require(all(phases.get(name) == 0 for name in ('kernel_image_and_core_modules',
                'bsp_device_modules', 'hardware_info_module', 'nt36672c_module')), 'A required build phase failed')
    config = set((directory / 'resolved.config').read_text().splitlines())
    for name in ('DRM_PANEL_K16A_36_02_0A_VDO', 'DRM_PANEL_K16A_42_02_0B_VDO',
                 'EVERPAL_LM36273', 'EVERPAL_NT36672C', 'EVERPAL_HARDWARE_INFO'):
        require('CONFIG_' + name + '=m' in config, 'Missing resolved K16A/provider selection: ' + name)
    require((directory / 'module-final.config').read_bytes() == (directory / 'resolved.config').read_bytes(),
            'Final BSP configuration differs from the resolved build checkpoint')
    records, hashes = {}, {}
    for path in (directory / 'panel-module-link-evidence').glob('*.ko'):
        require(not path.is_symlink(), 'Module is a symbolic link')
        data = path.read_bytes()
        records[path.stem] = capture.inspect_elf(data)
        hashes[path.name] = hashlib.sha256(data).hexdigest()
    require(set(records) == MODULES, 'Incomplete K16A/provider module group')
    retained = {}
    for line in (directory / 'panel-module-link-objects.sha256').read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        name = Path(name).name
        require(name not in retained, 'Duplicate retained module hash')
        retained[name] = digest
    require(hashes == retained, 'K16A module hashes differ')
    owners = defaultdict(list)
    for table in ('Module.symvers', 'device-Module.symvers'):
        for row in audit.read_symbols(directory / table):
            owners[row['symbol']].append(row)
    versions, imports, bindings = set(), 0, []
    for name, record in records.items():
        require(record['machine'] == 183, 'Non-AArch64 module: ' + name)
        require(record['modinfo'].get('name') == [normalized(name)], 'Module identity differs: ' + name)
        version = record['modinfo'].get('vermagic', [])
        require(len(version) == 1, 'Missing module vermagic: ' + name)
        versions.add(version[0])
        expected = {symbol: row['crc'] for symbol, rows in owners.items() for row in rows
                    if normalized(Path(row['provider']).name) == normalized(name)}
        require(set(record['exported_symbols']) == set(expected) and record['export_crcs'] == expected,
                'ELF exports/CRCs do not match Kbuild: ' + name)
        for symbol, crc in record['import_versions'].items():
            require(len(owners[symbol]) == 1 and owners[symbol][0]['crc'] == crc,
                    f'{name}: missing/ambiguous/mismatched export for {symbol}; '
                    f'import CRC {crc}; retained owners: ' +
                    json.dumps(owners[symbol], sort_keys=True))
            namespace = owners[symbol][0]['namespace']
            require(not namespace or namespace in record['modinfo'].get('import_ns', []),
                    f'{name}: missing import namespace for {symbol}')
            imports += 1
        for symbol, kind in record['undefined_symbols'].items():
            require(kind != 'global' or symbol in record['import_versions'],
                    f'{name}: unversioned strong import {symbol}')
    require(len(versions) == 1, 'Mixed module vermagic')
    for name in PANELS:
        record = records[name]
        for symbol, provider in CONTRACT.items():
            require(record['undefined_symbols'].get(symbol) == 'global', f'{name}: missing provider import {symbol}')
            require(owners[symbol][0]['crc'] == records[provider]['export_crcs'].get(symbol),
                    f'{name}: provider ELF CRC differs for {symbol}')
            dependencies = {normalized(item) for item in
                            record['modinfo'].get('depends', [''])[0].split(',')}
            require(normalized(provider) in dependencies, f'{name}: missing dependency {provider}')
            bindings.append({'panel': name, 'symbol': symbol, 'provider': provider,
                             'crc': record['import_versions'][symbol]})
    return {'passed': True, 'source_revision': revision, 'module_count': len(records),
            'vermagic': next(iter(versions)), 'module_sha256': hashes,
            'checked_import_modversions': imports, 'panel_provider_bindings': bindings,
            'required_everpal_coverage_result': phases['everpal_coverage'],
            'modules_with_signature_trailer': [name for name, row in records.items() if row['signature']['trailer_present']],
            'module_load_set_validated': False, 'dt_boot_or_hardware_validated': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, args.revision), indent=2))
