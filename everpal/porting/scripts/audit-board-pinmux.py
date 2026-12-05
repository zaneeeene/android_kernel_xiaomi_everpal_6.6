#!/usr/bin/env python3
"""Check regenerated legacy board muxes against pinned 6.6 binding/runtime data.

This checks mux identities only. It does not validate bias, direction, drive,
ownership, boot sequencing, peripheral states or a complete device tree.
"""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/pinctrl-audit'
BASE = Path('kernel_device_modules-6.6')


def audit():
    manifest = json.loads((EVIDENCE / 'sources.json').read_text())
    for item in manifest['files']:
        data = (EVIDENCE / item['path']).read_bytes()
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if actual != item['blob']:
            raise ValueError(f'Pin source identity mismatch: {item["path"]}')
    binding = (EVIDENCE / BASE / 'include/dt-bindings/pinctrl/mt6833-pinfunc.h').read_text()
    runtime = (EVIDENCE / BASE / 'drivers/pinctrl/mediatek/pinctrl-mtk-mt6833.h').read_text()
    macros = {}
    for name, pin, function, mode in re.findall(
            r'#define\s+(PINMUX_GPIO(\d+)__FUNC_(\w+))\s+'
            r'\(MTK_PIN_NO\(\d+\)\s*\|\s*(\d+)\)', binding):
        macros[(int(pin), int(mode))] = (name, function)
    functions = {}
    runtime_pins = set()
    for block in runtime.split('MTK_PIN_NODRV(')[1:]:
        match = re.match(r'\s*(\d+),\s*"GPIO\d+"', block)
        if match is None:
            raise ValueError('Unrecognized runtime pin descriptor')
        pin = int(match.group(1))
        runtime_pins.add(pin)
        for mode, name in re.findall(r'MTK_FUNCTION\((\d+),\s*"([^"]+)"\)', block):
            functions[(pin, int(mode))] = name

    generated = ROOT / 'evidence/dct-generator/generated'
    generation = json.loads((generated / 'report.json').read_text())
    boards = {}
    all_rows = {}
    for board in ('evergo', 'evergreen'):
        data = (generated / board / 'cust.dtsi').read_bytes()
        if hashlib.sha256(data).hexdigest() != generation['boards'][board]['generated_dtsi_sha256']:
            raise ValueError(f'Generated board identity mismatch: {board}')
        block = re.search(r'gpio_init_default\s*=\s*(.*?);', data.decode(), re.S)
        if block is None:
            raise ValueError(f'Missing legacy pin tuples: {board}')
        rows = [tuple(map(int, row.split()))
                for row in re.findall(r'<([\d\s]+)>', block.group(1))]
        checked = []
        for row in rows:
            pin, mode = row[:2]
            macro, name = macros[(pin, mode)]
            if functions[(pin, mode)] != name:
                raise ValueError(f'Binding/runtime function mismatch: {board} GPIO{pin}')
            checked.append({'pin': pin, 'mode': mode, 'macro': macro,
                            'function': name, 'legacy_tuple': list(row)})
        if len({row[0] for row in rows}) != len(rows):
            raise ValueError(f'Duplicate legacy GPIO: {board}')
        all_rows[board] = {item['pin']: item for item in checked}
        boards[board] = {'verified_pin_count': len(checked),
                         'runtime_pins_without_legacy_init': sorted(
                             runtime_pins - all_rows[board].keys()),
                         'pins': checked}
    changed = generation['changed_gpio_init_pins']
    report = {
        'source': {key: manifest[key] for key in ('repository', 'revision')},
        'boards': boards,
        'changed_pins': {str(pin): {board: all_rows[board][pin]
                                  for board in boards} for pin in changed},
        'limitations': ['Mux identity only; not a complete 6.6 pinctrl conversion',
                        'Legacy tuple bias, output, direction and Schmitt behavior need mapping',
                        'Pins omitted from legacy init are not assigned new defaults',
                        'Ownership, boot sequencing, DT compilation and hardware unvalidated'],
    }
    (EVIDENCE / 'board-pinmux-report.json').write_text(json.dumps(report, indent=2) + '\n')
    for board, result in boards.items():
        print(f'PASS: {board}: {result["verified_pin_count"]} muxes match 6.6 binding and runtime function names')
        print('Preserved omitted legacy-init pins:', result['runtime_pins_without_legacy_init'])


if __name__ == '__main__':
    audit()
