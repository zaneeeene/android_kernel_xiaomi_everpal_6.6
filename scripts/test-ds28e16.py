#!/usr/bin/env python3
"""Compile the actual DS28E16 power-supply callback against host test doubles."""
import os
from pathlib import Path
import re
import json
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = (ROOT / 'drivers/ds28e16/ds28e16.c').read_text()
ONEWIRE_SOURCE = (ROOT / 'drivers/ds28e16/onewire_gpio.c').read_text()


def function_in(source, name):
    match = re.search(r'(?m)^(?:static\s+)?[^;\n]*\b' + re.escape(name) +
                      r'\([^;]*?\)\s*\{', source)
    if not match:
        raise AssertionError('Missing actual port function: ' + name)
    start = match.start()
    brace = source.index('{', match.start())
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == '{':
            depth += 1
        elif source[pos] == '}':
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError('Unterminated actual port function: ' + name)


def function(name):
    return function_in(SOURCE, name)


FIXTURE = r'''
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#define DS_TRUE 1
#define DC_PAGE 2
#define DC_INIT_VALUE 0x1ffff
#define MAX_PAGENUM 4
#define FAMILY_CODE 0x9f
#define CUSTOM_ID_MSB 0x04
#define CUSTOM_ID_LSB 0xf0
#define ds_err(...) ((void)0)
#define pr_err(...) ((void)fprintf(stderr, __VA_ARGS__))

enum power_supply_property {
    POWER_SUPPLY_PROP_ROMID,
    POWER_SUPPLY_PROP_DS_STATUS,
    POWER_SUPPLY_PROP_PAGENUMBER,
    POWER_SUPPLY_PROP_PAGEDATA,
    POWER_SUPPLY_PROP_AUTHEN_RESULT,
    POWER_SUPPLY_PROP_SESSION_SEED,
    POWER_SUPPLY_PROP_S_SECRET,
    POWER_SUPPLY_PROP_CHALLENGE,
    POWER_SUPPLY_PROP_AUTH_ANON,
    POWER_SUPPLY_PROP_AUTH_BDCONST,
    POWER_SUPPLY_PROP_PAGE0_DATA,
    POWER_SUPPLY_PROP_PAGE1_DATA,
    POWER_SUPPLY_PROP_VERIFY_MODEL_NAME,
    POWER_SUPPLY_PROP_CHIP_OK,
    POWER_SUPPLY_PROP_MI_BATTERY_ID,
    POWER_SUPPLY_PROP_MAXIM_BATT_CYCLE_COUNT,
    POWER_SUPPLY_PROP_AUTHENTIC,
};

union power_supply_propval {
    int intval;
    const char *strval;
};

struct ds28e16_data { bool batt_verified; bool verify_in_progress; };
struct power_supply { struct ds28e16_data *data; };
static int pagenumber = 3;
static int auth_ANON;
static int auth_BDCONST;
static int romid_result = DS_TRUE;
static int retry_romid_result = DS_TRUE;
static int memory_result = DS_TRUE;
static int status_result = DS_TRUE;
static int cycle_result = DS_TRUE;
static int decrement_result = DS_TRUE;
static int authentication_result = DS_TRUE;
static int decrement_calls;
static int authentication_calls;
static unsigned char cycle_bytes[3] = { 1, 0, 0 };
static unsigned char mi_romid[8];

static struct ds28e16_data *power_supply_get_drvdata(struct power_supply *psy)
{ return psy->data; }
static int Read_RomID(unsigned char *romid)
{ memset(romid, 0, 8); return romid_result; }
static int ds28el16_Read_RomID_retry(unsigned char *romid)
{ memset(romid, 0, 8); return retry_romid_result; }
static int DS28E16_cmd_readMemory(int page, unsigned char *data)
{
    (void)page;
    memset(data, 0, 16);
    data[11] = 0x5a;
    return memory_result;
}
static int DS28E16_cmd_readStatus(unsigned char *data)
{ memset(data, 0, 6); return status_result; }
static int ds28el16_get_page_data_retry(int page, unsigned char *data)
{
    (void)page;
    memset(data, 0, 16);
    memcpy(data, cycle_bytes, sizeof(cycle_bytes));
    return cycle_result;
}
static int DS28E16_cmd_decrementCounter(void)
{ decrement_calls++; return decrement_result; }
static int ds28el16_do_authentication(struct ds28e16_data *data)
{ (void)data; authentication_calls++; return authentication_result; }
'''


