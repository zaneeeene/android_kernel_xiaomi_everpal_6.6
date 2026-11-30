#!/usr/bin/env python3
"""Repair the one-level vendor symlink relocation in a disposable BSP checkout.

Only tracked dangling links that point to ../vendor outside the kernel root
are eligible, and only when the corresponding in-tree vendor target exists.
No Kconfig, Makefile, driver or other regular file is changed.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def prepare(kernel):
    kernel = kernel.resolve(strict=True)
    index = subprocess.check_output(
        ['git', '-C', str(kernel), 'ls-files', '--stage', '-z'])
    planned, unresolved = [], []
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
        if link.exists():
            continue
        old = os.readlink(link)
        match = re.fullmatch(r'(?:\.\./)+vendor/(.+)', old)
        suffix = Path(match[1]) if match else None
        if suffix is None or '..' in suffix.parts:
            unresolved.append({'path': relative, 'target': old})
            continue
        original = Path(os.path.normpath(link.parent / old))
        target = kernel / 'vendor' / suffix
        expected_original = kernel.parent / 'vendor' / suffix
        if (original != expected_original or not target.exists() or
                not target.resolve().is_relative_to(kernel)):
            unresolved.append({'path': relative, 'target': old})
            continue
        planned.append({'path': relative, 'old_target': old,
                        'new_target': os.path.relpath(target, link.parent)})
    for entry in planned:
        link = kernel / entry['path']
        link.unlink()
        link.symlink_to(entry['new_target'])
    return {'repairs': planned, 'unresolved_dangling_links': unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.kernel), indent=2))


if __name__ == '__main__':
    main()
