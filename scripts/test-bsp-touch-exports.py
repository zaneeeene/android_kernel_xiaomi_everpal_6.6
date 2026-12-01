#!/usr/bin/env python3
"""Check legacy Goodix symbol isolation against pinned source and export macros.

Host fixtures check symbol expansion, genksyms input and actual notifier wrappers.
They do not compile a complete driver or validate touch/TEE/lifetime behavior.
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
EVIDENCE = ROOT / 'evidence/touch-export-audit'
TOUCH = Path('kernel_device_modules-6.6/drivers/input/touchscreen')
LEGACY = TOUCH / 'legacy_gt9896s'
PATCH = ROOT / 'patches/bsp-legacy-goodix-exports.patch'


class TouchExportChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(
            prefix='everpal-touch-exports-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)
        self.header = LEGACY / 'goodix_ts_core.h'
        (self.tree / self.header).parent.mkdir(parents=True)
        shutil.copyfile(EVIDENCE / 'bsp' / self.header, self.tree / self.header)
        for args in (['--check'], []):
            subprocess.run(['git', 'apply', *args, str(PATCH)], cwd=self.tree,
                           check=True, capture_output=True)
        header = (self.tree / self.header).read_text()
        self.aliases = dict(re.findall(
            r'^#define (\w+) (legacy_gt9896s_\w+)$', header, re.M))
        self.alias_text = '\n'.join('#define ' + old + ' ' + new
                                    for old, new in self.aliases.items()) + '\n'

    def run_command(self, args, **kwargs):
        result = subprocess.run(args, cwd=self.tree, text=True,
                                capture_output=True, **kwargs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def export_header(self):
        # Dependency shims serve this isolated macro fixture, never the kernel.
        include = self.tree / 'include/linux'
        include.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EVIDENCE / 'ack/include/linux/export.h', include / 'export.h')
        (include / 'compiler.h').write_text('#define __ADDRESSABLE(sym)\n')
        (include / 'linkage.h').write_text('#define ASM_NL ;\n')
        (include / 'stringify.h').write_text(
            '#define __stringify_1(x...) #x\n'
            '#define __stringify(x...) __stringify_1(x)\n')
        return ['-I', str(include.parent), '-DCONFIG_64BIT=1']

    def export_fixture(self, legacy):
        exports = []
        for name in ('goodix_ts_core.c', 'goodix_ts_tui.c'):
            source = (EVIDENCE / 'bsp' / LEGACY / name).read_text()
            exports += re.findall(r'^EXPORT_SYMBOL(?:_GPL)?\(\w+\);$', source, re.M)
        names = [re.search(r'\((\w+)\)', row)[1] for row in exports]
        self.assertEqual(set(names), set(self.aliases))
        return ((self.alias_text if legacy else '') + '#include <linux/export.h>\n'
                + '\n'.join('int ' + name + ';' for name in names) + '\n'
                + '\n'.join(exports) + '\n')

    def test_preserved_source_identities(self):
        for family in ('bsp', 'ack'):
            directory = EVIDENCE / family
            manifest = json.loads((directory / 'sources.json').read_text())
            self.assertGreater(len(manifest['files']), 0)
            for entry in manifest['files']:
                with self.subTest(path=entry['path']):
                    data = (directory / entry['path']).read_bytes()
                    digest = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                    self.assertEqual(digest, entry['blob'])

    def test_all_colliding_exports_mapped_without_other_source_changes(self):
        report = json.loads((ROOT / 'evidence/bsp-diagnostics-9/'
                             'module-evidence-audit.json').read_text())
        pair = next(row for row in report['module_pair_collisions']
                    if row['providers'] == [str(TOUCH / 'GT9896S/gt9896s'),
                                            str(LEGACY / 'legacy_gt9896s')])
        self.assertEqual(len(self.aliases), 13)
        self.assertEqual(set(self.aliases), set(pair['symbols']))
        self.assertEqual(len(set(self.aliases.values())), 13)
        patched = (self.tree / self.header).read_text()
        begin = patched.index('/*\n * The legacy and current GT9896S')
        end = patched.index('#include <linux/module.h>')
        self.assertEqual(patched[:begin] + patched[end:],
                         (EVIDENCE / 'bsp' / self.header).read_text())
        def reaches_core(path, visited):
            if path.name == 'goodix_ts_core.h':
                return True
            if path in visited or not path.is_file():
                return False
            visited.add(path)
            includes = re.findall(r'^#include "([^"]+)"', path.read_text(), re.M)
            return any(reaches_core(path.parent / name, visited) for name in includes)

        for path in sorted((EVIDENCE / 'bsp' / LEGACY).glob('*.c')):
            with self.subTest(path=path.name):
                self.assertTrue(reaches_core(path, set()))

    def test_actual_ack_export_records_use_distinct_symbol_names(self):
        include = self.export_header()
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                name = 'legacy' if legacy else 'current'
                source = self.tree / (name + '.c')
                obj = self.tree / (name + '.o')
                source.write_text(self.export_fixture(legacy))
                self.run_command(['cc', '-Wall', '-Wextra', '-Werror', *include,
                                  '-c', str(source), '-o', str(obj)])
                symbols = self.run_command(['nm', '--format=posix', str(obj)])
                names = {line.split()[0] for line in symbols.splitlines()}
                expected = set(self.aliases.values() if legacy else self.aliases)
                self.assertEqual({name.removeprefix('__export_symbol_')
                                  for name in names if name.startswith('__export_symbol_')},
                                 expected)
                self.assertTrue(expected <= names)
                self.assertFalse(set(self.aliases if legacy else self.aliases.values()) & names)

    def test_genksyms_preprocessing_uses_renamed_legacy_exports(self):
        include = self.export_header()
        source = ('#define __GENKSYMS__ 1\n'
                  '#define __GENKSYMS_EXPORT_SYMBOL(sym) versioned_export(sym)\n'
                  + self.export_fixture(True))
        output = self.run_command(['cc', '-E', '-P', '-x', 'c', *include, '-'], input=source)
        names = re.findall(r'versioned_export\((\w+)\)', output)
        self.assertEqual(set(names), set(self.aliases.values()))
        self.assertEqual(len(names), 13)

    def test_actual_notifier_wrappers_keep_separate_chains_and_results(self):
        # Extract complete, unchanged wrappers from each driver. Mock only the
        # kernel notifier services to observe chain, arguments and return value.
        shared = '''#include <stddef.h>
struct notifier_block { int value; };
struct blocking_notifier_head { int unused; };
enum ts_notify_event { EVENT = 9 };
int blocking_notifier_chain_register(struct blocking_notifier_head *, struct notifier_block *);
int blocking_notifier_chain_unregister(struct blocking_notifier_head *, struct notifier_block *);
int blocking_notifier_call_chain(struct blocking_notifier_head *, unsigned long, void *);
#define EXPORT_SYMBOL(sym)
#define EXPORT_SYMBOL_GPL(sym)
'''
        prototypes = []
        for legacy, directory in ((False, 'GT9896S'), (True, 'legacy_gt9896s')):
            source = (EVIDENCE / 'bsp' / TOUCH / directory / 'goodix_ts_core.c').read_text()
            pieces = []
            for suffix in ('register_notifier', 'unregister_notifier', 'blocking_notify'):
                name = 'gt9896s_ts_' + suffix
                match = re.search(r'^int ' + name + r'\([^\n]*\)\n\{.*?^\}',
                                  source, re.M | re.S)
                self.assertIsNotNone(match, name)
                pieces.append(match[0])
                declaration = match[0].split('\n{', 1)[0]
                if legacy:
                    declaration = declaration.replace(name, self.aliases[name])
                prototypes.append(declaration + ';')
            content = shared + (self.alias_text if legacy else '')
            content += 'static struct blocking_notifier_head ts_notifier_list;\n'
            content += '\n'.join(pieces) + '\n'
            (self.tree / (directory + '.c')).write_text(content)
        main = shared + '\n'.join(prototypes) + '''
#include <assert.h>
static struct blocking_notifier_head *last;
static void *argument;
static unsigned long event;
int blocking_notifier_chain_register(struct blocking_notifier_head *h, struct notifier_block *n)
{ last = h; argument = n; return 17; }
int blocking_notifier_chain_unregister(struct blocking_notifier_head *h, struct notifier_block *n)
{ last = h; argument = n; return -23; }
int blocking_notifier_call_chain(struct blocking_notifier_head *h, unsigned long e, void *v)
{ last = h; event = e; argument = v; return 41; }
int main(void) {
    struct notifier_block n = {3};
    assert(gt9896s_ts_register_notifier(&n) == 17 && argument == &n);
    struct blocking_notifier_head *current = last;
    assert(legacy_gt9896s_ts_register_notifier(&n) == 17 && argument == &n);
    struct blocking_notifier_head *legacy = last;
    assert(current && legacy && current != legacy);
    assert(gt9896s_ts_unregister_notifier(&n) == -23 && last == current && argument == &n);
    assert(legacy_gt9896s_ts_unregister_notifier(&n) == -23 && last == legacy && argument == &n);
    assert(gt9896s_ts_blocking_notify(EVENT, &n) == 41 && last == current && event == EVENT && argument == &n);
    assert(legacy_gt9896s_ts_blocking_notify(EVENT, &n) == 41 && last == legacy && event == EVENT && argument == &n);
    return 0;
}
'''
        (self.tree / 'main.c').write_text(main)
        self.run_command(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                          'GT9896S.c', 'legacy_gt9896s.c', 'main.c', '-o', 'notifier-check'])
        self.run_command([str(self.tree / 'notifier-check')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