ONEWIRE_FIXTURE = r'''
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#define __iomem
#define EXPORT_SYMBOL(symbol)
#define ONE_WIRE_GPIO_ADDR 0x200000
#define ONE_WIRE_GPIO_OFFSET 21
#define ONE_WIRE_CONFIG_OUT(data) writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dir_set_addr)
#define ONE_WIRE_CONFIG_IN(data) writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dir_clr_addr)
#define ONE_WIRE_OUT_HIGH(data) writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dout_set_addr)
#define ONE_WIRE_OUT_LOW(data) writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dout_clr_addr)
#define DEFINE_MUTEX(name) pthread_mutex_t name = PTHREAD_MUTEX_INITIALIZER
#define mutex_lock(lock) pthread_mutex_lock(lock)
#define mutex_unlock(lock) pthread_mutex_unlock(lock)
#define raw_spin_lock_irqsave(lock, flags) do { (flags) = 0; pthread_mutex_lock(lock); } while (0)
#define raw_spin_unlock_irqrestore(lock, flags) do { (void)(flags); pthread_mutex_unlock(lock); } while (0)

struct event { char kind; void *address; unsigned long value; };
struct onewire_gpio_data {
    pthread_mutex_t lock;
    void *gpio_dir_set_addr;
    void *gpio_dir_clr_addr;
    void *gpio_dout_set_addr;
    void *gpio_dout_clr_addr;
    void *gpio_din_addr;
};

static struct event events[2048];
static size_t event_count;
static unsigned int reads[32];
static size_t read_count;
static size_t read_index;
static int onewire_gpio_detected;
static struct onewire_gpio_data *g_onewire_data;
DEFINE_MUTEX(onewire_api_lock);

static void record(char kind, void *address, unsigned long value)
{
    if (event_count < sizeof(events) / sizeof(events[0]))
        events[event_count++] = (struct event){ kind, address, value };
}
static void writel_relaxed(unsigned int value, void *address)
{ record('W', address, value); }
static unsigned int readl_relaxed(void *address)
{
    unsigned int value = read_index < read_count ? reads[read_index++] : 0;
    record('R', address, value);
    return value;
}
static void udelay(unsigned int us) { record('U', NULL, us); }
static void ndelay(unsigned int ns) { record('N', NULL, ns); }
'''


ONEWIRE_FUNCTIONS = (
    'Delay_us', 'Delay_ns', 'onewire_reset_locked', 'ow_reset',
    'onewire_read_bit_locked', 'read_bit', 'onewire_write_bit_locked',
    'write_bit', 'read_byte', 'write_byte', 'onewire_gpio_get_status',
)


