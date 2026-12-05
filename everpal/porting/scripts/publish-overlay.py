#!/usr/bin/env python3
"""Commit a small directory into an existing GitHub branch without a checkout.

Uses the authenticated gh CLI; credentials are never included in command text.
Only paths provided by the overlay are changed. Concurrent branch updates cause
a non-fast-forward rejection instead of overwriting someone else's commits.
"""
import argparse
import json
from pathlib import Path
import subprocess


def api(path, payload=None):
    args = ['gh', 'api', path]
    if payload is not None:
        args += ['--method', 'POST', '--input', '-']
    result = subprocess.run(args, input=json.dumps(payload) if payload else None,
                            text=True, check=True, capture_output=True)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository')
    parser.add_argument('branch')
    parser.add_argument('overlay', type=Path)
    parser.add_argument('--message', required=True)
    args = parser.parse_args()
    prefix = f'repos/{args.repository}'
    ref = api(f'{prefix}/git/ref/heads/{args.branch}')
    parent = ref['object']['sha']
    commit = api(f'{prefix}/git/commits/{parent}')
    files = []
    for path in sorted(args.overlay.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'Symlinks not permitted: {path}')
        if path.is_file():
            files.append({'path': path.relative_to(args.overlay).as_posix(),
                          'mode': '100755' if path.stat().st_mode & 0o111 else '100644',
                          'type': 'blob', 'content': path.read_text()})
    if not files:
        raise ValueError('Overlay is empty')
    tree = api(f'{prefix}/git/trees', {'base_tree': commit['tree']['sha'], 'tree': files})
    updated = api(f'{prefix}/git/commits', {'message': args.message,
                  'tree': tree['sha'], 'parents': [parent]})
    subprocess.run(['gh', 'api', f'{prefix}/git/refs/heads/{args.branch}',
                    '--method', 'PATCH', '--input', '-'], check=True,
                   input=json.dumps({'sha': updated['sha'], 'force': False}), text=True,
                   capture_output=True)
    print(f'https://github.com/{args.repository}/commit/{updated["sha"]}')


if __name__ == '__main__':
    main()
