#!/usr/bin/env python3
"""Stage both real K16A panels and their providers into a disposable BSP tree."""
import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
DM = Path('kernel_device_modules-6.6')
KBUILD_ANCHOR = 'obj-y += drivers/gpu/drm/panel/'
PROVIDERS = (
    ('EVERPAL_LM36273', 'drivers/gpu/drm/panel/lm36273-everpal/'),
    ('EVERPAL_NT36672C', 'drivers/input/touchscreen/nt36672c-everpal/'),
    ('EVERPAL_HARDWARE_INFO', 'drivers/misc/everpal-hardware-info/'),
)


def append_once(path, entry):
    text = path.read_text()
    if entry not in text:
        path.write_text(text.rstrip() + '\n\n' + entry + '\n')


def integrate(kernel):
    panel = kernel / DM / 'drivers/gpu/drm/panel'
    # The pinned BSP traverses driver subdirectories directly from Kbuild;
    # there is no drivers/Makefile. Keep new providers inside its existing
    # DEVICE_MODULES_ALLOW_BUILTIN guard, beside the real panel traversal.
    kbuild_path = kernel / DM / 'Kbuild'
    kbuild = kbuild_path.read_text()
    if kbuild.splitlines().count(KBUILD_ANCHOR) != 1:
        raise ValueError('Expected one matched BSP panel traversal in Kbuild')
    for name in ('Kconfig', 'Makefile'):
        if not (panel / name).is_file():
            raise ValueError('Missing matched BSP panel build file: ' + name)
    additions = [f'obj-$(CONFIG_{symbol}) += {directory}'
                 for symbol, directory in PROVIDERS
                 if f'obj-$(CONFIG_{symbol}) += {directory}' not in kbuild.splitlines()]
    if additions:
        kbuild = kbuild.replace(KBUILD_ANCHOR + '\n',
                                KBUILD_ANCHOR + '\n\n' + '\n'.join(additions) + '\n', 1)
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
    if additions:
        kbuild_path.write_text(kbuild)
    return {'copied': copied, 'hardware_or_dt_validated': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    args = parser.parse_args()
    print(json.dumps(integrate(args.kernel.resolve(strict=True)), indent=2))
