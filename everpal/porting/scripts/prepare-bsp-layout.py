#!/usr/bin/env python3
"""Repair audited vendor symlinks in a disposable BSP checkout.

Only tracked dangling links that point to ../vendor outside the kernel root
are eligible, and only when the corresponding in-tree vendor target exists.
Two explicit source-verified exceptions fix an absent fingerprint directory
name and a DFR include link. Their destination Git tree IDs must match the pin.
No Kconfig, Makefile, driver or other regular file is changed.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


# Evidence: evidence/bsp-link-target-audit.json and docs/PROVENANCE.md.
EXCEPTIONS = {
    'kernel_device_modules-6.6/drivers/input/fingerprint': (
        '../../../../vendor/oplus/secure/biometrics/fingerprints/bsp/non_uff_drivers',
        'vendor/oplus/secure/biometrics/fingerprints/bsp/drivers',
        '5e3a643c27a9834a2ece6c69145deabd36010cdc'),
    'vendor/oplus/kernel/dfr/soc/oplus/dfr/include': (
        '../../include/', 'vendor/oplus/kernel/dfr/include',
        'e62d22cd104e0fcc5cba109875cb41958e7b6ad9'),
}


def prepare(kernel):
    kernel = kernel.resolve(strict=True)
    index = subprocess.check_output(
        ['git', '-C', str(kernel), 'ls-files', '--stage', '-z'])
    planned, tracked = [], []
    for row in index.split(b'\0'):
        if not row:
            continue
        metadata, name = row.split(b'\t', 1)
        if metadata.split()[0] != b'120000':
            continue
        relative = os.fsdecode(name)
        link = kernel / relative
        if not link.is_symlink():
            raise ValueError(f'Tracked symlink is not a symlink: {relative}')
        tracked.append(relative)
        if link.exists():
            continue
        old = os.readlink(link)
        if relative in EXCEPTIONS:
            expected, destination, tree = EXCEPTIONS[relative]
            if old != expected:
                raise ValueError(f'Unexpected link target: {relative}: {old}')
            target = kernel / destination
            actual_tree = subprocess.check_output(
                ['git', '-C', str(kernel), 'rev-parse', f'HEAD:{destination}'],
                text=True).strip()
            if (actual_tree != tree or not target.is_dir() or
                    not target.resolve().is_relative_to(kernel)):
                raise ValueError(f'Unverified exception destination: {destination}')
            planned.append({'path': relative, 'old_target': old,
                            'new_target': os.path.relpath(target, link.parent),
                            'destination_tree': tree})
            continue
        match = re.fullmatch(r'(?:\.\./)+vendor/(.+)', old)
        suffix = Path(match[1]) if match else None
        if suffix is None or '..' in suffix.parts:
            continue
        original = Path(os.path.normpath(link.parent / old))
        target = kernel / 'vendor' / suffix
        expected_original = kernel.parent / 'vendor' / suffix
        if (original != expected_original or not target.exists() or
                not target.resolve().is_relative_to(kernel)):
            continue
        planned.append({'path': relative, 'old_target': old,
                        'new_target': os.path.relpath(target, link.parent)})
    for entry in planned:
        link = kernel / entry['path']
        link.unlink()
        link.symlink_to(entry['new_target'])
    # Resolve after the entire repair batch: links through a repaired directory
    # can become valid without needing their own target changed.
    unresolved = [{'path': relative, 'target': os.readlink(kernel / relative)}
                  for relative in tracked if not (kernel / relative).exists()]
    return {'repairs': planned, 'unresolved_dangling_links': unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.kernel), indent=2))


if __name__ == '__main__':
    main()
