#!/usr/bin/env python3
"""Exercise the complete LM36273 provider with recorded I2C, faults and races."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / 'evidence/k16a-panel-api/stock'


def stock_function(source, name):
    match = re.search(r'(?m)^int ' + name + r'\([^;]*?\)\s*\{.*?^\}', source, re.S)
    if not match:
        raise AssertionError('Missing original source function: ' + name)
    return match[0]


class LM36273Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-lm36273-', dir=os.environ.get('TMPDIR'))
        tree = Path(cls.directory.name)
        source = (ROOT / 'drivers/lm36273/lcm_cust_common.c').read_text()
        header = (ROOT / 'drivers/lm36273/lcm_cust_common.h').read_text()
        stock = (STOCK / 'lcm_cust_common.c').read_text()
        table = re.search(r'struct lm36273_reg lm36273_regs_conf\[\] = \{.*?\n\};', stock, re.S)[0]
        controls = '\n'.join((
            'static struct i2c_client *stock_client;', table,
            stock_function(stock, '_lcm_i2c_write_bytes'),
            stock_function(stock, 'lm36273_bl_bias_conf'),
        ))
        for old, new in (
            ('_lcm_i2c_client', 'stock_client'),
            ('lm36273_regs_conf', 'stock_regs_conf'),
            ('_lcm_i2c_write_bytes', 'stock_write'),
            ('lm36273_bl_bias_conf', 'stock_configure'),
        ):
            controls = re.sub(r'\b' + old + r'\b', new, controls)
        source = re.sub(r'^#include[^\n]*', '', source, flags=re.M)
        fixture = (ROOT / 'scripts/fixtures/lm36273-host.c').read_text()
        fixture = fixture.replace('/* DRIVER_HEADER */', header)
        fixture = fixture.replace('/* DRIVER_SOURCE */', source)
        fixture = fixture.replace('/* STOCK_CONTROL */', controls)
        path = tree / 'lm36273.c'
        path.write_text(fixture)
        cls.binaries = []
        for module in (False, True):
            binary = tree / ('module' if module else 'builtin')
            command = ['cc', '-std=c11', '-pthread', '-Wall', '-Wextra', '-Werror',
                       '-Wno-unused-function', '-Wno-unused-variable',
                       *(['-DMODULE=1'] if module else []),
                       *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                       str(path), '-o', str(binary)]
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            cls.binaries.append(binary)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, name):
        for binary in self.binaries:
            with self.subTest(case=name, build=binary.name):
                result = subprocess.run([str(binary), name], capture_output=True,
                                        text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_original_pinned_sources_and_electrical_constants(self):
        entries = json.loads((ROOT / 'evidence/k16a-panel-api/sources.json').read_text())['sources']
        for entry in entries:
            if not entry['local'].startswith('evidence/k16a-panel-api/stock/lcm_cust_common.'):
                continue
            data = (ROOT / entry['local']).read_bytes()
            self.assertEqual(entry['revision'], 'b11b1d0b968ed95f2495e568b6c098bf92dcb18d')
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry['sha256'])
            self.assertEqual(hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest(), entry['git_blob'])
        definitions = lambda text: dict(re.findall(r'^#define\s+(\w+)\s+([0-9xa-fA-F]+)\b', text, re.M))
        original = definitions((STOCK / 'lcm_cust_common.h').read_text())
        port = definitions((ROOT / 'drivers/lm36273/lcm_cust_common.h').read_text())
        self.assertGreater(len(original), 30)
        for name, value in original.items():
            self.assertEqual(port[name], value, name)
        dts = (ROOT / 'evidence/stock/arch/arm64/boot/dts/mediatek/evergo/cust.dtsi').read_text()
        self.assertRegex(dts, r'(?s)&i2c6\s*\{.*?compatible = "mediatek,i2c_lcd_bias";\s*reg = <0x11>;')

    def test_stock_failure_controls(self):
        self.run_case('stock')

    def test_configuration_writes_both_voltage_registers_and_rejects_short_sends(self):
        self.run_case('config')

    def test_bias_polarity_order_delays_and_best_effort_shutdown_errors(self):
        self.run_case('bias')

    def test_brightness_scaling_bounds_every_transfer_fault_and_full_retry(self):
        self.run_case('brightness')

    def test_panel_specific_hbm_dark_state_and_latest_normal_level_restore(self):
        self.run_case('hbm')

    def test_registration_missing_provider_and_remove_rebind_ownership(self):
        self.run_case('lifetime')

    def test_bounded_boot_calibration_and_chosen_reference_release(self):
        self.run_case('calibration')

    def test_concurrent_brightness_transactions_do_not_mix_register_pairs(self):
        self.run_case('concurrency')

    def test_remove_drains_inflight_transfer_before_releasing_client(self):
        self.run_case('remove-race')


if __name__ == '__main__':
    unittest.main(verbosity=2)
