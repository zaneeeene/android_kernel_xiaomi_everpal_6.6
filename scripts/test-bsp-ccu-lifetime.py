#!/usr/bin/env python3
"""Check actual CCU lookup functions against pinned ACK reference contracts.

Only underlying OF parsing/bus lookup services are simulated in host fixtures.
The returned platform-device reference remains owned by the caller. Driver
binding, duplicate exports, firmware and camera hardware remain unvalidated.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / 'evidence/platform-export-audit'
REMOTE = Path('kernel_device_modules-6.6/drivers/remoteproc')
NAMES = ('mtk_ccu_isp71.c', 'mtk_ccu_isp71_mssv.c')


class CcuLifetimeChecks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(
            prefix='everpal-ccu-lifetime-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(directory.cleanup)
        self.tree = Path(directory.name)
        for name in NAMES:
            path = self.tree / REMOTE / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(EVIDENCE / 'bsp' / REMOTE / name, path)
        for options in (['--check'], []):
            subprocess.run(['git', 'apply', *options,
                            str(ROOT / 'patches/bsp-ccu-node-lifetime.patch')],
                           cwd=self.tree, check=True, capture_output=True)

    def test_pinned_source_identities_and_exact_scope(self):
        for family in ('bsp', 'ack'):
            directory = EVIDENCE / family
            manifest = json.loads((directory / 'sources.json').read_text())
            for row in manifest['files']:
                data = (directory / row['path']).read_bytes()
                self.assertEqual(hashlib.sha1(f'blob {len(data)}\0'.encode()
                                             + data).hexdigest(), row['blob'], row['path'])
        for name in NAMES:
            original = (EVIDENCE / 'bsp' / REMOTE / name).read_text()
            expected = original.replace(
                'ccu_pdev = of_find_device_by_node(ccu_node);',
                'ccu_pdev = of_find_device_by_node(ccu_node);\n\tof_node_put(ccu_node);')
            self.assertEqual(expected.count('\t\tof_node_put(ccu_node);'), 1)
            expected = expected.replace('\t\tof_node_put(ccu_node);\n', '')
            self.assertEqual((self.tree / REMOTE / name).read_text(), expected)

    def fixture(self, name, patched=True):
        source = ((self.tree if patched else EVIDENCE / 'bsp') / REMOTE / name).read_text()
        function = re.search(r'^struct platform_device \*mtk_ccu_get_pdev\([^\n]+\)\n'
                             r'\{.*?^\}', source, re.M | re.S)[0]
        of_header = (EVIDENCE / 'ack/include/linux/of.h').read_text()
        parse = re.search(r'^static inline struct device_node \*of_parse_phandle\(.*?^\}',
                          of_header, re.M | re.S)[0]
        platform = (EVIDENCE / 'ack/drivers/of/platform.c').read_text()
        find = re.search(r'^struct platform_device \*of_find_device_by_node\(.*?^\}',
                         platform, re.M | re.S)[0]
        return r'''#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
struct device_node { int refs; } node = {1}, consumer_node = {1};
struct device { struct device_node *of_node; int refs; };
struct platform_device { struct device dev; } consumer = {{&consumer_node, 1}}, provider = {{&node, 1}};
struct of_phandle_args { struct device_node *np; };
static bool parse_ok = true, find_ok = true;
static int puts_count, finds, parses, warnings, errors, faults, platform_bus_type;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)
int __of_parse_phandle_with_args(const struct device_node *np, const char *name,
                               const char *cells, int count, int index, struct of_phandle_args *args) {
    parses++;
    if (np != &consumer_node || strcmp(name, "mediatek,ccu_rproc") || cells || count || index) faults++;
    if (!parse_ok) return -1;
    node.refs++;
    args->np = &node;
    return 0;
}
struct device *bus_find_device_by_of_node(int *bus, struct device_node *np) {
    finds++;
    if (bus != &platform_bus_type || np != &node || node.refs != 2) faults++;
    if (!find_ok) return NULL;
    provider.dev.refs++;
    return &provider.dev;
}
struct platform_device *to_platform_device(struct device *dev) { return (void *)dev; }
void of_node_put(struct device_node *np) {
    puts_count++;
    if (np != &node || np->refs != 2) faults++;
    if (np) np->refs--;
}
bool warn_on(bool condition) { if (condition) warnings++; return condition; }
#define WARN_ON(c) warn_on(c)
void dev_err(struct device *dev, const char *message) {
    if (dev != &consumer.dev || !message) faults++;
    errors++;
}
''' + parse + '\n' + find + '\n' + function + r'''
int main(void) {
    parse_ok = false;
    CHECK(mtk_ccu_get_pdev(&consumer) == NULL);
    CHECK(node.refs == 1 && provider.dev.refs == 1 && !finds && !puts_count && errors == 1);
    parse_ok = true;
    find_ok = false;
    CHECK(mtk_ccu_get_pdev(&consumer) == NULL);
    CHECK(node.refs == 1 && provider.dev.refs == 1 && finds == 1 && puts_count == 1 && warnings == 1 && errors == 2);
    find_ok = true;
    for (int i = 0; i < 100; i++) {
        CHECK(mtk_ccu_get_pdev(&consumer) == &provider);
        CHECK(node.refs == 1 && provider.dev.refs == 2 && puts_count == i + 2);
        /* The actual lookup hands its device reference to the caller. */
        provider.dev.refs--;
    }
    CHECK(!faults && parses == 102 && finds == 101 && puts_count == 101);
    CHECK(warnings == 1 && errors == 2 && consumer_node.refs == 1 && provider.dev.refs == 1);
    return 0;
}
'''

    def check_function(self, name, patched):
        label = name.removesuffix('.c') + ('-fixed' if patched else '-original')
        path = self.tree / (label + '.c')
        path.write_text(self.fixture(name, patched))
        result = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                 str(path), '-o', str(self.tree / label)],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return subprocess.run([str(self.tree / label)], text=True, capture_output=True)

    def test_both_real_functions_balance_node_refs_and_preserve_device_handoff(self):
        for name in NAMES:
            with self.subTest(name=name):
                result = self.check_function(name, True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_original_functions_leak_the_successful_phandle_reference(self):
        for name in NAMES:
            with self.subTest(name=name):
                result = self.check_function(name, False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('node.refs == 1 && provider.dev.refs == 2', result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
