#!/usr/bin/env python3
"""Reject silently missing required everpal configuration after olddefconfig."""
import argparse
from pathlib import Path
import sys


def read_config(path):
    result = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith('CONFIG_') and '=' in line:
            key, value = line.split('=', 1)
            if key in result and result[key] != value:
                raise ValueError(f'{path}: conflicting definitions for {key}')
            result[key] = value
        elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
            result[line[2:-11]] = 'n'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('--required', type=Path,
                        default=Path(__file__).resolve().parent.parent /
                        'configs/everpal-required.config')
    args = parser.parse_args()
    actual, required = read_config(args.config), read_config(args.required)
    failures = []
    for key, expected in required.items():
        found = actual.get(key, 'n')
        # A required driver may be built in or modular; n never satisfies it.
        matches = found in ('y', 'm') if expected in ('y', 'm') else found == expected
        if not matches:
            failures.append(f'{key}: required {expected}, resolved {found}')
    if failures:
        print('Everpal configuration is incomplete:', file=sys.stderr)
        print('\n'.join(failures), file=sys.stderr)
        return 1
    print(f'All {len(required)} required configuration entries are present.')
    print('Configuration coverage alone does not prove driver functionality.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
