#!/usr/bin/env python3
"""Verify the retained ARM64 LM36273 ELF against its real Kbuild symbol tables."""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = {
    'lm36273_set_panel_variant', 'lm36273_bl_bias_conf', 'lm36273_bias_enable',
    'lm36273_brightness_set', 'hbm_brightness_set', 'hbm_brightness_get',
    'lcm_get_cur_level', 'lm36273_get_white_point',
}
MODULE = Path('out/drivers/lm36273-everpal/lm36273-everpal.ko')


def load_script(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(directory, revision):
    capture = load_script('lm36273_elf', 'capture-bsp-module-elf.py')
    audit = load_script('lm36273_tables', 'audit-bsp-module-evidence.py')
    require((directory / 'orchestration-revision.txt').read_text().strip() == revision,
            'Provider build revision differs from the requested checkpoint')
    ack = json.loads((ROOT / 'sources.lock.json').read_text())['ack']['revision']
    require((directory / 'source-revision.txt').read_text().strip() == ack,
            'Provider was not built against the pinned ACK source')
    data = (directory / MODULE).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    require((directory / 'lm36273-module.sha256').read_text().split() == [digest, str(MODULE)],
            'Module hash or recorded path differs')
    elf = capture.inspect_elf(data)
    require(elf['machine'] == 183, 'Module is not AArch64')
    require(elf['modinfo'].get('name') == ['lm36273_everpal'], 'Unexpected module identity')
    require(len(elf['modinfo'].get('vermagic', [])) == 1, 'Missing or ambiguous vermagic')
    aliases = elf['modinfo'].get('alias', [])
    require('i2c:I2C_LCD_BIAS' in aliases and
            any('mediatek,i2c_lcd_bias' in alias for alias in aliases),
            'Stock I2C/DT match metadata is absent')
    table = audit.read_symbols(directory / MODULE.parent / 'Module.symvers')
    require(len(table) == len(EXPORTS) and {row['symbol'] for row in table} == EXPORTS,
            'Unexpected provider export contract')
    require(all(Path(row['provider']).name == 'lm36273-everpal' for row in table),
            'Provider symbol table contains another module')
    require(set(elf['exported_symbols']) == EXPORTS and
            elf['export_crcs'] == {row['symbol']: row['crc'] for row in table},
            'Provider ELF exports/CRCs differ from its Kbuild table')
    owners = defaultdict(list)
    for row in audit.read_symbols(directory / 'out/Module.symvers'):
        owners[row['symbol']].append(row)
    require(not (EXPORTS & owners.keys()), 'Provider duplicates a baseline kernel export')
    for name, binding in elf['undefined_symbols'].items():
        if binding == 'global':
            require(len(owners[name]) == 1, 'Strong import has no unique kernel owner: ' + name)
            require(name in elf['import_versions'], 'Strong import has no modversion: ' + name)
    for name, crc in elf['import_versions'].items():
        require(len(owners[name]) == 1 and owners[name][0]['crc'] == crc,
                'Import CRC differs from the matching kernel: ' + name)
        namespace = owners[name][0].get('namespace')
        if namespace:
            require(namespace in elf['modinfo'].get('import_ns', []),
                    'Required import namespace is absent: ' + name)
    config = (directory / 'resolved.config').read_text().splitlines()
    require('CONFIG_MODVERSIONS=y' in config and 'CONFIG_CFI_CLANG=y' in config and
            'CONFIG_WERROR=y' in config, 'Required strict baseline settings differ')
    return {
        'passed': True, 'source_revision': revision, 'ack_revision': ack,
        'module_sha256': digest, 'architecture': 'AArch64',
        'vermagic': elf['modinfo']['vermagic'][0], 'export_crcs': elf['export_crcs'],
        'checked_import_modversions': len(elf['import_versions']),
        'signature': elf['signature'], 'module_load_validated': False,
        'panel_bsp_dt_boot_or_hardware_validated': False,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, args.revision), indent=2))
