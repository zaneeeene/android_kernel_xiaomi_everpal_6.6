#!/usr/bin/env python3
"""Check the preserved NT36672C transport evidence and coverage rejection.

These source/Kbuild checks do not compile either touchscreen driver or establish
that the stock SPI driver works on 6.6. In particular, the I2C implementation
must not be accepted as a renamed replacement for the required SPI device.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/touch-transport-audit'
STOCK = EVIDENCE / 'stock/drivers/input/touchscreen'
BSP = EVIDENCE / 'bsp/kernel_device_modules-6.6/drivers/input/touchscreen'
BOARD = EVIDENCE / ('stock/arch/arm64/boot/dts/mediatek/'
                    'cust_mt6833_touch_nt36672c_1080x2400.dtsi')


class TouchTransportChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(
            prefix='everpal-touch-transport-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)

    def test_preserved_source_identities(self):
        sources = json.loads((EVIDENCE / 'sources.json').read_text())['sources']
        self.assertEqual(set(sources), {'stock', 'bsp'})
        expected = {
            'stock': ('Xiaomi-MT6833/kernel_xiaomi_evergo',
                      'b11b1d0b968ed95f2495e568b6c098bf92dcb18d', 4),
            'bsp': ('zaneeeene/android_kernel_xiaomi_everpal_6.6',
                    '5e3f885c2782977c95641a6e654a52851c0afc97', 5),
        }
        for label, source in sources.items():
            self.assertEqual((source['repository'], source['revision'],
                              len(source['files'])), expected[label])
            for entry in source['files']:
                with self.subTest(path=entry['path']):
                    path = Path(entry['path'])
                    self.assertFalse(path.is_absolute())
                    self.assertNotIn('..', path.parts)
                    data = (EVIDENCE / path).read_bytes()
                    self.assertEqual(len(data), entry['size'])
                    digest = hashlib.sha1(
                        f'blob {len(data)}\0'.encode() + data).hexdigest()
                    self.assertEqual(digest, entry['blob'])

    def test_stock_spi_device_matches_spi_driver(self):
        board = BOARD.read_text()
        source = (STOCK / 'NT36672C/nt36xxx.c').read_text()
        node = re.search(r'&spi1\s*\{(.*?)novatek@0\s*\{(.*?)'
                         r'novatek-mp-criteria-', board, re.S)
        self.assertIsNotNone(node)
        self.assertRegex(node[1], r'status\s*=\s*"okay";')
        self.assertRegex(node[2], r'compatible\s*=\s*"novatek,NVT-ts-spi";')
        self.assertRegex(node[2], r'reg\s*=\s*<0>;')
        self.assertRegex(node[2], r'spi-max-frequency\s*=\s*<9600000>;')
        for signal, pin in (('reset', 13), ('irq', 14)):
            self.assertRegex(node[2], rf'novatek,{signal}-gpio\s*=\s*'
                             rf'<&pio {pin} 0x00>;')
        self.assertRegex(source, r'struct spi_driver nvt_spi_driver\s*=')
        self.assertIn('spi_register_driver(&nvt_spi_driver)', source)
        self.assertIn('.of_match_table = nvt_match_table', source)
        self.assertRegex(source, r'nvt_match_table\[\]\s*=\s*\{\s*'
                         r'\{\s*\.compatible\s*=\s*"novatek,NVT-ts-spi"')
        self.assertIn('return spi_sync(client, &m);', source)
        self.assertIn('CTP_SPI_READ(struct spi_device *client', source)
        self.assertIn('CTP_SPI_WRITE(struct spi_device *client', source)

    def test_bsp_i2c_driver_cannot_bind_stock_spi_device(self):
        source = (BSP / 'NT36672C_I2C/nt36xxx.c').read_text()
        header = (BSP / 'NT36672C_I2C/nt36xxx.h').read_text()
        self.assertRegex(source, r'struct i2c_driver nvt_i2c_driver\s*=')
        self.assertIn('i2c_add_driver(&nvt_i2c_driver)', source)
        self.assertRegex(source, r'nvt_match_table\[\]\s*=\s*\{\s*'
                         r'\{\s*\.compatible\s*=\s*"mediatek,cap_touch"')
        self.assertIn('i2c_transfer(', source)
        self.assertIn('CTP_I2C_READ(struct i2c_client *client', header)
        self.assertNotIn('novatek,NVT-ts-spi', source)
        self.assertNotIn('struct spi_driver', source)
        self.assertNotIn('spi_sync(', source)

    def make_objects(self, directory, selection):
        wrapper = self.tree / 'Makefile'
        wrapper.write_text(
            f'CONFIG_TOUCHSCREEN_MTK_TOUCH := "{selection}"\n'
            f'srctree := {self.tree}\n'
            'src := drivers/input/touchscreen\n'
            f'include {directory / "Makefile"}\n'
            '$(info BUILTIN=$(obj-y))\n'
            '$(info MODULES=$(obj-m))\n'
            '.PHONY: all\nall:; @:\n')
        result = subprocess.run(['make', '--no-print-directory', '-f', str(wrapper)],
                                cwd=self.tree, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines()
                    if line.startswith(('BUILTIN=', 'MODULES=')))

    def test_actual_kbuild_keeps_transport_selections_distinct(self):
        for directory in (STOCK, BSP):
            with self.subTest(directory=str(directory)):
                stock = self.make_objects(directory, 'GT9886 GT9896S NT36672C')
                i2c = self.make_objects(directory, 'GT9886 GT9896S NT36672C_I2C')
                self.assertEqual(stock['BUILTIN'].split(),
                                 ['GT9886/', 'GT9896S/', 'NT36672C/'])
                self.assertEqual(i2c['BUILTIN'].split(),
                                 ['GT9886/', 'GT9896S/', 'NT36672C_I2C/'])
        module = self.make_objects(BSP / 'NT36672C_I2C', '')
        self.assertEqual(module['MODULES'].split(), ['nt36672c_i2c.o'])

    def test_coverage_rejects_i2c_substitution_and_mixed_diagnostic_list(self):
        required = (ROOT / 'configs/everpal-required.config').read_text()
        key = 'CONFIG_TOUCHSCREEN_MTK_TOUCH='
        expected = key + '"GT9886 GT9896S NT36672C"'
        self.assertIn(expected + '\n', required)
        candidates = [
            ('GT9886 GT9896S NT36672C', 0),
            ('GT9886 GT9896S NT36672C_I2C', 1),
            ('GT9895 GT9886 GT9896S GT1151 NT36672C_I2C legacy_gt9896s', 1),
        ]
        config = self.tree / 'resolved.config'
        for selection, exit_code in candidates:
            with self.subTest(selection=selection):
                config.write_text(required.replace(expected, key + f'"{selection}"'))
                result = subprocess.run(
                    ['python3', str(ROOT / 'scripts/check-config.py'), str(config)],
                    text=True, capture_output=True)
                self.assertEqual(result.returncode, exit_code, result.stderr)
                if exit_code:
                    self.assertIn(expected.replace('=', ': required ', 1), result.stderr)
                    self.assertEqual(result.stderr.count(': required '), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
