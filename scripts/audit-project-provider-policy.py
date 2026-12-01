#!/usr/bin/env python3
"""Characterize the pinned OPPO provider's failure paths with actual source.

This audit intentionally reproduces unresolved behavior, rather than asserting
that the provider is safe for everpal. OF data and node presence are injected
only into a temporary host executable. No IDs, properties or policy changes
are added to the kernel, device tree or configuration.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PROVIDER_EVIDENCE = ROOT / 'evidence/bsp-modpost-audit'
EVIDENCE = ROOT / 'evidence/project-policy-audit'
PROVIDER = 'vendor/oplus/kernel/boot/oplus_projectinfo/mtk/oplus_project.c'
DATA = 'vendor/oplus/kernel/boot/include/oplus_project_data_ocdt.h'
PMIC = 'kernel_device_modules-6.6/drivers/misc/mediatek/pmic_ldo_set/'
STOCK_CHARGER = 'drivers/power/supply/mediatek/charger/'


def verified_sources(directory):
    manifest = json.loads((directory / 'sources.json').read_text())
    sources = {}
    for item in manifest['files']:
        if 'blob' not in item:
            continue
        data = (directory / item['path']).read_bytes()
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if actual != item['blob']:
            raise ValueError('Source identity mismatch: ' + item['path'])
        sources[item['path']] = data.decode()
    return manifest, sources


def function(source, signature):
    if source.count(signature) != 1:
        raise ValueError('Expected unique function signature: ' + signature)
    start = source.index(signature)
    # These pinned definitions have only their outer closing brace at column 0.
    stop = source.index('\n}', start) + 2
    return source[start:stop]


def stock_selection_checks():
    manifest, sources = verified_sources(EVIDENCE / 'stock')
    makefile = EVIDENCE / 'stock' / STOCK_CHARGER / 'Makefile'
    contract = []
    charge_objects = {'sc8551_charger.o', 'ln8000_charger.o', 'pd_policy_manager.o'}
    for mode, sc8551, ln8000 in (('both_required_pumps', 'y', 'y'),
                                ('ln8000_only_control', 'n', 'y'),
                                ('neither_control', 'n', 'n')):
        program = f'''CONFIG_CHARGER_SC8551 := {sc8551}
CONFIG_CHARGER_LN8000 := {ln8000}
include {makefile}
$(info POLICY_OBJECTS=$(filter sc8551_charger.o ln8000_charger.o pd_policy_manager.o,$(obj-y)))
.PHONY: check
check:
\t@:
'''
        result = subprocess.run(['make', '--no-print-directory', '-f', '-', 'check'],
                                input=program, text=True, capture_output=True,
                                check=True, timeout=30)
        lines = [line for line in result.stdout.splitlines()
                 if line.startswith('POLICY_OBJECTS=')]
        if len(lines) != 1:
            raise ValueError('Missing stock Kbuild observation')
        objects = lines[0].split('=', 1)[1].split()
        expected = charge_objects if sc8551 == 'y' else (
            {'ln8000_charger.o'} if ln8000 == 'y' else set())
        if set(objects) != expected:
            raise ValueError('Unexpected stock charge-pump selection: ' + mode)
        contract.append({'case': mode, 'selected_charge_pump_objects': objects})
    lookup = function(sources[STOCK_CHARGER + 'pd_policy_manager.c'],
                      'static void usbpd_check_cp_psy(struct usbpd_pm *pdpm)')
    supplies = re.findall(r'power_supply_get_by_name\("([^"]+)"\)', lookup)
    if supplies != ['sc8551-master', 'sc8551-standalone',
                    'ln8000-master', 'ln8000-standalone']:
        raise ValueError('Unexpected stock primary charge-pump lookup ABI')
    return {'source': {key: manifest[key] for key in ('repository', 'revision')},
            'selection_checks': contract, 'primary_cp_supply_names': supplies,
            'limitations': ['Kbuild object selection only, not a stock or 6.6 build',
                            'Supply names are source inspection, not runtime discovery',
                            'No Xiaomi-to-OPPO project/PCB mapping established']}


def main():
    provider_manifest, provider_sources = verified_sources(PROVIDER_EVIDENCE)
    caller_manifest, caller_sources = verified_sources(EVIDENCE)
    if ((provider_manifest['repository'], provider_manifest['revision']) !=
            (caller_manifest['repository'], caller_manifest['revision'])):
        raise ValueError('Provider and caller source revisions differ')
    stock_contract = stock_selection_checks()
    source = provider_sources[PROVIDER]
    initializer = function(source, 'static void init_project_version(void)')
    globals_ = source[source.index('static ProjectInfoOCDT *g_project'):source.index(
        'static void init_project_version(void)')]
    getters = '\n'.join(function(source, 'unsigned int ' + name + '(' + args + ')')
                        for name, args in (('get_project', 'void'),
                                           ('get_PCB_Version', 'void'),
                                           ('get_eng_version', 'void'),
                                           ('is_project', 'int project')))
    helpers = '\n'.join(function(caller_sources[PMIC + name + '.c'],
                                 'static int is_' + name + '_always_enable_on_probe(void)')
                        for name in ('fan53870', 'DIO8018'))
    fixture_project = int(re.search(r'is_project\((0x[\da-fA-F]+|\d+)\)', helpers)[1], 0)
    program = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
_Static_assert(sizeof(unsigned int) == 4, "Match the provider's ARM64 u32 width");
typedef uint32_t u32;
@@DATA@@
/* Values are host-only fixtures, never everpal identification or policy. */
#define FIXTURE_PROJECT @@FIXTURE_PROJECT@@U
struct property { const char *name; u32 value; };
static struct property properties[] = {
    { "nVersion", OCDT_VERSION_1_0 }, { "nProject", FIXTURE_PROJECT },
    { "nPrj", FIXTURE_PROJECT }, { "nDtsi", 17 }, { "nAudio", 23 },
    { "nRF", 29 }, { "nPCB", MP1 }, { "eng_version", OEM_RELEASE },
    { "is_confidential", 1 }
};
struct device_node { int unused; };
static struct device_node node;
static bool node_present;
static const char *missing;
static unsigned int lookups;
static struct device_node *of_find_node_by_name(struct device_node *from, const char *name) {
    assert(from == NULL && !strcmp(name, "oplus_project"));
    ++lookups;
    return node_present ? &node : NULL;
}
/* The actual nPrj destination is int; copy the same u32 bits into that storage. */
static int of_property_read_u32(struct device_node *np, const char *name, void *out) {
    assert(np == &node);
    if (missing && !strcmp(missing, name)) return -EINVAL;
    for (unsigned int i = 0; i < sizeof(properties) / sizeof(properties[0]); ++i) {
        if (!strcmp(properties[i].name, name)) {
            memcpy(out, &properties[i].value, sizeof(u32));
            return 0;
        }
    }
    assert(0 && "Unexpected property");
    return -EINVAL;
}
static int of_property_read_u8_array(struct device_node *np, const char *name,
                                      unsigned char *out, size_t count) {
    unsigned int index;
    assert(np == &node && count == 4);
    assert(sscanf(name, "nFeature%u", &index) == 1 && index < FEATURE_COUNT);
    if (missing && !strcmp(missing, name)) return -EINVAL;
    memset(out, 0, count);
    out[3] = (unsigned char)(index + 1);
    return 0;
}
static void record_log(const char *format, ...) { (void)format; }
#define pr_err(...) record_log(__VA_ARGS__)
@@GLOBALS@@
@@INITIALIZER@@
/* Preserve the original unsigned-project/signed-argument comparison unchanged. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wsign-compare"
@@GETTERS@@
#pragma GCC diagnostic pop
@@HELPERS@@
static void reset_fixture(bool present, const char *absent) {
    g_project = NULL;
    memset(&local_ProjectInfoCDT, 0, sizeof(local_ProjectInfoCDT));
    oplus_prj = 0;
    node_present = present;
    missing = absent;
    lookups = 0;
}
static void assert_unknown(void) {
    assert(get_project() == 0);
    assert(get_PCB_Version() == (unsigned int)-EINVAL);
    assert(get_eng_version() == (unsigned int)-EINVAL);
    assert(is_project(0) == 1);
    assert(is_project((int)FIXTURE_PROJECT) == 0);
    assert(g_project == NULL);
    assert(is_fan53870_always_enable_on_probe() == 0);
    assert(is_DIO8018_always_enable_on_probe() == 0);
}
static void assert_complete(void) {
    assert(get_project() == FIXTURE_PROJECT);
    assert(get_PCB_Version() == MP1);
    assert(get_eng_version() == OEM_RELEASE);
    assert(is_project((int)FIXTURE_PROJECT) == 1);
    assert(is_project(0) == 0);
    assert(is_fan53870_always_enable_on_probe() == 1);
    assert(is_DIO8018_always_enable_on_probe() == 1);
    assert(g_project == &local_ProjectInfoCDT && lookups == 1);
}
int main(void) {
    const char *required[] = { "nVersion", "nProject", "nPrj", "nDtsi",
        "nAudio", "nPCB", "eng_version", "is_confidential" };
    reset_fixture(false, NULL);
    assert_unknown();
    printf("{\"case\":\"missing_node\",\"project\":0,\"pcb\":%u,\"engineering_version\":%u,"
           "\"is_project_zero\":true,\"pmic_helpers\":false,\"node_lookups\":%u}\n",
           (unsigned int)-EINVAL, (unsigned int)-EINVAL, lookups);
    for (unsigned int i = 0; i < sizeof(required) / sizeof(required[0]); ++i) {
        reset_fixture(true, required[i]);
        assert_unknown();
        printf("{\"case\":\"missing_required_property\",\"property\":\"%s\","
               "\"provider_published\":false,\"node_lookups\":%u}\n", required[i], lookups);
    }
    reset_fixture(true, NULL);
    assert_complete();
    printf("{\"case\":\"complete_host_fixture\",\"provider_published\":true,\"node_lookups\":%u}\n", lookups);
    reset_fixture(true, "is_confidential");
    assert(get_project() == 0 && g_project == NULL && lookups == 1);
    missing = NULL;
    assert(get_project() == FIXTURE_PROJECT && g_project != NULL && lookups == 2);
    printf("{\"case\":\"retry_after_required_property_restored\",\"provider_published\":true,\"node_lookups\":%u}\n", lookups);
    reset_fixture(true, "nRF");
    assert_complete();
    assert(g_project->nDataSCDT.RF == 0);
    puts("{\"case\":\"missing_optional_rf\",\"provider_published\":true,\"rf\":0}");
    reset_fixture(true, "nFeature1");
    assert_complete();
    assert(g_project->nDataBCDT.Feature[0] == 1);
    assert(g_project->nDataBCDT.Feature[1] == 1);
    assert(g_project->nDataBCDT.Feature[2] == 3);
    puts("{\"case\":\"missing_optional_feature\",\"property\":\"nFeature1\","
         "\"provider_published\":true,\"previous_feature_copied\":true}");
    return 0;
}
'''
    for marker, value in (('DATA', provider_sources[DATA]),
                          ('FIXTURE_PROJECT', str(fixture_project)),
                          ('GLOBALS', globals_), ('INITIALIZER', initializer),
                          ('GETTERS', getters), ('HELPERS', helpers)):
        program = program.replace('@@' + marker + '@@', value)
    with tempfile.TemporaryDirectory(prefix='everpal-project-policy-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        binary = Path(directory) / 'provider-policy-check'
        subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-x', 'c', '-', '-o', str(binary)], input=program,
                       text=True, check=True, timeout=30)
        result = subprocess.run([str(binary)], capture_output=True, text=True,
                                check=True, timeout=30)
    observations = [json.loads(line) for line in result.stdout.splitlines()]
    if len(observations) != 13:
        raise ValueError('Incomplete host observations')
    report = {
        'source': {key: provider_manifest[key] for key in ('repository', 'revision')},
        'source_files': [PROVIDER, DATA, PMIC + 'fan53870.c', PMIC + 'DIO8018.c'],
        'observations': observations,
        'initializer_has_of_node_put': 'of_node_put(' in initializer,
        'stock_charger_contract': stock_contract,
        'limitations': [
            'Host-only OF fixtures and extracted, unmodified source functions',
            'Characterizes existing failure paths; not a provider safety pass',
            'Synthetic fixture values are not everpal project, PCB or policy mappings',
            'PMIC helpers exercise project predicates only; no physical IO',
            'No module loading, concurrent initialization, procfs lifetime or hardware validation',
            'No runtime provider, DT, kernel configuration or charging policy is changed',
        ],
    }
    (EVIDENCE / 'provider-policy-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: 13 actual-source fault-injection/control scenarios reproduce provider policy hazards')
    print('Missing DT: project=0, unsigned PCB/engineering errors=4294967274, is_project(0)=true')
    print('Eight required properties: no publication; getters retry, with no of_node_put in the initializer')
    print('Missing optional nRF still publishes; missing nFeature1 copies the previous feature byte')
    print('PMIC project predicates follow the fixtures; no everpal identity or hardware safety is established')
    print('PASS: three actual stock Kbuild controls; pd_policy_manager.o is selected by SC8551, including LN8000 fallback')


if __name__ == '__main__':
    main()
