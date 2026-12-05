#!/usr/bin/env python3
"""Exercise pinned display statements and the real auto-mode function on host.

Kernel services are observation doubles confined to temporary host fixtures.
No panel, command queue, callback lifetime or device behavior is validated.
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
EVIDENCE = ROOT / 'evidence/display-format-audit/bsp'
AAL = Path('kernel_device_modules-6.6/drivers/gpu/drm/mediatek/mediatek_v2/mtk_disp_aal.c')
ADFR = Path('vendor/oplus/kernel_device_modules-6.6/drivers/gpu/drm/oplus/oplus_adfr.c')
PATCH = ROOT / 'patches/bsp-display-safety.patch'


class DisplaySafetyChecks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(
            prefix='everpal-display-safety-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(directory.cleanup)
        self.tree = Path(directory.name)
        shutil.copytree(EVIDENCE, self.tree, dirs_exist_ok=True)
        for options in (['--check'], []):
            subprocess.run(['git', 'apply', *options, str(PATCH)], cwd=self.tree,
                           check=True, capture_output=True)

    def compile(self, name, source, negative=False):
        path = self.tree / (name + '.c')
        path.write_text(source)
        args = ['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wformat=2']
        if negative:
            args.append('-Wno-error=misleading-indentation')
        return subprocess.run([*args, str(path), '-o', str(self.tree / name)],
                              text=True, capture_output=True)

    def execute(self, name):
        return subprocess.run([str(self.tree / name)], text=True, capture_output=True)

    def test_source_identities_and_exact_patch_scope(self):
        manifest = json.loads((EVIDENCE / 'sources.json').read_text())
        self.assertEqual(len(manifest['files']), 3)
        for row in manifest['files']:
            original = (EVIDENCE / row['path']).read_bytes()
            self.assertEqual(hashlib.sha1(f'blob {len(original)}\0'.encode()
                                         + original).hexdigest(), row['blob'])
        changes = {
            AAL: [
                ('AALERR("%s write_linear_curve error\\n");',
                 'AALERR("write_linear_curve error\\n");'),
                ('AALERR("%s write_linear_curve16 error\\n");',
                 'AALERR("write_linear_curve16 error\\n");'),
            ],
            ADFR: [
                ('sw_fps:%u,fakeframe:%u,idle_mode:%u', 'sw_fps:%u,idle_mode:%u'),
                ('\tif (!(comp && comp->funcs && comp->funcs->io_cmd))\n'
                 '\t\tADFR_ERR("Invalid mtk_ddp_comp pointer");\n\t\treturn -1;',
                 '\tif (!(comp && comp->funcs && comp->funcs->io_cmd)) {\n'
                 '\t\tADFR_ERR("Invalid mtk_ddp_comp pointer");\n\t\treturn -1;\n\t}'),
                *[(f'"ctrl:%d {mode} {state}\\n"', f'"{mode} {state}\\n"')
                  for mode in ('auto', 'multite') for state in ('on', 'off')],
            ],
        }
        for path, replacements in changes.items():
            expected = (EVIDENCE / path).read_text()
            for old, new in replacements:
                self.assertEqual(expected.count(old), 1, old)
                expected = expected.replace(old, new)
            self.assertEqual((self.tree / path).read_text(), expected)
        self.assertEqual((self.tree / ADFR.with_suffix('.h')).read_bytes(),
                         (EVIDENCE / ADFR.with_suffix('.h')).read_bytes())

    def log_fixture(self, directory):
        aal = (directory / AAL).read_text()
        adfr = (directory / ADFR).read_text()
        header = (directory / ADFR.with_suffix('.h')).read_text()
        macro = re.search(r'^#define AALERR[^\n]+', aal, re.M)[0]
        macros = '\n'.join(re.findall(
            r'^#define ADFR_(?:INFO|WARN)\(.*?^\s*\} while \(0\)', header, re.M | re.S))
        self.assertEqual(macros.count('#define ADFR_'), 2)
        calls = re.findall(r'AALERR\("[^"\n]*write_linear_curve[^;]+;', aal)
        calls += re.findall(
            r'ADFR_(?:INFO|WARN)\("(?:ctrl:%d )?(?:auto|multite) (?:on|off)\\n"\);', adfr)
        calls += re.findall(r'ADFR_INFO\("fps:%u,h_skew:%u,auto_mode:.*?\);', adfr, re.S)
        self.assertEqual(len(calls), 7)
        return r'''#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static char output[2048];
static size_t used;
static int observe(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static int observe(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(output + used, sizeof(output) - used, fmt, ap);
    va_end(ap);
    if (n > 0 && (size_t)n < sizeof(output) - used) used += (size_t)n;
    return n;
}
#define pr_notice observe
#define OPLUS_DISP_INFO(tag, fmt, ...) observe(tag ":" fmt, ##__VA_ARGS__)
#define OPLUS_DISP_WARN(tag, fmt, ...) observe(tag ":" fmt, ##__VA_ARGS__)
#define OPLUS_ADFR_LOG_LEVEL_INFO 2
#define OPLUS_ADFR_LOG_LEVEL_WARN 1
static unsigned int oplus_adfr_log_level = 3;
''' + macro + '\n' + macros + r'''
int main(void) {
    unsigned int refresh_rate = 120, h_skew = 2;
    struct { unsigned int auto_mode, sa_min_fps, sw_fps, idle_mode; }
        params = {1, 10, 60, 6}, *p_oplus_adfr_params = &params;
''' + '\n'.join(calls) + r'''
    if (!strstr(output, "sw_fps:60,idle_mode:6\n") || strstr(output, "fakeframe")) return 1;
    if (!strstr(output, "[ERR]main:write_linear_curve error\n")) return 2;
    if (!strstr(output, "[ERR]main:write_linear_curve16 error\n")) return 3;
    if (!strstr(output, "ADFR:auto on\nADFR:auto off\n")) return 4;
    if (!strstr(output, "ADFR:multite on\nADFR:multite off\n")) return 5;
    puts(output);
    return 0;
}
'''

    def test_all_seven_log_calls_compile_and_preserve_values(self):
        result = self.compile('logs', self.log_fixture(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.execute('logs')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unmodified_log_calls_fail_format_check(self):
        result = self.compile('old-logs', self.log_fixture(EVIDENCE))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('format', result.stderr)

    def auto_fixture(self, directory):
        source = (directory / ADFR).read_text()
        function = re.search(r'^int oplus_adfr_send_auto_mode_dcs\([^\n]+\)\n'
                             r'\{.*?^\}', source, re.M | re.S)[0]
        return r'''#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#define ADFR_WARN(...) do {} while (0)
#define ADFR_ERR(...) do {} while (0)
#define ADFR_DEBUG(...) do {} while (0)
#define ADFR_INFO(...) do {} while (0)
#define OPLUS_ADFR_TRACE_INT(...) do {} while (0)
enum { CRTC_PROP_DOZE_ACTIVE, CLIENT_CFG = 0, DDP_FIRST_PATH = 0, DDP_SECOND_PATH = 1,
       EVENT_STREAM_BLOCK = 0, EVENT_CABC_EOF = 1, SET_AUTO_MODE = 11, GFP_KERNEL = 0 };
struct cmdq_pkt { int marker; } packet = {17};
struct mtk_crtc_state { unsigned long prop_val[1]; } state;
struct drm_crtc { struct mtk_crtc_state *state; };
struct mtk_ddp_comp;
struct comp_funcs { int (*io_cmd)(struct mtk_ddp_comp *, struct cmdq_pkt *, int, void *); };
struct mtk_ddp_comp { const struct comp_funcs *funcs; };
struct mtk_drm_crtc {
    struct drm_crtc base;
    bool enabled;
    int ddp_mode;
    struct { int client[1], event[2]; } gce_obj;
};
struct mtk_cmdq_cb_data { struct cmdq_pkt *cmdq_handle; int misc; };
static struct mtk_ddp_comp *selected;
static bool frame_mode = true, sub_path, allocation = true, last_enable;
static int sends, creates, threaded, flushes, destroys, waited, failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)
#define OBSERVE(c) do { if (!(c)) failures++; } while (0)
struct mtk_drm_crtc *to_mtk_crtc(struct drm_crtc *c) { return (void *)c; }
struct mtk_crtc_state *to_mtk_crtc_state(struct mtk_crtc_state *s) { return s; }
struct mtk_ddp_comp *mtk_ddp_comp_request_output(struct mtk_drm_crtc *c) { (void)c; return selected; }
bool mtk_crtc_is_frame_trigger_mode(struct drm_crtc *c) { (void)c; return frame_mode; }
void mtk_drm_idlemgr_kick(const char *name, struct drm_crtc *c, int flag)
{ (void)name; (void)c; OBSERVE(flag == 0); }
void mtk_crtc_pkt_create(struct cmdq_pkt **h, struct drm_crtc *c, int client)
{ (void)c; (void)client; creates++; *h = &packet; }
bool mtk_crtc_with_sub_path(struct drm_crtc *c, int mode) { (void)c; (void)mode; return sub_path; }
void mtk_crtc_wait_frame_done(struct mtk_drm_crtc *c, struct cmdq_pkt *h, int path, int flag)
{ (void)c; OBSERVE(h == &packet && flag == 0); waited = path; }
void cmdq_pkt_clear_event(struct cmdq_pkt *h, int event) { (void)event; OBSERVE(h == &packet); }
void cmdq_pkt_wfe(struct cmdq_pkt *h, int event) { (void)event; OBSERVE(h == &packet); }
void cmdq_pkt_set_event(struct cmdq_pkt *h, int event) { (void)event; OBSERVE(h == &packet); }
int io_command(struct mtk_ddp_comp *comp, struct cmdq_pkt *h, int command, void *data)
{ OBSERVE(comp == selected && h == &packet && command == SET_AUTO_MODE); last_enable = *(bool *)data; sends++; return 0; }
void *kmalloc(size_t size, int flags) { (void)flags; return allocation ? malloc(size) : NULL; }
void lcm_cmd_cmdq_cb(struct mtk_cmdq_cb_data *data) { free(data); }
void cmdq_pkt_flush_threaded(struct cmdq_pkt *h, void (*callback)(struct mtk_cmdq_cb_data *),
                            struct mtk_cmdq_cb_data *data)
{ OBSERVE(h == &packet && data->cmdq_handle == h && data->misc == 4); threaded++; callback(data); }
void cmdq_pkt_flush(struct cmdq_pkt *h) { OBSERVE(h == &packet); flushes++; }
void cmdq_pkt_destroy(struct cmdq_pkt *h) { OBSERVE(h == &packet); destroys++; }
''' + function + r'''
int main(void) {
    struct comp_funcs funcs = {io_command};
    struct mtk_ddp_comp comp = {&funcs};
    struct mtk_drm_crtc crtc = {.base = {&state}, .enabled = true};
    selected = &comp;
    crtc.enabled = false;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    crtc.enabled = true;
    state.prop_val[0] = 1;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    state.prop_val[0] = 0;
    selected = NULL;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    selected = &comp;
    comp.funcs = NULL;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    comp.funcs = &funcs;
    funcs.io_cmd = NULL;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    CHECK(!sends && !creates && !threaded && !flushes && !destroys);
    funcs.io_cmd = io_command;
    for (int enable = 0; enable < 2; enable++) {
        sub_path = (bool)enable;
        CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, (bool)enable) == 0);
        CHECK(last_enable == (bool)enable && waited == enable);
        CHECK(sends == enable + 1 && creates == sends && threaded == sends);
    }
    CHECK(!failures && !flushes && !destroys);
    allocation = false;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == -1);
    CHECK(sends == 3 && creates == 3 && threaded == 2 && flushes == 1 && destroys == 1);
    allocation = true;
    frame_mode = false;
    CHECK(oplus_adfr_send_auto_mode_dcs(&crtc.base, true) == 0);
    CHECK(sends == 3 && creates == 3 && threaded == 2 && !failures);
    return 0;
}
'''

    def test_actual_auto_mode_guards_command_paths_and_allocation_failure(self):
        result = self.compile('auto', self.auto_fixture(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.execute('auto')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unmodified_auto_mode_rejects_valid_command_path(self):
        result = self.compile('old-auto', self.auto_fixture(EVIDENCE), negative=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.execute('old-auto')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('== 0', result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
