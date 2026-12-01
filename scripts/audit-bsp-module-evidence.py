#!/usr/bin/env python3
"""Audit retained BSP link/order/export evidence without claiming loadability.

Repeated symbol names are preserved as collisions, never collapsed into a
single provider. By default successful evidence extraction exits zero, even
when the load set is unsafe; --require-unique-exports makes collisions fatal.
No modules are built, changed, loaded, dropped or assigned to everpal hardware.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
DEVICE = 'kernel_device_modules-6.6'
COMPARE_FILES = (
    'source-revision.txt', 'resolved.config', 'requested.config', 'compiler.txt',
    'layout-repairs.patch', 'build-repairs.patch', 'everpal-coverage.log',
    'Module.symvers', 'modules.order',
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical_path(path, context):
    parts = path.split('/')
    require(path and not path.startswith('/') and '\\' not in path and
            '..' not in parts and all(parts),
            f'{context}: malformed relative path {path!r}')
    canonical = '/'.join(part for part in parts if part != '.')
    require(bool(canonical), f'{context}: empty canonical path')
    return canonical


def read_symbols(path):
    rows = []
    identities = set()
    for number, line in enumerate(path.read_text().splitlines(), 1):
        fields = line.split('\t')
        require(len(fields) == 5, f'{path}:{number}: expected five fields')
        crc, symbol, provider, export_type, namespace = fields
        require(re.fullmatch(r'0x[0-9a-f]{8}', crc) is not None,
                f'{path}:{number}: malformed CRC')
        require(bool(symbol and provider) and
                export_type in ('EXPORT_SYMBOL', 'EXPORT_SYMBOL_GPL'),
                f'{path}:{number}: invalid symbol, provider or export type')
        provider = canonical_path(provider, f'{path}:{number}')
        fields[2] = provider
        identity = (symbol, provider)
        require(identity not in identities,
                f'{path}:{number}: same owner repeats an export')
        identities.add(identity)
        rows.append(dict(zip(('crc', 'symbol', 'provider', 'export_type',
                              'namespace'), fields)))
    require(bool(rows), f'{path}: empty export table')
    return rows


def index_symbols(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row['symbol']].append(row)
    return groups


def source_evidence():
    directory = ROOT / 'evidence/module-export-audit/ack'
    manifest = json.loads((directory / 'sources.json').read_text())
    ack = json.loads((ROOT / 'sources.lock.json').read_text())['ack']
    require(manifest['revision'] == ack['revision'], 'ACK source pin drift')
    require(manifest['repository'] == 'aosp-mirror/kernel_common',
            'Unexpected ACK source repository')
    sources = {}
    for entry in manifest['files']:
        data = (directory / entry['path']).read_bytes()
        digest = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        require(digest == entry['blob'], 'Source blob mismatch: ' + entry['path'])
        sources[entry['path']] = data.decode()
    guards = {
        'scripts/mod/modpost.c': (
            'if (s && (!external_module || s->module->is_vmlinux || s->module == mod))',
            "exported twice. Previous export was in",
        ),
        'kernel/module/main.c': (
            'static int verify_exported_symbols(struct module *mod)',
            'if (find_symbol(&fsa))', 'exports duplicate symbol',
            'return -ENOEXEC;', 'err = verify_exported_symbols(mod);',
        ),
    }
    locations = {}
    for path, fragments in guards.items():
        locations[path] = {}
        for fragment in fragments:
            source = sources[path]
            require(fragment in source, f'Missing source guard: {path}: {fragment}')
            locations[path][fragment] = source[:source.index(fragment)].count('\n') + 1
    return {'repository': manifest['repository'], 'revision': manifest['revision'],
            'files': manifest['files'], 'source_locations': locations,
            'bsp_source_verification': manifest['bsp_source_verification'],
            'interpretation': [
                'External modpost does not reject duplicate exports owned by different non-vmlinux modules',
                'The loader rejects a duplicate export found in the running kernel or another module',
                'This is pinned-source inspection, not module loading or hardware validation',
            ]}


def audit(directory, previous=None):
    core = read_symbols(directory / 'Module.symvers')
    device = read_symbols(directory / DEVICE / 'Module.symvers')
    core_names, device_names = index_symbols(core), index_symbols(device)
    order = (directory / DEVICE / 'modules.order').read_text().splitlines()
    require(bool(order), 'Device build order is empty')
    require(all(path.startswith(DEVICE + '/') and path.endswith('.o') for path in order),
            'Unexpected device build-order path or suffix')
    order = [canonical_path(path, 'Device build order') for path in order]
    require(len(order) == len(set(order)),
            'Device build order contains duplicate canonical paths')
    log = (directory / 'build-device-modules.log').read_text()
    links = [canonical_path(path, 'Device module link') for path in
             re.findall(r'^\s*LD \[M\]\s+(\S+\.ko)\s*$', log, re.M)]
    require(len(links) == len(set(links)), 'Duplicate .ko link records')
    require({path[:-2] + '.ko' for path in order} == set(links),
            'Device build order and .ko link records disagree')
    require({row['provider'] + '.o' for row in device} <= set(order),
            'Device export owner missing from device build order')
    retained_binaries = [path for path in links if (directory / path).is_file()]
    collisions = []
    for symbol in sorted(set(core_names) | set(device_names)):
        owners = core_names.get(symbol, []) + device_names.get(symbol, [])
        if len(owners) > 1:
            collisions.append({'symbol': symbol, 'owners': owners,
                               'different_crcs': len({row['crc'] for row in owners}) > 1,
                               'different_export_types': len({row['export_type'] for row in owners}) > 1,
                               'different_namespaces': len({row['namespace'] for row in owners}) > 1})
    pairs = defaultdict(list)
    for item in collisions:
        for left, right in combinations(item['owners'], 2):
            pairs[tuple(sorted((left['provider'], right['provider'])))].append(item['symbol'])
    expected_exports = {
        'get_project': 'oplus_projectinfo/oplus_bsp_boot_projectinfo',
        'is_project': 'oplus_projectinfo/oplus_bsp_boot_projectinfo',
        'get_PCB_Version': 'oplus_projectinfo/oplus_bsp_boot_projectinfo',
        'get_eng_version': 'oplus_projectinfo/oplus_bsp_boot_projectinfo',
        'serial_no': 'cmdline_parser/oplusboot',
        'build_variant': 'cmdline_parser/buildvariant',
    }
    exports = []
    for symbol, suffix in expected_exports.items():
        owners = device_names.get(symbol, [])
        require(len(owners) == 1 and owners[0]['provider'] ==
                DEVICE + '/drivers/soc/oplus/boot/' + suffix,
                'Missing or ambiguous genuine project/parser export: ' + symbol)
        exports.append(owners[0])
    warnings = {}
    for name in ('build-kernel.log', 'build-device-modules.log'):
        records = []
        for line in (directory / name).read_text().splitlines():
            if 'warning:' in line:
                option = re.search(r'\[(-W[^\]]+)\]', line)
                records.append({'diagnostic': line,
                                'option': option[1] if option else None})
        warnings[name] = {
            'warning_line_count': len(records),
            'by_option': dict(sorted(Counter(row['option'] or 'unclassified'
                                            for row in records).items())),
            'warnings': records,
        }
    phase = json.loads((directory / 'phase-results.json').read_text())
    mode = json.loads((directory / 'diagnostic-mode.json').read_text())
    pinned_checks = source_evidence()
    source_revision = (directory / 'source-revision.txt').read_text().strip()
    source_verification = json.loads(
        (directory / 'source-verification.json').read_text())
    expected_files = {row['path']: row['blob']
                      for row in json.loads((ROOT / 'evidence/module-export-audit/'
                                             'ack/sources.json').read_text())['files']}
    require(source_verification['revision'] == source_revision and
            source_verification['repository'] ==
            pinned_checks['bsp_source_verification']['repository'] and
            source_verification['verified_against'] == {
                'repository': pinned_checks['repository'],
                'revision': pinned_checks['revision']} and
            source_verification['matching_files'] ==
            pinned_checks['bsp_source_verification']['matching_files'] and
            source_verification['file_blobs'] == expected_files and
            source_verification['unpatched_head_verified'],
            'Retained module-loader files do not match the pinned source verification')
    report = {
        'phase_results': phase, 'diagnostic_mode': mode,
        'source_revision': source_revision,
        'source_verification': source_verification,
        'linked_device_module_count': len(links),
        'device_build_order_count': len(order),
        'device_export_row_count': len(device),
        'device_unique_export_names': len(device_names),
        'core_export_row_count': len(core),
        'core_unique_export_names': len(core_names),
        'core_device_shared_export_names': sorted(set(core_names) & set(device_names)),
        'colliding_symbol_name_count': len(collisions),
        'colliding_symbol_names_with_different_crcs': sum(item['different_crcs'] for item in collisions),
        'colliding_module_pair_count': len(pairs),
        'export_collisions': collisions,
        'module_pair_collisions': [
            {'providers': list(pair), 'symbols': symbols}
            for pair, symbols in sorted(pairs.items())
        ],
        'genuine_provider_and_parser_exports': exports,
        'device_error_or_modpost_warning_lines': [
            line for line in log.splitlines() if re.search(
                r'\berror:|\bERROR:|WARNING: modpost:|section mismatch|suppressed.*unresolved',
                line, re.I)
        ],
        'coverage_mismatch_count': len(re.findall(
            r'^CONFIG_', (directory / 'everpal-coverage.log').read_text(), re.M)),
        'policy_audit_matches_preserved_host_report': (
            (directory / 'project-provider-policy-report.json').read_bytes() ==
            (ROOT / 'evidence/project-policy-audit/provider-policy-report.json').read_bytes()),
        'warning_line_counts': {name: data['warning_line_count'] for name, data in warnings.items()},
        'artifact_scope': {
            'core_symbol_table': True, 'device_symbol_table': True,
            'device_build_order': True,
            'retained_device_module_binary_count': len(retained_binaries),
            'all_linked_device_modules_retained': len(retained_binaries) == len(links),
        },
        'pinned_ack_export_checks': pinned_checks,
        'load_set_validated': False,
        'limitations': [
            'Link success and retained tables are not proof of package or module loadability',
            'modules.order records build order and is not a validated device load order',
            'Module ELF imports, dependencies, actual linked ABI, signatures and loading are unvalidated',
            'CRC differences identify conflicting export records, not a complete type/implementation audit',
            'A same-CRC duplicate still needs distinct module ownership; it is not safe for simultaneous loading',
            'No driver is excluded, disabled, replaced or assigned to everpal hardware by this audit',
            'No charging-policy mapping, device boot or hardware functionality is validated',
        ],
    }
    if previous is not None:
        report['identical_to_previous'] = {
            name: (directory / name).read_bytes() == (previous / name).read_bytes()
            for name in COMPARE_FILES
        }
        report['linked_device_module_set_matches_previous'] = set(links) == set(
            (previous / 'linked-device-modules.txt').read_text().splitlines())
    return report, warnings, links


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--compare', type=Path)
    parser.add_argument('--write-reports', action='store_true',
                        help='Write audit, warning inventory and module-link list into the evidence directory')
    parser.add_argument('--require-unique-exports', action='store_true',
                        help='Exit 1 if any repeated export name exists')
    args = parser.parse_args()
    report, warnings, links = audit(args.evidence, args.compare)
    if args.write_reports:
        for name, content in (('module-evidence-audit.json', report),
                              ('build-warnings.json', warnings)):
            (args.evidence / name).write_text(json.dumps(content, indent=2) + '\n')
        (args.evidence / 'linked-device-modules.txt').write_text('\n'.join(links) + '\n')
    print('Evidence extraction complete: ' + json.dumps({
        key: report[key] for key in (
            'phase_results', 'linked_device_module_count', 'device_build_order_count',
            'device_export_row_count', 'device_unique_export_names',
            'colliding_symbol_name_count', 'colliding_symbol_names_with_different_crcs',
            'colliding_module_pair_count', 'load_set_validated')
    }))
    if args.require_unique_exports and report['colliding_symbol_name_count']:
        raise SystemExit('Module set fails export uniqueness; preserve the collision inventory')


if __name__ == '__main__':
    main()
