#!/usr/bin/env python3
"""Independently inspect retained touch/provider ELFs, without claiming loadability."""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = {
    'mtk_disp_request_esd_recovery': 'mediatek-drm',
    'mtk_disp_notifier_register': 'mtk_disp_notify',
    'mtk_disp_notifier_unregister': 'mtk_disp_notify',
    'hardwareinfo_set_prop': 'hardware_info',
    'get_xiaomi_touch_class': 'xiaomi_touch',
    'update_palm_sensor_value': 'xiaomi_touch',
    'xiaomitouch_register_modedata': 'xiaomi_touch',
    'xiaomitouch_unregister_modedata': 'xiaomi_touch',
}
CLIENT = 'nt36672c-everpal'
NAMESPACED_IMPORTS = {
    'filp_open': 'VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver',
    'kernel_write': 'VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver',
}


def load_script(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalized(name):
    return name.replace('-', '_')


def verify_records(records, symbols):
    """Compare parsed actual ELF records with every retained export owner."""
    require(set(records) == set(CONTRACT.values()) | {CLIENT},
            'Missing or unexpected touch/provider module')
    versions = set()
    owners = defaultdict(list)
    for row in symbols:
        owners[row['symbol']].append(row)
    for name, record in records.items():
        require(record['machine'] == 183, 'Non-AArch64 module: ' + name)
        info = record['modinfo']
        require(len(info.get('vermagic', [])) == 1,
                'Missing or ambiguous vermagic: ' + name)
        versions.add(info['vermagic'][0])
        require(len(info.get('name', [])) == 1 and
                normalized(info['name'][0]) == normalized(name),
                'Unexpected module name: ' + name)
        require(set(record['exported_symbols']) == set(record['export_crcs']),
                'ELF exports lack CRCs: ' + name)
        if name in ('hardware_info', CLIENT):
            continue
        table = {row['symbol']: row['crc'] for row in symbols
                 if normalized(Path(row['provider']).name) == normalized(name)}
        require(table == record['export_crcs'],
                'Provider ELF exports differ from its retained table: ' + name)
    require(len(versions) == 1, 'Mixed provider/client vermagic')
    client = records[CLIENT]
    for name in ('Tp_name', 'g_trigger_disp_esd_recovery'):
        require(name not in client['undefined_symbols'],
                'Unported legacy global import: ' + name)
    imported_namespaces = set(client['modinfo'].get('import_ns', []))
    namespace_bindings = []
    for symbol, namespace in NAMESPACED_IMPORTS.items():
        require(client['undefined_symbols'].get(symbol) == 'global',
                'Required namespaced kernel import is absent: ' + symbol)
        require(symbol in client['import_versions'],
                'Required namespaced import lacks a modversion: ' + symbol)
        candidates = owners[symbol]
        require(len(candidates) == 1 and candidates[0]['provider'] == 'vmlinux',
                'Namespaced kernel import owner is missing or ambiguous: ' + symbol)
        require(candidates[0].get('namespace') == namespace,
                'Kernel export namespace does not match the pinned contract: ' + symbol)
        require(namespace in imported_namespaces,
                'Module does not import required kernel namespace: ' + namespace)
        require(client['import_versions'][symbol] == candidates[0]['crc'],
                'Namespaced kernel import CRC mismatch: ' + symbol)
        namespace_bindings.append({'symbol': symbol, 'namespace': namespace,
                                   'crc': candidates[0]['crc']})
    # Older diagnostic layouts omit the separate matching Module.symvers.
    # Fall back only to the matching ELF, never to the ACK-only provider table.
    hardware = records['hardware_info']
    require(hardware['exported_symbols'] == ['hardwareinfo_set_prop'],
            'Unexpected hardware-info export contract')
    hardware_owners = owners['hardwareinfo_set_prop']
    if hardware_owners:
        require(len(hardware_owners) == 1 and
                Path(hardware_owners[0]['provider']).name == 'hardware_info',
                'Hardware-info export already has a conflicting BSP/core owner')
        require(hardware_owners[0]['crc'] == hardware['export_crcs']['hardwareinfo_set_prop'],
                'Hardware-info ELF differs from its retained table')
    else:
        hardware_owners.append({
            'symbol': 'hardwareinfo_set_prop',
            'crc': hardware['export_crcs']['hardwareinfo_set_prop'],
            'provider': 'drivers/hardware-info-everpal/hardware_info',
            'source': 'matching-provider-ELF',
        })
    dependencies = {normalized(value) for entry in client['modinfo'].get('depends', [])
                    for value in entry.split(',') if value}
    bindings = []
    for symbol, name in CONTRACT.items():
        require(client['undefined_symbols'].get(symbol) == 'global',
                'Required real provider import is absent: ' + symbol)
        require(symbol in client['import_versions'],
                'Required provider import lacks a modversion: ' + symbol)
        candidates = owners[symbol]
        require(len(candidates) == 1 and
                normalized(Path(candidates[0]['provider']).name) == normalized(name),
                'Required provider export is missing or ambiguous: ' + symbol)
        crc = client['import_versions'][symbol]
        require(records[name]['export_crcs'].get(symbol) == crc == candidates[0]['crc'],
                'Provider/import CRC mismatch: ' + symbol)
        require(normalized(records[name]['modinfo']['name'][0]) in dependencies,
                'Required provider missing from module dependencies: ' + name)
        bindings.append({'symbol': symbol, 'provider': name, 'crc': crc,
                         'table_or_ELF_owner': candidates[0]['provider']})
    for symbol, crc in client['import_versions'].items():
        require(any(row['crc'] == crc for row in owners[symbol]),
                'No retained owner matches import CRC: ' + symbol)
    missing = [name for name, binding in client['undefined_symbols'].items()
               if binding == 'global' and not owners[name]]
    require(not missing, 'Strong imports lack retained exports: ' + ', '.join(missing))
    return {
        'passed': True, 'module_count': len(records), 'vermagic': next(iter(versions)),
        'required_provider_bindings': bindings,
        'required_namespace_imports': namespace_bindings,
        'checked_import_modversions': len(client['import_versions']),
        'ambiguous_client_imports': {
            name: owners[name] for name in client['undefined_symbols'] if len(owners[name]) > 1},
        'unresolved_weak_imports': [name for name, binding in client['undefined_symbols'].items()
                                    if binding == 'weak' and not owners[name]],
        'modules_without_signature_trailers': [name for name, row in records.items()
                                               if not row['signature']['trailer_present']],
        'load_set_validated': False, 'boot_or_hardware_validated': False,
    }


def verify(directory, revision):
    capture = load_script('capture_touch_elf', 'capture-bsp-module-elf.py')
    audit = load_script('touch_export_tables', 'audit-bsp-module-evidence.py')
    require((directory / 'module-orchestration-revision.txt').read_text().strip() == revision,
            'Module build source revision differs from requested checkpoint')
    require((directory / 'orchestration-revision.txt').read_text().strip() == revision,
            'Controller build source revision differs from module checkpoint')
    phases = json.loads((directory / 'module-phase-results.json').read_text())
    for name in ('kernel_image_and_core_modules', 'bsp_device_modules',
                 'hardware_info_module', 'nt36672c_module'):
        require(phases.get(name) == 0, 'Build phase did not pass: ' + name)
    records, hashes = {}, {}
    for path in sorted((directory / 'module-link-evidence').glob('*.ko')):
        require(not path.is_symlink(), 'Module is a symbolic link: ' + path.name)
        records[path.stem] = capture.inspect_elf(path.read_bytes())
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    retained = {}
    for line in (directory / 'module-link-objects.sha256').read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        name = Path(filename).name
        require(name not in retained, 'Duplicate module hash: ' + name)
        retained[name] = digest
    require(hashes == retained, 'Retained module hashes or complete file set differ')
    symbols = audit.read_symbols(directory / 'Module.symvers')
    symbols += audit.read_symbols(directory / 'device-Module.symvers')
    hardware_table = directory / 'hardware-info-Module.symvers'
    if hardware_table.is_file():
        symbols += audit.read_symbols(hardware_table)
    report = verify_records(records, symbols)
    report.update(source_revision=revision, module_sha256=hashes, phase_results=phases)
    report['limitations'] = [
        'Required-everpal coverage remains independent of module-link success.',
        'Only the retained touch/provider group is inspected, not a complete load set.',
        'A signature trailer does not establish cryptographic trust.',
        'No module loading, board-DT, boot or hardware test was performed.',
    ]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Retained controller-out directory')
    parser.add_argument('--revision', required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, args.revision), indent=2))


if __name__ == '__main__':
    main()
