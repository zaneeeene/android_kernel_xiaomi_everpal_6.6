#!/usr/bin/env python3
"""Verify the pinned DCT generator against stock, then regenerate both boards.

Outputs are legacy source evidence, not a 6.6 board integration. The generator
runs from verified copies in temporary storage. Its volatile banner timestamp
is fixed explicitly; all other bytes must match the published evergo output.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/dct-generator'
STOCK = ROOT / 'evidence/stock/drivers/misc/mediatek/dws/mt6853'
STAMP = '1970-01-01 00:00:00'
BANNER_STAMP = re.compile(r'(?m)^ \* \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
RUNNER = '''import runpy, sys
from unittest.mock import patch
source, dws, output = sys.argv[1:]
sys.path.insert(0, source)
sys.argv = [source + '/DrvGen.py', dws, output, output, 'cust_dtsi']
with patch('time.strftime', return_value='1970-01-01 00:00:00'):
    runpy.run_path(source + '/DrvGen.py', run_name='__main__')
'''


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify_blob(path, expected):
    data = path.read_bytes()
    actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
    if actual != expected:
        raise ValueError(f'Source identity mismatch: {path}')
    return data


def normalized_banner(data):
    text, count = BANNER_STAMP.subn(' * ' + STAMP, data.decode())
    if count != 1:
        raise ValueError('Expected exactly one generated banner timestamp')
    return text.encode()


def generate(output):
    manifest = json.loads((EVIDENCE / 'sources.json').read_text())
    for item in manifest['files']:
        verify_blob(EVIDENCE / 'source' / item['path'], item['sha'])
    stock_source = json.loads((EVIDENCE / 'stock-source.json').read_text())
    stock_bytes = verify_blob(EVIDENCE / 'stock' / stock_source['path'],
                              stock_source['blob'])
    dws_manifest = json.loads((ROOT / 'evidence/dws-tree-audit.json').read_text())
    dws_entries = {Path(item['path']).name: item
                   for item in dws_manifest['stock']['entries']}
    inputs = {board: verify_blob(STOCK / (board + '.dws'),
                                dws_entries[board + '.dws']['sha'])
              for board in ('evergo', 'evergreen')}

    generated = {}
    logs = {}
    with tempfile.TemporaryDirectory(prefix='everpal-dct-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        temporary = Path(directory)
        source = temporary / 'source'
        shutil.copytree(EVIDENCE / 'source', source)
        for board in inputs:
            destination = temporary / board
            destination.mkdir()
            result = subprocess.run(
                [sys.executable, '-B', '-c', RUNNER, str(source),
                 str(STOCK / (board + '.dws')), str(destination)],
                cwd=source, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)
            generated[board] = (destination / 'cust.dtsi').read_bytes()
            # Remove machine-specific paths from evidence logs only.
            logs[board] = (result.stdout + result.stderr).replace(
                str(temporary), '<temporary>').replace(str(ROOT), '<porting>')

    if generated['evergo'] != normalized_banner(stock_bytes):
        raise ValueError('Regenerated evergo differs from stock beyond timestamp')

    # Compare concrete legacy pin tuples and the only changed device placement.
    pins = {}
    for board, data in generated.items():
        text = data.decode()
        block = re.search(r'gpio_init_default\s*=\s*(.*?);', text, re.S)
        if not block:
            raise ValueError(f'Missing GPIO initialization: {board}')
        rows = [tuple(map(int, row.split()))
                for row in re.findall(r'<([\d\s]+)>', block.group(1))]
        pins[board] = {row[0]: row[1:] for row in rows}
        if len(rows) != len(pins[board]) or any(len(row) != 7 for row in rows):
            raise ValueError(f'Invalid or duplicate GPIO tuple: {board}')
        expected_bus = 'i2c3' if board == 'evergo' else 'i2c7'
        bus = None
        found = []
        for line in text.splitlines():
            match = re.match(r'&(i2c\d+)\s*\{', line)
            if match:
                bus = match.group(1)
            if 'nfc_mtk:nfc@08' in line:
                found.append(bus)
        if found != [expected_bus]:
            raise ValueError(f'Unexpected NFC placement: {board}: {found}')
    if pins['evergo'].keys() != pins['evergreen'].keys():
        raise ValueError('Board GPIO sets differ')
    changed_pins = sorted(pin for pin in pins['evergo']
                          if pins['evergo'][pin] != pins['evergreen'][pin])
    if changed_pins != [23, 24, 25, 26, 88, 103, 104, 111, 112]:
        raise ValueError(f'Unexpected board pin differences: {changed_pins}')

    output.mkdir(parents=True, exist_ok=True)
    for board, data in generated.items():
        destination = output / board
        destination.mkdir(exist_ok=True)
        (destination / 'cust.dtsi').write_bytes(data)
        (destination / 'generation.log').write_text(logs[board])
    diff = ''.join(difflib.unified_diff(
        generated['evergo'].decode().splitlines(True),
        generated['evergreen'].decode().splitlines(True),
        fromfile='evergo/cust.dtsi', tofile='evergreen/cust.dtsi'))
    (output / 'evergo-evergreen.diff').write_text(diff)
    report = {
        'generator': {key: manifest[key] for key in ('repository', 'revision')},
        'stock': stock_source,
        'comparison': 'Exact byte match after replacing only the banner timestamp',
        'fixed_generation_timestamp': STAMP,
        'timestamp_note': 'Deterministic placeholder, not an original generation date',
        'evergo_matches_published_stock_except_timestamp': True,
        'changed_gpio_init_pins': changed_pins,
        'nfc_bus': {'evergo': 'i2c3', 'evergreen': 'i2c7'},
        'boards': {board: {'dws_sha256': sha256(inputs[board]),
                           'generated_dtsi_sha256': sha256(data),
                           'generated_bytes': len(data)}
                   for board, data in generated.items()},
        'limitations': ['Legacy 4.14 source format; not integrated into 6.6',
                        '6.6 bindings, DT compilation and hardware unvalidated'],
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: evergo matches published stock except its banner timestamp')
    print('Generated both legacy board includes with verified sources:', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=EVIDENCE / 'generated')
    generate(parser.parse_args().output.resolve())
