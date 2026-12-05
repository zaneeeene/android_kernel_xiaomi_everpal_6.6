#!/usr/bin/env python3
"""Retain actual module ELF evidence without asserting device loadability.

Capture imports, export records, modversions, dependency metadata and signature
trailers. Preserve every possible owner from both symbol tables. No modules are
stripped, signed, loaded, reordered or assigned to everpal hardware.
"""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parent.parent
DEVICE = 'kernel_device_modules-6.6'
TOUCH = DEVICE + '/drivers/input/touchscreen/'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def cstring(data, offset):
    require(0 <= offset < len(data), 'String offset out of bounds')
    end = data.find(b'\0', offset)
    require(end != -1, 'Unterminated ELF string')
    return data[offset:end].decode('utf-8')


def inspect_elf(data):
    require(len(data) >= 64 and data[:7] == b'\x7fELF\x02\x01\x01',
            'Expected ELF64 little-endian module')
    kind, machine = struct.unpack_from('<HH', data, 16)
    require(kind == 1, 'Expected relocatable module ELF')
    table = struct.unpack_from('<Q', data, 40)[0]
    size, count, names_index = struct.unpack_from('<HHH', data, 58)
    require(size == 64 and count > 0 and names_index < count,
            'Unsupported or missing ELF section table')
    require(table >= 64 and table + size * count <= len(data), 'Truncated section table')
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, table + index * size)
                for index in range(count)]

    def section_bytes(row):
        offset, length = row[4:6]
        require(row[1] != 8, 'NOBITS section has no file bytes')
        require(offset + length <= len(data), 'Truncated ELF section')
        return data[offset:offset + length]

    names = section_bytes(sections[names_index])
    named = {}
    unique_names = {'.symtab', '.modinfo', '__versions'}
    for row in sections[1:]:
        name = cstring(names, row[0])
        # ELF does not require section names to be unique.  Relocation
        # sections emitted by the Android toolchain can legitimately share a
        # name, while the sections consumed below must have one unambiguous
        # instance.  Keep the first non-critical section and reject duplicate
        # metadata tables instead of treating harmless .rela.* names as
        # malformed modules.
        if name in named:
            require(name not in unique_names,
                    'Duplicate critical ELF section name: ' + name)
            continue
        named[name] = row
    require('.symtab' in named and '.modinfo' in named, 'Module lacks symtab or modinfo')
    symtab = named['.symtab']
    require(symtab[9] == 24 and symtab[5] % 24 == 0 and symtab[6] < count,
            'Malformed ELF symbol table')
    strings = section_bytes(sections[symtab[6]])
    records = section_bytes(symtab)
    undefined, defined, exports, export_crcs = {}, set(), set(), {}
    for offset in range(0, len(records), 24):
        name_offset, info, _, section, value, _ = struct.unpack_from('<IBBHQQ', records, offset)
        name = cstring(strings, name_offset)
        if not name:
            continue
        binding = info >> 4
        if section == 0 and binding in (1, 2):
            require(name not in undefined, 'Repeated undefined ELF symbol: ' + name)
            undefined[name] = 'weak' if binding == 2 else 'global'
        elif section != 0:
            if binding in (1, 2):
                defined.add(name)
            if name.startswith('__ksymtab_') and (info & 15) in (0, 1):
                export = name.removeprefix('__ksymtab_')
                require(export not in exports, 'Repeated ELF export: ' + export)
                exports.add(export)
            if name.startswith('__crc_'):
                export = name.removeprefix('__crc_')
                require(export not in export_crcs, 'Repeated ELF export CRC: ' + export)
                if section == 0xfff1:
                    crc = value
                else:
                    require(section < count, 'Invalid export CRC section index')
                    raw = section_bytes(sections[section])
                    require(value + 4 <= len(raw), 'Truncated ELF export CRC')
                    crc = struct.unpack_from('<I', raw, value)[0]
                require(crc <= 0xffffffff, 'Invalid absolute export CRC')
                export_crcs[export] = f'0x{crc:08x}'
    modinfo = defaultdict(list)
    for item in section_bytes(named['.modinfo']).split(b'\0'):
        if not item:
            continue
        text = item.decode('utf-8')
        key, separator, value = text.partition('=')
        require(bool(separator and key), 'Malformed .modinfo entry')
        modinfo[key].append(value)
    versions = {}
    if '__versions' in named:
        raw = section_bytes(named['__versions'])
        require(len(raw) % 64 == 0, 'Malformed modversion records')
        for offset in range(0, len(raw), 64):
            crc = struct.unpack_from('<Q', raw, offset)[0]
            name = cstring(raw[offset + 8:offset + 64], 0)
            require(name and name not in versions and crc <= 0xffffffff,
                    'Malformed or duplicate modversion')
            versions[name] = f'0x{crc:08x}'
    require(not any(name.startswith('__version_ext_') for name in named),
            'Extended modversions need a separate parser')
    magic = b'~Module signature appended~\n'
    signature = {'trailer_present': data.endswith(magic),
                 'cryptographically_verified': False}
    if signature['trailer_present']:
        offset = len(data) - len(magic) - 12
        require(offset >= 64, 'Truncated signature trailer')
        algo, hash_id, id_type, signer_len, key_id_len, sig_len = struct.unpack_from(
            '>BBBBB3xI', data, offset)
        require(0 < sig_len <= offset - 64, 'Invalid signature length')
        signature.update(algorithm=algo, hash=hash_id, id_type=id_type,
                         signer_length=signer_len, key_id_length=key_id_len,
                         signature_length=sig_len)
    return {'machine': machine, 'undefined_symbols': dict(sorted(undefined.items())),
            'defined_global_symbols': sorted(defined), 'exported_symbols': sorted(exports),
            'export_crcs': dict(sorted(export_crcs.items())),
            'import_versions': dict(sorted(versions.items())),
            'modinfo': dict(sorted(modinfo.items())), 'signature': signature}


