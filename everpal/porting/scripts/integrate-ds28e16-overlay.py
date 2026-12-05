#!/usr/bin/env python3
"""Stage the genuine battery authentication sources in a disposable BSP checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent


def integrate(kernel):
    patch = ROOT / 'patches/bsp-ds28e16-power-supply.patch'
    # Check every target before staging or changing any build entry point.
    subprocess.run(['git', '-C', str(kernel), 'apply', '--check', str(patch)], check=True)
    destination = kernel / 'drivers/misc/maxim-everpal'
    if destination.exists():
        raise ValueError('Refusing to overwrite an existing battery overlay')
    destination.mkdir(parents=True)
    files = {}
    for source in sorted((ROOT / 'drivers/ds28e16').iterdir()):
        if source.suffix not in ('.c', '.h') and source.name not in ('Kconfig', 'Makefile', 'README.md'):
            continue
        target = destination / source.name
        shutil.copyfile(source, target)
        files[str(target.relative_to(kernel))] = hashlib.sha256(target.read_bytes()).hexdigest()
    subprocess.run(['git', '-C', str(kernel), 'apply', str(patch)], check=True)
    return {'files': files, 'patch_sha256': hashlib.sha256(patch.read_bytes()).hexdigest(),
            'hardware_validated': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    args = parser.parse_args()
    print(json.dumps(integrate(args.kernel.resolve(strict=True)), indent=2))
