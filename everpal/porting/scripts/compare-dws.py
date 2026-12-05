#!/usr/bin/env python3
"""Compare published DWS XML settings without generating or changing device trees."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def read_settings(path):
    data = path.read_bytes()
    values = {}

    def store(key, value):
        if key in values:
            raise ValueError(f'{path}: ambiguous duplicate XML path {key}')
        values[key] = value

    def walk(node, parent):
        name = node.tag
        if 'name' in node.attrib:
            name += f'[@name={node.attrib["name"]}]'
        current = parent + '/' + name
        for key, value in node.attrib.items():
            store(current + '/@' + key, value)
        if not len(node):
            store(current, (node.text or '').strip())
        for child in node:
            walk(child, current)

    walk(ET.fromstring(data), '')
    return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}, values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    before_meta, before = read_settings(args.before)
    after_meta, after = read_settings(args.after)
    changes = [{'path': key, 'before': before.get(key), 'after': after.get(key)}
               for key in sorted(before.keys() | after.keys())
               if before.get(key) != after.get(key)]
    print(json.dumps({'before': before_meta, 'after': after_meta,
                      'changes': changes}, indent=2))


if __name__ == '__main__':
    main()
