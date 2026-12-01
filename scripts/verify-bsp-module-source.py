#!/usr/bin/env python3
"""Verify the BSP's module-loader source files against the pinned ACK blobs."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(source_tree):
    source_tree = source_tree.resolve(strict=True)
    manifest = json.loads(
        (ROOT / 'evidence/module-export-audit/ack/sources.json').read_text())
    ack = json.loads((ROOT / 'sources.lock.json').read_text())['ack']
    require(manifest['revision'] == ack['revision'], 'ACK source pin drift')
    bsp = manifest['bsp_source_verification']
    files = {row['path']: row['blob'] for row in manifest['files']}
    expected_files = bsp['matching_files']
    require(set(files) == set(expected_files),
            'Pinned module-loader source file set changed')

    def git(*args):
        result = subprocess.run(['git', '-C', str(source_tree), *args],
                                capture_output=True, text=True)
        require(result.returncode == 0, 'git ' + ' '.join(args) + ': ' + result.stderr)
        return result.stdout.strip()

    revision = git('rev-parse', 'HEAD')
    actual = {path: git('rev-parse', f'HEAD:{path}') for path in expected_files}
    for path in expected_files:
        require(actual[path] == files[path],
                f'BSP module-loader source differs from pinned ACK: {path}')
    return {
        'repository': bsp['repository'],
        'revision': revision,
        'verified_against': {
            'repository': manifest['repository'],
            'revision': manifest['revision'],
        },
        'matching_files': expected_files,
        'file_blobs': actual,
        'unpatched_head_verified': True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_tree', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = verify(args.source_tree)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
