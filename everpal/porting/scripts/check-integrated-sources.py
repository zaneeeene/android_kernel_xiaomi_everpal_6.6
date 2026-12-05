#!/usr/bin/env python3
"""Reject drift between attributed overlay inputs and active kernel drivers."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
KERNEL = ROOT.parent.parent
PAIRS = {
    'aw8697': 'drivers/input/misc/aw8697-everpal',
    'xiaomi-touch': 'drivers/input/touchscreen/xiaomi-everpal',
    'ds28e16': 'drivers/misc/maxim-everpal',
    'k16a': 'kernel_device_modules-6.6/drivers/gpu/drm/panel',
    'lm36273': 'kernel_device_modules-6.6/drivers/gpu/drm/panel/lm36273-everpal',
    'nt36672c': 'kernel_device_modules-6.6/drivers/input/touchscreen/nt36672c-everpal',
    'hardware-info': 'kernel_device_modules-6.6/drivers/misc/everpal-hardware-info',
}


def main():
    checked = 0
    failures = []
    for name, destination in PAIRS.items():
        sources = sorted(path for path in (ROOT/'drivers'/name).iterdir()
                         if path.suffix in ('.c', '.h'))
        if not sources:
            failures.append('No attributed sources for ' + name)
        for source in sources:
            target = KERNEL/destination/source.name
            checked += 1
            if not target.is_file():
                failures.append('Missing active driver: ' + str(target.relative_to(KERNEL)))
            elif target.read_bytes() != source.read_bytes():
                failures.append('Source drift: ' + str(target.relative_to(KERNEL)))
    if failures:
        print('\n'.join(failures), file=sys.stderr)
        return 1
    print(f'All {checked} active driver files match their attributed overlay inputs.')
    print('Source equality does not establish configuration coverage or hardware behavior.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