class DS28E16PowerSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-ds28e16-', dir=os.environ.get('TMPDIR'))
        cls.binary = Path(cls.directory.name) / 'ds28e16-property-test'
        source = cls.binary.with_suffix('.c')
        source.write_text(FIXTURE + '\n' + function('verify_get_property') + '\n' +
                          function('verify_set_property') + r'''

int main(int argc, char **argv)
{
    struct ds28e16_data data = { .batt_verified = true };
    struct power_supply psy = { .data = &data };
    union power_supply_propval val = { .intval = 12345 };
    int ret;

    if (argc != 2)
        return 90;
    if (!strcmp(argv[1], "cached")) {
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_AUTHEN_RESULT, &val);
        if (ret || val.intval != 1) return 1;
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_PAGENUMBER, &val);
        if (ret || val.intval != pagenumber) return 2;
        return 0;
    }
    if (!strcmp(argv[1], "chip-failure")) {
        retry_romid_result = 0;
        return verify_get_property(&psy, POWER_SUPPLY_PROP_CHIP_OK, &val) == -ENODATA ? 0 : 3;
    }
    if (!strcmp(argv[1], "battery-id-failure")) {
        memory_result = 0;
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_MI_BATTERY_ID, &val);
        return ret == -ENODATA && val.intval == 12345 ? 0 : 4;
    }
    if (!strcmp(argv[1], "battery-id-success")) {
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_MI_BATTERY_ID, &val);
        return ret == 0 && val.intval == 0x5a ? 0 : 5;
    }
    if (!strcmp(argv[1], "cycle-failure")) {
        cycle_result = 0;
        return verify_get_property(&psy, POWER_SUPPLY_PROP_MAXIM_BATT_CYCLE_COUNT,
                                   &val) == -ENODATA ? 0 : 6;
    }
    if (!strcmp(argv[1], "cycle-success")) {
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_MAXIM_BATT_CYCLE_COUNT, &val);
        return ret == 0 && val.intval == DC_INIT_VALUE - 1 ? 0 : 7;
    }
    if (!strcmp(argv[1], "status-failure")) {
        status_result = 0;
        return verify_get_property(&psy, POWER_SUPPLY_PROP_DS_STATUS, &val) == -ENODATA ? 0 : 8;
    }
    if (!strcmp(argv[1], "romid-failure")) {
        romid_result = 0;
        return verify_get_property(&psy, POWER_SUPPLY_PROP_ROMID, &val) == -ENODATA ? 0 : 9;
    }
    if (!strcmp(argv[1], "model-name")) {
        romid_result = 0;
        ret = verify_get_property(&psy, POWER_SUPPLY_PROP_VERIFY_MODEL_NAME, &val);
        return ret == 0 && !strcmp(val.strval, "unknown") ? 0 : 10;
    }
    if (!strcmp(argv[1], "page-valid")) {
        val.intval = 2;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_PAGENUMBER, &val);
        return ret == 0 && pagenumber == 2 ? 0 : 11;
    }
    if (!strcmp(argv[1], "page-invalid-high")) {
        val.intval = MAX_PAGENUM;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_PAGENUMBER, &val);
        return ret == -EINVAL && pagenumber == 3 ? 0 : 12;
    }
    if (!strcmp(argv[1], "page-invalid-low")) {
        val.intval = -1;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_PAGENUMBER, &val);
        return ret == -EINVAL && pagenumber == 3 ? 0 : 13;
    }
    if (!strcmp(argv[1], "decrement-failure")) {
        decrement_result = 0;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_MAXIM_BATT_CYCLE_COUNT, &val);
        return ret == -EIO && decrement_calls == 1 ? 0 : 14;
    }
    if (!strcmp(argv[1], "authentic-failure")) {
        authentication_result = 0;
        val.intval = 1;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_AUTHENTIC, &val);
        return ret == -EAGAIN && authentication_calls == 1 ? 0 : 15;
    }
    if (!strcmp(argv[1], "authentic-success")) {
        val.intval = 1;
        ret = verify_set_property(&psy, POWER_SUPPLY_PROP_AUTHENTIC, &val);
        return ret == 0 && authentication_calls == 1 ? 0 : 16;
    }
    return 91;
}
''')
        result = subprocess.run([
            'cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-O2',
            '-Wno-unused-parameter',
            *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
            str(source), '-o', str(cls.binary),
        ], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cached_boolean_and_page_properties_return_initialized_values(self):
        self.run_case('cached')

    def test_failed_chip_probe_is_reported_not_as_a_valid_negative_result(self):
        self.run_case('chip-failure')

    def test_failed_battery_id_read_does_not_publish_uninitialized_data(self):
        self.run_case('battery-id-failure')

    def test_successful_battery_id_read_publishes_stock_page_field(self):
        self.run_case('battery-id-success')

    def test_failed_cycle_counter_read_is_reported(self):
        self.run_case('cycle-failure')

    def test_cycle_counter_uses_the_stock_counter_conversion(self):
        self.run_case('cycle-success')

    def test_failed_status_and_romid_reads_are_reported(self):
        self.run_case('status-failure')
        self.run_case('romid-failure')

    def test_model_name_reports_unknown_when_the_onewire_device_is_absent(self):
        self.run_case('model-name')

    def test_page_setter_accepts_in_range_values(self):
        self.run_case('page-valid')

    def test_page_setter_rejects_values_outside_hardware_page_range(self):
        self.run_case('page-invalid-high')
        self.run_case('page-invalid-low')

    def test_failed_counter_decrement_is_propagated(self):
        self.run_case('decrement-failure')

    def test_authentication_setter_reports_failed_and_successful_attempts(self):
        self.run_case('authentic-failure')
        self.run_case('authentic-success')


class DS28E16OneWireTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(
            prefix='everpal-onewire-', dir=os.environ.get('TMPDIR'))
        cls.binary = Path(cls.directory.name) / 'onewire-timing-test'
        source = cls.binary.with_suffix('.c')
        extracted = '\n\n'.join(function_in(ONEWIRE_SOURCE, name)
                                 for name in ONEWIRE_FUNCTIONS)
        source.write_text(ONEWIRE_FIXTURE + '\n' + extracted + r'''

static int event_is(size_t index, char kind, void *address, unsigned long value)
{
    if (index >= event_count || events[index].kind != kind ||
        events[index].address != address || events[index].value != value) {
        fprintf(stderr, "event %zu mismatch\n", index);
        return 0;
    }
    return 1;
}

int main(int argc, char **argv)
{
    struct onewire_gpio_data data = { 0 };
    int registers[5];
    size_t i, at;
    unsigned char value;

    if (argc != 2) return 90;
    pthread_mutex_init(&data.lock, NULL);
    data.gpio_dir_set_addr = &registers[0];
    data.gpio_dir_clr_addr = &registers[1];
    data.gpio_dout_set_addr = &registers[2];
    data.gpio_dout_clr_addr = &registers[3];
    data.gpio_din_addr = &registers[4];
    g_onewire_data = &data;
    onewire_gpio_detected = 1;

    if (!strcmp(argv[1], "no-context")) {
        g_onewire_data = NULL;
        onewire_gpio_detected = 0;
        if (onewire_gpio_get_status() || ow_reset() != 0xff ||
            read_bit() != 0xff || read_byte() != 0xff) return 1;
        write_bit(1);
        write_byte(0xa5);
        return event_count == 0 ? 0 : 2;
    }
    if (!strcmp(argv[1], "reset")) {
        reads[0] = 0;
        read_count = 1;
        value = ow_reset();
        if (value != 0 || event_count != 8) return 3;
        if (!event_is(0, 'W', data.gpio_dir_set_addr, ONE_WIRE_GPIO_ADDR) ||
            !event_is(1, 'W', data.gpio_dout_clr_addr, ONE_WIRE_GPIO_ADDR) ||
            !event_is(2, 'U', NULL, 50) ||
            !event_is(3, 'W', data.gpio_dout_set_addr, ONE_WIRE_GPIO_ADDR) ||
            !event_is(4, 'W', data.gpio_dir_clr_addr, ONE_WIRE_GPIO_ADDR) ||
            !event_is(5, 'U', NULL, 7) ||
            !event_is(6, 'R', data.gpio_din_addr, 0) ||
            !event_is(7, 'U', NULL, 50)) return 4;
        return 0;
    }
    if (!strcmp(argv[1], "read-byte")) {
        for (i = 0; i < 8; i++)
            reads[i] = (0xa5 & (1U << i)) ? ONE_WIRE_GPIO_ADDR : 0;
        read_count = 8;
        value = read_byte();
        if (value != 0xa5 || read_index != 8 || event_count != 80) return 5;
        for (i = 0; i < 8; i++) {
            at = i * 10;
            if (!event_is(at + 0, 'W', data.gpio_dir_set_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at + 1, 'W', data.gpio_dout_clr_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at + 2, 'U', NULL, 1) ||
                !event_is(at + 3, 'W', data.gpio_dir_clr_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at + 4, 'N', NULL, 500) ||
                !event_is(at + 5, 'R', data.gpio_din_addr, reads[i]) ||
                !event_is(at + 6, 'U', NULL, 5) ||
                !event_is(at + 7, 'W', data.gpio_dout_set_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at + 8, 'W', data.gpio_dir_set_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at + 9, 'U', NULL, 6)) return 6;
        }
        return 0;
    }
    if (!strcmp(argv[1], "write-byte")) {
        write_byte((char)0xa5);
        at = 0;
        if (!event_is(at++, 'W', data.gpio_dir_set_addr, ONE_WIRE_GPIO_ADDR)) return 7;
        for (i = 0; i < 8; i++) {
            if (!event_is(at++, 'W', data.gpio_dout_clr_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at++, 'U', NULL, 1)) return 8;
            if (0xa5 & (1U << i))
                if (!event_is(at++, 'W', data.gpio_dout_set_addr, ONE_WIRE_GPIO_ADDR)) return 9;
            if (!event_is(at++, 'U', NULL, 10) ||
                !event_is(at++, 'W', data.gpio_dout_set_addr, ONE_WIRE_GPIO_ADDR) ||
                !event_is(at++, 'U', NULL, 6)) return 10;
        }
        return at == event_count ? 0 : 11;
    }
    return 91;
}
''')
        result = subprocess.run([
            'cc', '-std=gnu11', '-pthread', '-Wall', '-Wextra', '-Werror', '-O2',
            *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
            str(source), '-o', str(cls.binary),
        ], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_no_device_context_returns_failure_values_without_mmio(self):
        self.run_case('no-context')

    def test_reset_presence_pulse_matches_stock_timing_and_register_order(self):
        self.run_case('reset')

    def test_read_byte_samples_each_slot_with_stock_timing(self):
        self.run_case('read-byte')

    def test_write_byte_preserves_stock_low_high_bit_slots(self):
        self.run_case('write-byte')


class DS28E16LifetimeChecks(unittest.TestCase):
    def test_power_supply_registration_has_one_explicit_owner(self):
        register = function('verify_psy_register')
        self.assertIn('power_supply_register(', register)
        self.assertNotIn('devm_power_supply_register(', register)
        self.assertIn('power_supply_unregister(ds->verify_psy)', function('verify_psy_unregister'))

    def test_work_starts_only_after_psy_and_sysfs_registration_succeed(self):
        probe = function('ds28e16_probe')
        psy = probe.index('verify_psy_register(')
        sysfs = probe.index('sysfs_create_group(')
        work = probe.index('schedule_delayed_work(')
        self.assertLess(psy, sysfs)
        self.assertLess(sysfs, work)
        self.assertNotIn('kfree(', probe)

    def test_remove_drains_sysfs_and_retry_work_before_unregistering_supply(self):
        remove = function('ds28e16_remove')
        sysfs = remove.index('sysfs_remove_group(')
        drain = remove.index('cancel_delayed_work_sync(')
        unregister = remove.index('verify_psy_unregister(')
        self.assertLess(sysfs, drain)
        self.assertLess(drain, unregister)
        self.assertNotIn('kfree(', remove)

    def test_retry_budget_and_in_progress_state_are_per_device(self):
        self.assertIn('int verify_retry_count;', SOURCE)
        self.assertIn('bool verify_in_progress;', SOURCE)
        worker = function('battery_verify')
        self.assertNotRegex(worker, r'static\s+int\s+count\b')
        self.assertIn('data->verify_retry_count', worker)

    def test_battery_supply_reference_is_released_after_profile_refresh(self):
        worker = function('battery_verify')
        get = worker.index('power_supply_get_by_name("battery")')
        set_property = worker.index('power_supply_set_property(')
        put = worker.index('power_supply_put(battery)')
        self.assertLess(get, set_property)
        self.assertLess(set_property, put)

    def test_onewire_probe_publishes_only_after_managed_setup_and_sysfs(self):
        probe = function_in(ONEWIRE_SOURCE, 'onewire_gpio_probe')
        stages = [
            probe.index('onewire_gpio_parse_dt('),
            probe.index('pinctrl_select_state('),
            probe.index('devm_gpio_request_one('),
            probe.index('onewire_gpio_map_registers('),
            probe.index('device_create('),
            probe.index('sysfs_create_file('),
            probe.index('sysfs_create_link('),
            probe.index('g_onewire_data = onewire_data'),
        ]
        self.assertEqual(stages, sorted(stages))
        self.assertNotIn('kfree(', probe)
        self.assertNotIn('gpio_free(', probe)
        self.assertNotIn('gpio_request(', probe)

    def test_onewire_remove_drains_debug_sysfs_then_unpublishes_before_release(self):
        remove = function_in(ONEWIRE_SOURCE, 'onewire_gpio_remove')
        drain = remove.index('sysfs_remove_file(')
        unpublish = remove.index('g_onewire_data = NULL')
        destroy = remove.index('device_destroy(')
        self.assertLess(drain, unpublish)
        self.assertLess(unpublish, destroy)
        self.assertNotIn('gpio_free(', remove)
        self.assertNotIn('kfree(', remove)

    def test_legacy_mmio_mapping_is_required_aligned_and_matches_both_stock_boards(self):
        dts_files = (
            ROOT / 'evidence/stock/arch/arm64/boot/dts/mediatek/evergo.dts',
            ROOT / 'evidence/stock/arch/arm64/boot/dts/mediatek/evergreen.dts',
        )
        expected = None
        for path in dts_files:
            pairs = re.findall(
                r'mi,onewire-gpio-[\w-]+-addr\s*=\s*<(0x[0-9a-fA-F]+)>',
                path.read_text())
            self.assertEqual(len(pairs), 7)
            actual = [int(value, 16) for value in pairs]
            if expected is None:
                expected = actual
            self.assertEqual(actual, expected)
        address_block = re.search(
            r'stock_mt6833_addresses\[\]\s*=\s*\{([^}]+)\}', ONEWIRE_SOURCE,
            re.S)
        self.assertIsNotNone(address_block)
        port_addresses = [int(value, 16) for value in
                          re.findall(r'0x[0-9a-fA-F]+', address_block[1])]
        self.assertEqual(port_addresses, expected)
        self.assertIn('IS_ALIGNED(*address, sizeof(u32))', ONEWIRE_SOURCE)

    def test_ds28e16_defers_until_the_gpio_onewire_provider_is_ready(self):
        probe = function('ds28e16_probe')
        provider_check = probe.index('onewire_gpio_get_status()')
        work = probe.index('schedule_delayed_work(')
        self.assertLess(provider_check, work)
        self.assertIn('return -EPROBE_DEFER;', probe)

    def test_power_supply_patch_applies_to_captured_target_sources(self):
        evidence = ROOT / 'evidence/ds28e16-source-audit'
        metadata = json.loads((evidence / 'bsp-sources.json').read_text())
        patch = ROOT / 'patches/bsp-ds28e16-power-supply.patch'
        patch_text = patch.read_text()
        with tempfile.TemporaryDirectory(
                prefix='everpal-ds28e16-patch-', dir=os.environ.get('TMPDIR')) as temporary:
            tree = Path(temporary)
            copied = 0
            for item in metadata['sources']:
                target = item['path']
                if '--- a/' + target not in patch_text:
                    continue
                destination = tree / target
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(evidence / item['local'], destination)
                copied += 1
            self.assertGreater(copied, 0)
            result = subprocess.run(
                ['patch', '--batch', '--dry-run', '-p1', '-i', str(patch)],
                cwd=tree, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class DS28E16BuildIntegrationTests(unittest.TestCase):
    def test_overlay_applies_to_real_bsp_and_selects_all_four_builtin_objects(self):
        evidence = ROOT / 'evidence/ds28e16-source-audit'
        metadata = json.loads((evidence / 'bsp-sources.json').read_text())
        with tempfile.TemporaryDirectory(prefix='everpal-battery-integration-') as temporary:
            tree = Path(temporary)
            for item in metadata['sources']:
                target = tree / item['path']
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(evidence / item['local'], target)
            script = ROOT / 'scripts/integrate-ds28e16-overlay.py'
            run = subprocess.run(['python3', '-B', str(script), str(tree)],
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            manifest = json.loads(run.stdout)
            self.assertFalse(manifest['hardware_validated'])
            parent = tree / 'drivers/misc'
            self.assertIn('source "drivers/misc/maxim-everpal/Kconfig"',
                          (parent / 'Kconfig').read_text())
            self.assertIn('maxim-everpal/', (parent / 'Makefile').read_text())
            build = parent / 'maxim-everpal/Makefile'
            result = subprocess.run([
                'make', '--no-print-directory', '-f', str(build), '-f', '-',
                'CONFIG_ONEWIRE_GPIO=y', 'CONFIG_BATT_VERIFY_BY_DS28E16=y', 'check'
            ], input='check:\n\t@echo $(obj-y)\n', capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(set(result.stdout.split()), {
                'onewire_gpio.o', 'ds28e16.o', 'sha384_software.o', 'ucl_sha3.o'})
            # A second staging attempt must fail rather than double-patch a tree.
            repeat = subprocess.run(['python3', '-B', str(script), str(tree)],
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(repeat.returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
