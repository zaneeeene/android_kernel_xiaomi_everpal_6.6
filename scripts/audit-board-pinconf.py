#!/usr/bin/env python3
"""Demonstrate why direct legacy-to-generic pinconf translation is unsafe.

Compile the pinned generic property parser and selected actual MTK setter
cases with a host register recorder. This is a rejected translation experiment,
not a device tree generator or validation of hardware register behavior.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/pinctrl-audit'
DRIVER = 'kernel_device_modules-6.6/drivers/pinctrl/mediatek/pinctrl-paris.c'
GENERIC = 'drivers/pinctrl/pinconf-generic.c'


def verified_source(path, manifest):
    item = next(item for item in manifest['files'] if item['path'] == path)
    data = (EVIDENCE / path).read_bytes()
    actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
    if actual != item['blob']:
        raise ValueError('Source identity mismatch: ' + path)
    return data.decode()


def audit():
    manifest = json.loads((EVIDENCE / 'sources.json').read_text())
    driver = verified_source(DRIVER, manifest)
    generic = verified_source(GENERIC, manifest)
    stock_manifest = json.loads((EVIDENCE / 'stock/sources.json').read_text())
    for item in stock_manifest['files']:
        data = (EVIDENCE / 'stock' / item['path']).read_bytes()
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if actual != item['blob']:
            raise ValueError('Stock pin source identity mismatch: ' + item['path'])
    setter = driver[driver.index('static int mtk_pinconf_set('):]
    cases = ''
    for begin, end in (
            ('PIN_CONFIG_INPUT_ENABLE', 'PIN_CONFIG_SLEW_RATE'),
            ('PIN_CONFIG_OUTPUT', 'PIN_CONFIG_INPUT_SCHMITT'),
            ('PIN_CONFIG_INPUT_SCHMITT', 'PIN_CONFIG_DRIVE_STRENGTH')):
        start = setter.index('\tcase ' + begin + ':')
        stop = setter.index('\tcase ' + end + ':', start + 1)
        cases += setter[start:stop]
    table_start = generic.index('static const struct pinconf_generic_params dt_params[]')
    table = generic[table_start:generic.index('\n};', table_start) + 3]
    parser_start = generic.index('static void parse_dt_cfg(')
    parser = generic[parser_start:generic.index('\n}', parser_start) + 2]
    params = list(dict.fromkeys(re.findall(r'PIN_CONFIG_\w+', table)))
    rows = []
    generated = ROOT / 'evidence/dct-generator/generated'
    generation = json.loads((generated / 'report.json').read_text())
    for board in ('evergo', 'evergreen'):
        data = (generated / board / 'cust.dtsi').read_bytes()
        if hashlib.sha256(data).hexdigest() != generation['boards'][board]['generated_dtsi_sha256']:
            raise ValueError('Generated board identity mismatch: ' + board)
        block = re.search(r'gpio_init_default\s*=\s*(.*?);', data.decode(), re.S)
        for values in re.findall(r'<([\d\s]+)>', block.group(1)):
            row = tuple(map(int, values.split()))
            if len(row) != 7:
                raise ValueError('Invalid legacy pin tuple')
            rows.append((board, row))
    c_rows = ',\n'.join('{' + ','.join(map(str, row)) + '}' for _, row in rows)
    program = r'''
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
#define EINVAL 22
#define pr_debug(...) ((void)0)
enum pin_config_param { PARAMS };
struct pinconf_generic_params { const char *property; enum pin_config_param param; u32 default_value; };
struct device_node { int direction, output, schmitt; };
static int of_property_read_u32(struct device_node *np, const char *property, u32 *value) {
    (void)value;
    if ((!strcmp(property, "input-enable") && !np->direction) ||
        (!strcmp(property, "input-schmitt-enable") && np->schmitt) ||
        (!strcmp(property, "input-schmitt-disable") && !np->schmitt) ||
        (!strcmp(property, "output-high") && np->direction && np->output) ||
        (!strcmp(property, "output-low") && np->direction && !np->output))
        return -1; /* Present boolean: parser must use table default. */
    return -EINVAL;
}
static unsigned long pinconf_to_config_packed(enum pin_config_param param, u32 value) {
    return ((unsigned long)param << 16) | value;
}
TABLE
/* Keep the original parser's signed loop index and unsigned count unchanged. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wsign-compare"
PARSER
#pragma GCC diagnostic pop
enum { PINCTRL_PIN_REG_IES, PINCTRL_PIN_REG_DIR, PINCTRL_PIN_REG_DO, PINCTRL_PIN_REG_SMT };
enum { MTK_INPUT, MTK_OUTPUT };
static int registers[4];
static int mtk_hw_set_value(void *hw, void *desc, unsigned int reg, u32 value) {
    (void)hw; (void)desc;
    assert(reg < 4);
    registers[reg] = (int)value;
    return 0;
}
static int apply(enum pin_config_param param, u32 arg) {
    void *hw = NULL, *desc = NULL;
    int err = 0;
    switch (param) {
CASES
    default: assert(0);
    }
    return err;
}
int main(void) {
    const int rows[][7] = { ROWS };
    for (unsigned int i = 0; i < sizeof(rows) / sizeof(rows[0]); ++i) {
        struct device_node node = { rows[i][2], rows[i][3], rows[i][6] };
        unsigned long cfg[8];
        unsigned int count = 0;
        for (unsigned int reg = 0; reg < 4; ++reg) registers[reg] = -1;
        parse_dt_cfg(&node, dt_params, sizeof(dt_params) / sizeof(dt_params[0]), cfg, &count);
        assert(count == 2);
        for (unsigned int n = 0; n < count; ++n)
            assert(apply((enum pin_config_param)(cfg[n] >> 16), cfg[n] & 0xffffU) == 0);
        assert(registers[PINCTRL_PIN_REG_SMT] == node.schmitt);
        if (node.direction) assert(registers[PINCTRL_PIN_REG_DO] == node.output);
        printf("%u %d\n", i, registers[PINCTRL_PIN_REG_DIR]);
    }
    return 0;
}
'''.replace('PARAMS', ', '.join(params)).replace('TABLE', table).replace(
        'PARSER', parser).replace('CASES', cases).replace('ROWS', c_rows)
    with tempfile.TemporaryDirectory(prefix='everpal-pinconf-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        binary = Path(directory) / 'pinconf-check'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-x',
                        'c', '-', '-o', str(binary)], input=program, text=True,
                       check=True, timeout=30)
        result = subprocess.run([str(binary)], text=True, capture_output=True,
                                check=True, timeout=30)
    observations = [tuple(map(int, line.split())) for line in result.stdout.splitlines()]
    if [index for index, _ in observations] != list(range(len(rows))):
        raise ValueError('Incomplete host register observations')
    boards = {}
    for board in ('evergo', 'evergreen'):
        mismatches = []
        expected = []
        for (name, row), (_, direction) in zip(rows, observations):
            if name != board:
                continue
            if row[2] == 0 and row[6] == 0:
                expected.append(row[0])
            if direction != row[2]:
                mismatches.append({'pin': row[0], 'legacy_tuple': list(row),
                                   'expected_direction': row[2],
                                   'observed_direction': direction})
        if [item['pin'] for item in mismatches] != expected or len(expected) != 9:
            raise ValueError('Unexpected pinconf direction-coupling result: ' + board)
        boards[board] = {'checked_pin_count': sum(name == board for name, _ in rows),
                         'direction_mismatches': mismatches}
        print(f'PASS: {board}: rejected direct translation reproduces nine input-to-output changes')
        print('Affected pins:', expected)
    report = {
        'source': {key: manifest[key] for key in ('repository', 'revision')},
        'stock_reference_source': {key: stock_manifest[key]
                                   for key in ('repository', 'revision')},
        'experiment': 'Rejected direct mapping: input-enable or output-high/low plus input-schmitt-enable/disable',
        'property_order': re.findall(r'\{\s*"([^"]+)"', table),
        'legacy_tuple_fields': ['pin', 'mode', 'direction_0_input_1_output',
                                'output_latch', 'pull_enable', 'pull_select_high', 'schmitt_enable'],
        'boards': boards,
        'limitations': ['Host register recorder, not hardware register validation',
                        'Bias, mux ownership, boot handoff and consumer of gpio_init_default unresolved',
                        'No converted device tree or pinctrl-driver fix is integrated'],
    }
    (EVIDENCE / 'board-pinconf-report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    audit()