def canonical_provider(provider):
    """Match Kbuild export owners to ELF paths despite internal './' parts."""
    parts = provider.split('/')
    require(provider and not provider.startswith('/') and '\\' not in provider and
            '..' not in parts and all(parts),
            'Malformed symbol provider path: ' + repr(provider))
    canonical = '/'.join(part for part in parts if part != '.')
    require(canonical, 'Empty canonical symbol provider path')
    return canonical


def symbol_tables(out):
    spec = importlib.util.spec_from_file_location(
        'module_evidence', ROOT / 'scripts/audit-bsp-module-evidence.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    owners = defaultdict(list)
    for name in ('Module.symvers', DEVICE + '/Module.symvers'):
        for row in module.read_symbols(out / name):
            row['provider'] = canonical_provider(row['provider'])
            require(row['provider'] not in {item['provider'] for item in owners[row['symbol']]},
                    'Same export owner repeated across symbol tables')
            owners[row['symbol']].append(row)
    return owners


def build_order(path, prefix=None):
    """Read Kbuild paths, accepting harmless internal './' components."""
    rows = path.read_text().splitlines()
    normalized = []
    for name in rows:
        parts = name.split('/')
        require(name and not name.startswith('/') and '\\' not in name and
                '..' not in parts and all(part for part in parts if part != '.'),
                'Malformed build-order path: ' + repr(name))
        canonical = '/'.join(part for part in parts if part != '.')
        require(canonical.endswith('.o') and
                (prefix is None or canonical.startswith(prefix)),
                'Unexpected build-order path: ' + name)
        normalized.append(canonical)
    require(len(normalized) == len(set(normalized)),
            'Duplicate canonical build-order path')
    return normalized


def goodix_contract(modules, owners, aliases):
    by_path = {row['path'].removesuffix('.ko'): row for row in modules}
    current = by_path.get(TOUCH + 'GT9896S/gt9896s')
    legacy = by_path.get(TOUCH + 'legacy_gt9896s/legacy_gt9896s')
    errors = []
    if not current or not legacy:
        return {'passed': False, 'errors': ['Both current and legacy Goodix ELF files are required']}
    for old, new in aliases.items():
        if {row['provider'] for row in owners.get(old, [])} != {current['path'][:-3]}:
            errors.append('Current export missing or ambiguous: ' + old)
        if {row['provider'] for row in owners.get(new, [])} != {legacy['path'][:-3]}:
            errors.append('Legacy export missing or ambiguous: ' + new)
        if old not in current['exported_symbols'] or new in current['defined_global_symbols']:
            errors.append('Unexpected current ELF symbol family: ' + old)
        if new not in legacy['exported_symbols'] or old in legacy['defined_global_symbols']:
            errors.append('Unexpected legacy ELF symbol family: ' + old)
        if old in legacy['undefined_symbols'] or new in current['undefined_symbols']:
            errors.append('Cross-family undefined ELF symbol: ' + old)
    previous = json.loads((ROOT / 'evidence/bsp-diagnostics-9/module-evidence-audit.json').read_text())
    previous_crcs = {row['symbol']: owner['crc']
                     for row in previous['export_collisions']
                     for owner in row['owners']
                     if owner['provider'] == current['path'][:-3]}
    for name in aliases:
        rows = owners.get(name, [])
        if len(rows) != 1 or rows[0]['crc'] != previous_crcs.get(name):
            errors.append('Current Goodix CRC changed or missing: ' + name)
    return {'passed': not errors, 'aliases': aliases, 'errors': errors,
            'current_export_crcs_match_run_9': not any('CRC' in error for error in errors),
            'runtime_validated': False}


def capture(out, source_tree=None, archive=False):
    out = out.resolve()
    owners = symbol_tables(out)
    aliases = dict(re.findall(r'^\+#define (\w+) (legacy_gt9896s_\w+)$',
                             (ROOT / 'patches/bsp-legacy-goodix-exports.patch').read_text(), re.M))
    require(len(aliases) == 13, 'Goodix alias contract changed')
    focus_names = set(aliases) | set(aliases.values()) | {'tpd_enter_tui', 'tpd_exit_tui'}
    focus_names |= {name for name, rows in owners.items()
                    if len({row['crc'] for row in rows}) > 1}
    focus_providers = {row['provider'] for name in focus_names for row in owners.get(name, [])}
    order = build_order(out / DEVICE / 'modules.order', DEVICE + '/')
    require(order, 'Missing device build order')
    expected = {name[:-2] + '.ko' for name in order}
    core_order = build_order(out / 'modules.order')
    require(all(not name.startswith(DEVICE + '/') for name in core_order),
            'Unexpected core build-order path')
    expected_core = {name[:-2] + '.ko' for name in core_order}
    paths = sorted(out.rglob('*.ko'))
    paths = [path for path in paths if 'elf-focus' not in path.relative_to(out).parts]
    found = {path.relative_to(out).as_posix() for path in paths}
    origins = {relative: 'output_tree' for relative in found}
    missing = (expected | expected_core) - found
    # External-module links can land in the source checkout when the vendor
    # Kbuild uses a relative M= path with a separate O= tree. When the exact
    # modules.order entry is present there, copy the bytes unchanged into the
    # evidence tree before applying the same ELF and ownership audits.
    if missing and source_tree is not None:
        source_tree = source_tree.resolve(strict=True)
        for relative in sorted(missing):
            source_module = source_tree / relative
            if not source_module.is_file() or source_module.is_symlink():
                continue
            resolved = source_module.resolve(strict=True)
            require(resolved.is_relative_to(source_tree),
                    'Linked source-tree module escapes checkout: ' + relative)
            target = out / relative
            require(target.resolve(strict=False).is_relative_to(out),
                    'Evidence module path escapes output tree: ' + relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            require(target.parent.resolve(strict=True).is_relative_to(out) and
                    not target.is_symlink(),
                    'Evidence module path escapes output tree: ' + relative)
            shutil.copyfile(source_module, target)
            paths.append(target)
            origins[relative] = 'source_tree_copy'
        paths.sort()
    found = {path.relative_to(out).as_posix() for path in paths}
    require(expected | expected_core <= found,
            'A linked core/device ELF file is missing')
    require(expected | expected_core == {path.relative_to(out).as_posix() for path in paths},
            'Core/device build order and complete ELF set disagree')
    records, mismatches = [], []
    for path in paths:
        relative = path.relative_to(out).as_posix()
        require(not path.is_symlink() and path.resolve().is_relative_to(out),
                'Module path escapes output tree')
        record = inspect_elf(path.read_bytes())
        require(record['machine'] == 183, 'Non-ARM64 module: ' + relative)
        require(len(record['modinfo'].get('name', [])) == 1 and
                len(record['modinfo'].get('vermagic', [])) == 1,
                'Missing or ambiguous module name/vermagic: ' + relative)
        record.update(path=relative, size=path.stat().st_size, sha256=digest(path),
                      capture_origin=origins[relative])
        record['ambiguous_imports'] = [
            {'symbol': name, 'binding': binding, 'owners': owners[name]}
            for name, binding in record['undefined_symbols'].items() if len(owners[name]) > 1]
        record['imports_without_retained_export'] = [
            {'symbol': name, 'binding': binding}
            for name, binding in record['undefined_symbols'].items() if not owners[name]]
        record['crc_bindings_without_matching_owner'] = [
            {'symbol': name, 'crc': crc, 'owners': owners[name]}
            for name, crc in record['import_versions'].items()
            if not any(row['crc'] == crc for row in owners[name])]
        expected_crcs = {name: row['crc'] for name, rows in owners.items()
                         for row in rows if row['provider'] == relative[:-3]}
        exported = set(expected_crcs)
        if set(record['exported_symbols']) != exported or record['export_crcs'] != expected_crcs:
            mismatches.append({'module': relative, 'elf_only': sorted(set(record['exported_symbols']) - exported),
                               'table_only': sorted(exported - set(record['exported_symbols'])),
                               'elf_export_crcs': record['export_crcs'],
                               'table_export_crcs': expected_crcs})
        if relative[:-3] in focus_providers:
            target = out / 'elf-focus' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        records.append(record)
    module_names = defaultdict(list)
    for row in records:
        module_names[row['modinfo']['name'][0]].append(row['path'])
    for row in records:
        dependencies = [name for value in row['modinfo'].get('depends', [])
                        for name in value.split(',') if name]
        row['declared_dependency_candidates'] = {
            name: module_names.get(name, []) for name in dependencies}
    report = {
        'module_count': len(records),
        'core_build_order_count': len(core_order),
        'device_module_count': sum(row['path'].startswith(DEVICE + '/') for row in records),
        'device_build_order_count': len(order),
        'device_build_order_matches_elf_set': expected == {
            row['path'] for row in records if row['path'].startswith(DEVICE + '/')},
        'captured_from_output_tree_count': sum(
            row['capture_origin'] == 'output_tree' for row in records),
        'copied_unchanged_from_source_tree_count': sum(
            row['capture_origin'] == 'source_tree_copy' for row in records),
        'elf_export_table_mismatches': mismatches,
        'ambiguous_import_count': sum(len(row['ambiguous_imports']) for row in records),
        'crc_binding_without_matching_owner_count': sum(
            len(row['crc_bindings_without_matching_owner']) for row in records),
        'signature_trailer_count': sum(row['signature']['trailer_present'] for row in records),
        'duplicate_module_names': {name: paths for name, paths in sorted(module_names.items())
                                   if len(paths) > 1},
        'goodix_contract': goodix_contract(records, owners, aliases),
        'modules': records, 'load_set_validated': False,
        'kernel_artifacts': {
            name: {'size': (out / name).stat().st_size, 'sha256': digest(out / name)}
            for name in ('arch/arm64/boot/Image', 'System.map') if (out / name).is_file()},
        'limitations': [
            'ELF inspection is not proof of compatible live types, correct dependencies or safe loading',
            'An appended signature trailer does not establish a trusted or valid signature',
            'Duplicate owners and differing CRCs are retained, never resolved by choosing one owner',
            'No module loading, userspace ABI, device boot, touch/TEE or hardware test was performed',
        ],
    }
    if source_tree is not None:
        pattern = out / 'interface-symbols.txt'
        pattern.write_text('\n'.join(sorted(focus_names)) + '\n')
        result = subprocess.run(['git', '-C', str(source_tree.resolve()), 'grep', '-n', '-w',
                                 '-F', '-f', str(pattern), '--', '*.c', '*.h', '*.S'],
                                capture_output=True, text=True)
        require(result.returncode == 0, 'Source consumer scan failed: ' + result.stderr)
        (out / 'interface-source-uses.txt').write_text(result.stdout)
        report['source_consumer_scan'] = {
            'tracked_worktree_files': True, 'includes_applied_patch': True,
            'line_count': len(result.stdout.splitlines()),
            'note': 'Textual source references require semantic review; symlinks are not traversed',
        }
    if archive:
        target = out / 'linked-modules.tar.gz'
        with tarfile.open(target, 'w:gz', compresslevel=1) as stream:
            for path in paths:
                stream.add(path, arcname=path.relative_to(out).as_posix(), recursive=False)
        report['raw_module_archive'] = {'path': target.name, 'module_count': len(paths),
                                        'size': target.stat().st_size, 'sha256': digest(target),
                                        'stripped_or_modified': False}
    (out / 'module-elf-evidence.json').write_text(json.dumps(report, indent=2) + '\n')
    require(report['device_build_order_matches_elf_set'], 'Unexpected device ELF set')
    require(not mismatches, 'ELF exports differ from retained symbol tables')
    require(report['goodix_contract']['passed'], 'Goodix symbol-isolation contract failed')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--source-tree', type=Path)
    parser.add_argument('--archive', action='store_true')
    args = parser.parse_args()
    report = capture(args.output, args.source_tree, args.archive)
    print(json.dumps({key: value for key, value in report.items() if key not in ('modules',)}, indent=2))


if __name__ == '__main__':
    main()
