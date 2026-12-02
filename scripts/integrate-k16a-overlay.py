#!/usr/bin/env python3
"""Stage both real K16A panels and their providers into a disposable BSP tree."""
import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
DM = Path('kernel_device_modules-6.6')


def append_once(path, entry):
    text = path.read_text()
    if entry not in text:
        path.write_text(text.rstrip() + '\n\n' + entry + '\n')


def integrate(kernel):
    panel = kernel / DM / 'drivers/gpu/drm/panel'
    destinations = {
        'k16a': panel,
        'lm36273': panel / 'lm36273-everpal',
        'nt36672c': kernel / DM / 'drivers/input/touchscreen/nt36672c-everpal',
        'hardware-info': kernel / DM / 'drivers/misc/everpal-hardware-info',
    }
    copied = []
    for source, destination in destinations.items():
        destination.mkdir(parents=True, exist_ok=True)
        for path in sorted((ROOT / 'drivers' / source).iterdir()):
            if not path.is_file() or (source == 'k16a' and path.name in ('Kconfig', 'Makefile')):
                continue
            target = destination / path.name
            shutil.copyfile(path, target)
            copied.append(str(target.relative_to(kernel)))
        append_once(panel / 'Kconfig', (ROOT / 'drivers' / source / 'Kconfig').read_text().strip())
    for source in (ROOT / 'drivers/lm36273/lcm_cust_common.h',
                   ROOT / 'drivers/nt36672c/panel_api.h',
                   ROOT / 'drivers/nt36672c/hardware_info.h'):
        shutil.copyfile(source, panel / source.name)
        copied.append(str((panel / source.name).relative_to(kernel)))
    for entry in (ROOT / 'drivers/k16a/Makefile').read_text().splitlines():
        append_once(panel / 'Makefile', entry)
    for entry in (
        'obj-$(CONFIG_EVERPAL_LM36273) += gpu/drm/panel/lm36273-everpal/',
        'obj-$(CONFIG_EVERPAL_NT36672C) += input/touchscreen/nt36672c-everpal/',
        'obj-$(CONFIG_EVERPAL_HARDWARE_INFO) += misc/everpal-hardware-info/',
    ):
        append_once(kernel / DM / 'drivers/Makefile', entry)
    return {'copied': copied, 'hardware_or_dt_validated': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    args = parser.parse_args()
    print(json.dumps(integrate(args.kernel.resolve(strict=True)), indent=2))
