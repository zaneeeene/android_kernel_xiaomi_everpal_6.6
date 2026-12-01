#!/usr/bin/env python3
"""Check ELF extraction on real compiler output and malformed binary inputs."""
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('capture_elf', ROOT / 'scripts/capture-bsp-module-elf.py')
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


class ModuleElfChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(
            prefix='everpal-elf-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)
        include = self.tree / 'include/linux'
        include.mkdir(parents=True)
        (include / 'compiler.h').write_text('')
        (include / 'types.h').write_text('')
        (include / 'export-internal.h').write_bytes(
            (ROOT / 'evidence/touch-export-audit/ack/include/linux/export-internal.h').read_bytes())
        source = self.tree / 'fixture.c'
        source.write_text('''#include <linux/export-internal.h>
extern int strong_import(void);
extern int weak_import(void) __attribute__((weak));
int driver(void) { return strong_import() + (weak_import ? weak_import() : 0); }
static const char name[] __attribute__((used,section(".modinfo"))) = "name=fixture";
static const char deps[] __attribute__((used,section(".modinfo"))) = "depends=provider_a,provider_b";
static const char version[] __attribute__((used,section(".modinfo"))) = "vermagic=6.6 test";
static const char license[] __attribute__((used,section(".modinfo"))) = "license=GPL";
KSYMTAB_FUNC(driver, "", "");
SYMBOL_CRC(driver, 0xaabbccdd, "");
struct version { unsigned long crc; char name[56]; };
static const struct version versions[] __attribute__((used,section("__versions"))) = {
    {0x12345678, "strong_import"}, {0x9abcdef0, "module_layout"}
};
''')
        result = subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-DCONFIG_64BIT=1',
                                 '-DCONFIG_HAVE_ARCH_PREL32_RELOCATIONS=1',
                                 '-I', str(include.parent), '-c', str(source),
                                 '-o', str(self.tree / 'fixture.o')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.data = (self.tree / 'fixture.o').read_bytes()

    def test_compiler_elf_imports_exports_versions_and_metadata(self):
        report = capture.inspect_elf(self.data)
        result = subprocess.run(['nm', '--undefined-only', '--format=posix',
                                 str(self.tree / 'fixture.o')], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {}
        for line in result.stdout.splitlines():
            name, kind, *_ = line.split()
            self.assertIn(kind, ('U', 'w', 'v'))
            expected[name] = 'weak' if kind in ('w', 'v') else 'global'
        self.assertEqual(report['undefined_symbols'], expected)
        self.assertEqual(report['undefined_symbols']['strong_import'], 'global')
        self.assertEqual(report['undefined_symbols']['weak_import'], 'weak')
        self.assertEqual(report['exported_symbols'], ['driver'])
        self.assertEqual(report['export_crcs'], {'driver': '0xaabbccdd'})
        self.assertIn('driver', report['defined_global_symbols'])
        self.assertEqual(report['import_versions'],
                         {'strong_import': '0x12345678', 'module_layout': '0x9abcdef0'})
        self.assertEqual(report['modinfo']['depends'], ['provider_a,provider_b'])
        self.assertEqual(report['modinfo']['vermagic'], ['6.6 test'])
        self.assertFalse(report['signature']['trailer_present'])

    def test_signature_trailer_is_reported_without_trust_claim(self):
        sig = b'fixture signature bytes'
        trailer = struct.pack('>BBBBB3xI', 0, 0, 2, 0, 0, len(sig))
        data = self.data + sig + trailer + b'~Module signature appended~\n'
        report = capture.inspect_elf(data)
        self.assertTrue(report['signature']['trailer_present'])
        self.assertEqual(report['signature']['signature_length'], len(sig))
        self.assertFalse(report['signature']['cryptographically_verified'])

    def test_duplicate_noncritical_section_names_are_allowed(self):
        data = bytearray(self.data)
        table = struct.unpack_from('<Q', data, 40)[0]
        size, count, names_index = struct.unpack_from('<HHH', data, 58)
        sections = [struct.unpack_from('<IIQQQQIIQQ', data, table + index * size)
                    for index in range(count)]
        names_row = sections[names_index]
        names = data[names_row[4]:names_row[4] + names_row[5]]
        rela_text = names.find(b'.rela.text\0')
        rela_eh = next((index for index, row in enumerate(sections)
                        if names.find(b'\0', row[0]) != -1 and
                        names[row[0]:names.find(b'\0', row[0])] == b'.rela.eh_frame'), None)
        self.assertGreaterEqual(rela_text, 0)
        self.assertIsNotNone(rela_eh)
        struct.pack_into('<I', data, table + rela_eh * size, rela_text)
        report = capture.inspect_elf(bytes(data))
        self.assertIn('driver', report['exported_symbols'])

    def test_duplicate_critical_metadata_sections_are_rejected(self):
        table = struct.unpack_from('<Q', self.data, 40)[0]
        size, count, names_index = struct.unpack_from('<HHH', self.data, 58)
        sections = [struct.unpack_from('<IIQQQQIIQQ', self.data, table + index * size)
                    for index in range(count)]
        names_row = sections[names_index]
        names = self.data[names_row[4]:names_row[4] + names_row[5]]
        section_names = [capture.cstring(names, row[0]) for row in sections]

        for critical_name in ('.symtab', '.modinfo', '__versions'):
            with self.subTest(section=critical_name):
                data = bytearray(self.data)
                critical_index = section_names.index(critical_name)
                duplicate_index = next(index for index, name in enumerate(section_names)
                                       if index not in (0, critical_index) and name != critical_name)
                struct.pack_into('<I', data, table + duplicate_index * size,
                                 sections[critical_index][0])
                with self.assertRaisesRegex(ValueError, 'Duplicate critical ELF section name'):
                    capture.inspect_elf(bytes(data))

    def test_truncated_wrong_class_and_big_endian_fail_closed(self):
        for data in (b'', self.data[:63], self.data[:-12],
                     self.data[:4] + b'\x01' + self.data[5:],
                     self.data[:5] + b'\x02' + self.data[6:]):
            with self.subTest(size=len(data)):
                with self.assertRaises(ValueError):
                    capture.inspect_elf(data)

    def test_invalid_section_table_and_signature_lengths_fail_closed(self):
        invalid = bytearray(self.data)
        struct.pack_into('<Q', invalid, 40, len(invalid) + 1)
        with self.assertRaises(ValueError):
            capture.inspect_elf(bytes(invalid))
        invalid_sig = self.data + struct.pack('>BBBBB3xI', 0, 0, 2, 0, 0, 0xffffffff)
        with self.assertRaises(ValueError):
            capture.inspect_elf(invalid_sig + b'~Module signature appended~\n')

    def test_complete_capture_retains_exact_arm64_modules_and_rejects_missing_file(self):
        out = self.tree / 'out'
        device = out / capture.DEVICE
        device.mkdir(parents=True)
        aliases = dict(re.findall(r'^\+#define (\w+) (legacy_gt9896s_\w+)$',
                                 (ROOT / 'patches/bsp-legacy-goodix-exports.patch').read_text(), re.M))
        previous = json.loads((ROOT / 'evidence/bsp-diagnostics-9/module-evidence-audit.json').read_text())
        current_path = capture.TOUCH + 'GT9896S/gt9896s'
        legacy_path = capture.TOUCH + 'legacy_gt9896s/legacy_gt9896s'
        crcs = {item['symbol']: owner['crc']
                for item in previous['export_collisions'] for owner in item['owners']
                if owner['provider'] == current_path}
        (out / 'Module.symvers').write_text('0x00000001\tfixture_core\tvmlinux\tEXPORT_SYMBOL\t\n')
        (out / 'modules.order').write_text('')
        rows, order = [], []
        for legacy, provider in ((False, current_path), (True, legacy_path)):
            name = provider.rsplit('/', 1)[1]
            program = '#include <linux/export-internal.h>\n'
            program += (f'static const char n[] __attribute__((used,section(".modinfo"))) = "name={name}";\n'
                        'static const char v[] __attribute__((used,section(".modinfo"))) = "vermagic=6.6 fixture";\n')
            for old, new in aliases.items():
                symbol = new if legacy else old
                program += f'int {symbol};\nKSYMTAB_DATA({symbol}, "", "");\n'
                program += f'SYMBOL_CRC({symbol}, {crcs[old]}, "");\n'
                # Vendor Kbuild emits internal './' in some export owners.
                # The corresponding linked file has its canonical path.
                symvers_provider = provider.replace('drivers/input/', 'drivers/input/./')
                rows.append(f'{crcs[old]}\t{symbol}\t{symvers_provider}\tEXPORT_SYMBOL\t\n')
            source = self.tree / (name + '.c')
            source.write_text(program)
            target = out / (provider + '.ko')
            target.parent.mkdir(parents=True)
            result = subprocess.run(['clang', '--target=aarch64-linux-gnu', '-c',
                                     '-DCONFIG_64BIT=1', '-DCONFIG_HAVE_ARCH_PREL32_RELOCATIONS=1',
                                     '-I', str(self.tree / 'include'), str(source), '-o', str(target)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            order.append(provider + '.o')
        (device / 'Module.symvers').write_text(''.join(rows))
        (device / 'modules.order').write_text('\n'.join(order) + '\n')
        report = capture.capture(out, archive=True)
        self.assertTrue(report['goodix_contract']['passed'])
        self.assertEqual(report['device_module_count'], 2)
        self.assertEqual(report['elf_export_table_mismatches'], [])
        with tarfile.open(out / 'linked-modules.tar.gz') as archive:
            self.assertEqual(set(archive.getnames()), {item[:-2] + '.ko' for item in order})
            for item in archive.getmembers():
                self.assertEqual(archive.extractfile(item).read(), (out / item.name).read_bytes())
        source_tree = self.tree / 'kernel-source'
        for provider in (current_path, legacy_path):
            relative = provider + '.ko'
            original = (out / relative).read_bytes()
            target = source_tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original)
            (out / relative).unlink()
        subprocess.run(['git', 'init', '-q', str(source_tree)], check=True)
        subprocess.run(['git', '-C', str(source_tree), 'config', 'user.name', 'ELF fixture'], check=True)
        subprocess.run(['git', '-C', str(source_tree), 'config', 'user.email', 'elf-fixture@example.invalid'], check=True)
        source_file = source_tree / 'fixture.c'
        source_file.write_text('int probe(void) { return gt9896s_register_ext_module(); }\n')
        subprocess.run(['git', '-C', str(source_tree), 'add', 'fixture.c'], check=True)
        subprocess.run(['git', '-C', str(source_tree), 'commit', '-qm', 'fixture'], check=True)
        report = capture.capture(out, source_tree=source_tree, archive=True)
        self.assertEqual(report['copied_unchanged_from_source_tree_count'], 2)
        self.assertEqual(report['captured_from_output_tree_count'], 0)
        self.assertTrue(report['source_consumer_scan']['includes_applied_patch'])
        for provider in (current_path, legacy_path):
            relative = provider + '.ko'
            self.assertEqual((out / relative).read_bytes(), (source_tree / relative).read_bytes())
        (device / 'modules.order').write_text('kernel_device_modules-6.6/../../outside.o\n')
        with self.assertRaisesRegex(ValueError, 'Malformed build-order path'):
            capture.capture(out, source_tree=source_tree)
        (device / 'modules.order').write_text(
            order[0].replace('drivers/input/', 'drivers/input/./') + '\n' +
            '\n'.join(order[1:]) + '\n')
        report = capture.capture(out, source_tree=source_tree, archive=True)
        self.assertEqual(report['device_module_count'], 2)
        (out / (legacy_path + '.ko')).unlink()
        with self.assertRaisesRegex(ValueError, 'linked core/device ELF file is missing'):
            capture.capture(out)

    def test_symbol_provider_paths_preserve_distinct_owners_and_reject_alias_duplicates(self):
        out = self.tree / 'symbols'
        device = out / capture.DEVICE
        device.mkdir(parents=True)
        core = out / 'Module.symvers'
        external = device / 'Module.symvers'
        core.write_text('0x00000001\tshared\tdrivers/./owner\tEXPORT_SYMBOL\t\n')
        external.write_text('0x00000002\tshared\tkernel_device_modules-6.6/./owner\tEXPORT_SYMBOL\t\n')
        owners = capture.symbol_tables(out)['shared']
        self.assertEqual([(row['provider'], row['crc']) for row in owners],
                         [('drivers/owner', '0x00000001'),
                          ('kernel_device_modules-6.6/owner', '0x00000002')])
        external.write_text('0x00000002\tshared\tdrivers/owner\tEXPORT_SYMBOL\t\n')
        with self.assertRaisesRegex(ValueError, 'Same export owner repeated'):
            capture.symbol_tables(out)
        for path in ('/absolute', '../owner', 'drivers/../owner', 'drivers//owner',
                     'drivers/owner/', 'drivers\\owner', '.'):
            with self.subTest(path=path):
                external.write_text(f'0x00000002\tshared\t{path}\tEXPORT_SYMBOL\t\n')
                with self.assertRaises(ValueError):
                    capture.symbol_tables(out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
