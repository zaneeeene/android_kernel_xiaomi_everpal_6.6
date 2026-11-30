#!/usr/bin/env python3
"""Compile shared pinned BSP/stock sensor constants and print their differences."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent / 'evidence/bsp-platform-audit'
HEADERS = {
    'bsp': ROOT / 'bsp/kernel_device_modules-6.6/drivers/misc/mediatek/sensor/2.0/core/hf_sensor_type.h',
    'stock': ROOT / 'stock/drivers/misc/mediatek/sensor/2.0/core/hf_sensor_type.h',
}


def main():
    names = {label: set(re.findall(r'\b(?:SENSOR_TYPE|ID)_[A-Z0-9_]+\b',
                                  path.read_text()))
             for label, path in HEADERS.items()}
    shared = sorted(names['bsp'] & names['stock'])
    values = {}
    with tempfile.TemporaryDirectory(prefix='everpal-sensor-enum-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        for label, path in HEADERS.items():
            program = ('#include <stdio.h>\n#include "' + str(path) +
                       '"\nint main(void) {\n' + ''.join(
                           f'printf("{name}=%d\\n", {name});\n'
                           for name in shared) + 'return 0; }\n')
            binary = Path(directory) / label
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-x', 'c', '-', '-o', str(binary)], input=program,
                           text=True, check=True)
            output = subprocess.check_output([str(binary)], text=True)
            values[label] = {key: int(value) for key, value in
                             (line.split('=') for line in output.splitlines())}
    report = {
        'comparison': 'BSP OPPO algorithm disabled versus pinned Xiaomi stock header; compiled enum values, not firmware observations',
        'shared_constant_count': len(shared),
        'mismatches': {name: {label: values[label][name] for label in HEADERS}
                       for name in shared
                       if values['bsp'][name] != values['stock'][name]},
    }
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
