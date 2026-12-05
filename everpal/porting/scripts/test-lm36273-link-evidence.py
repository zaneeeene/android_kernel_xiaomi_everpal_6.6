#!/usr/bin/env python3
"""Reject changed identities, exports and kernel bindings in provider evidence."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('lm36273_link', ROOT / 'scripts/verify-lm36273-link.py')
link = importlib.util.module_from_spec(spec)
spec.loader.exec_module(link)


class ProviderEvidenceChecks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(
            prefix='everpal-lm36273-evidence-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(directory.cleanup)
        self.tree = Path(directory.name)
        self.module = self.tree / link.MODULE
        self.module.parent.mkdir(parents=True)
        include = self.tree / 'include/linux'
        include.mkdir(parents=True)
        for name in ('compiler.h', 'types.h'):
            (include / name).write_text('')
        (include / 'export-internal.h').write_bytes(
            (ROOT / 'evidence/touch-export-audit/ack/include/linux/export-internal.h').read_bytes())
        self.revision = 'a' * 40
        ack = json.loads((ROOT / 'sources.lock.json').read_text())['ack']['revision']
        (self.tree / 'orchestration-revision.txt').write_text(self.revision + '\n')
        (self.tree / 'source-revision.txt').write_text(ack + '\n')
        (self.tree / 'resolved.config').write_text(
            'CONFIG_CFI_CLANG=y\nCONFIG_MODVERSIONS=y\nCONFIG_WERROR=y\n')
        (self.tree / 'out/Module.symvers').write_text(
            '0x12345678\tfixture_i2c_send\tvmlinux\tEXPORT_SYMBOL\t\n'
            '0x9abcdef0\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n')
        source = '#include <linux/export-internal.h>\n'
        for number, text in enumerate((
            'name=lm36273_everpal', 'vermagic=6.6 fixture', 'license=GPL v2',
            'alias=i2c:I2C_LCD_BIAS', 'alias=of:N*T*Cmediatek,i2c_lcd_biasC*',
        )):
            source += f'static const char info{number}[] __attribute__((used,section(".modinfo"))) = "{text}";\n'
        exports = []
        for number, name in enumerate(sorted(link.EXPORTS), 1):
            crc = f'0x{number:08x}'
            source += (f'int {name}(void) {{ return 0; }}\nKSYMTAB_FUNC({name}, "", "");\n'
                       f'SYMBOL_CRC({name}, {crc}, "");\n')
            exports.append(f'{crc}\t{name}\tdrivers/lm36273-everpal/lm36273-everpal\tEXPORT_SYMBOL_GPL\t\n')
        source += '''extern int fixture_i2c_send(void);
int fixture_probe(void) { return fixture_i2c_send(); }
struct version { unsigned long crc; char name[56]; };
static const struct version imports[] __attribute__((used,section("__versions"))) = {
    { 0x12345678, "fixture_i2c_send" }, { 0x9abcdef0, "module_layout" }
};
'''
        self.exports = self.module.parent / 'Module.symvers'
        self.exports.write_text(''.join(exports))
        program = self.tree / 'fixture.c'
        program.write_text(source)
        result = subprocess.run([
            'clang', '--target=aarch64-linux-gnu', '-Wall', '-Wextra', '-Werror',
            '-DCONFIG_64BIT=1', '-DCONFIG_HAVE_ARCH_PREL32_RELOCATIONS=1',
            '-I', str(include.parent), '-c', str(program), '-o', str(self.module),
        ], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.original = self.module.read_bytes()
        self.update_hash()

    def update_hash(self):
        digest = hashlib.sha256(self.module.read_bytes()).hexdigest()
        (self.tree / 'lm36273-module.sha256').write_text(f'{digest}  {link.MODULE}\n')

    def verify(self):
        return link.verify(self.tree, self.revision)

    def test_complete_real_arm64_fixture_preserves_validation_limits(self):
        result = self.verify()
        self.assertTrue(result['passed'])
        self.assertEqual(len(result['export_crcs']), 8)
        self.assertEqual(result['checked_import_modversions'], 2)
        self.assertFalse(result['module_load_validated'])
        self.assertFalse(result['panel_bsp_dt_boot_or_hardware_validated'])

    def test_changed_source_identity_and_module_bytes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'build revision differs'):
            link.verify(self.tree, 'b' * 40)
        self.module.write_bytes(self.original + b'changed')
        with self.assertRaisesRegex(ValueError, 'Module hash'):
            self.verify()

    def test_wrong_architecture_module_name_and_match_alias_are_rejected(self):
        wrong = bytearray(self.original)
        struct.pack_into('<H', wrong, 18, 62)
        cases = ((bytes(wrong), 'not AArch64'),
                 (self.original.replace(b'name=lm36273_everpal', b'name=wrongxx_everpal'), 'module identity'),
                 (self.original.replace(b'i2c:I2C_LCD_BIAS', b'i2c:WRONGXX_BIAS'), 'match metadata'))
        for data, error in cases:
            with self.subTest(error=error):
                self.module.write_bytes(data)
                self.update_hash()
                with self.assertRaisesRegex(ValueError, error):
                    self.verify()

    def test_missing_export_changed_export_crc_and_duplicate_kernel_owner_are_rejected(self):
        original = self.exports.read_text()
        self.exports.write_text('\n'.join(original.splitlines()[1:]) + '\n')
        with self.assertRaisesRegex(ValueError, 'export contract'):
            self.verify()
        self.exports.write_text(original.replace('0x00000001', '0x11111111'))
        with self.assertRaisesRegex(ValueError, 'exports/CRCs differ'):
            self.verify()
        self.exports.write_text(original)
        with (self.tree / 'out/Module.symvers').open('a') as stream:
            stream.write(original.splitlines()[0] + '\n')
        with self.assertRaisesRegex(ValueError, 'duplicates a baseline'):
            self.verify()

    def test_wrong_missing_and_namespaced_kernel_imports_are_rejected(self):
        table = self.tree / 'out/Module.symvers'
        original = table.read_text()
        table.write_text(original.replace('0x12345678', '0xffffffff'))
        with self.assertRaisesRegex(ValueError, 'Import CRC differs'):
            self.verify()
        table.write_text(original.splitlines()[1] + '\n')
        with self.assertRaisesRegex(ValueError, 'no unique kernel owner'):
            self.verify()
        table.write_text(original.replace('EXPORT_SYMBOL\t\n', 'EXPORT_SYMBOL\tFIXTURE_NS\n', 1))
        with self.assertRaisesRegex(ValueError, 'namespace is absent'):
            self.verify()

    def test_wrong_ack_pin_and_disabled_strict_configuration_are_rejected(self):
        source = self.tree / 'source-revision.txt'
        original = source.read_text()
        source.write_text('c' * 40 + '\n')
        with self.assertRaisesRegex(ValueError, 'pinned ACK'):
            self.verify()
        source.write_text(original)
        (self.tree / 'resolved.config').write_text('CONFIG_MODVERSIONS=y\n')
        with self.assertRaisesRegex(ValueError, 'strict baseline settings differ'):
            self.verify()


if __name__ == '__main__':
    unittest.main(verbosity=2)
