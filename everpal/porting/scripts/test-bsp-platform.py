#!/usr/bin/env python3
"""Check pinned BSP camera/audio selection and Nanohub dispatch on the host.

These checks exercise actual source excerpts and GNU make; they do not establish
ARM64 compilation, firmware compatibility or device behavior.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
DM = Path('kernel_device_modules-6.6')
SENSOR = DM / 'drivers/misc/mediatek/sensor/2.0'
CAMERA = DM / 'drivers/misc/mediatek/imgsensor/src/mt6853'


class PlatformChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(
            prefix='everpal-bsp-platform-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.directory.cleanup)
        self.tree = Path(self.directory.name)
        shutil.copytree(ROOT / 'evidence/bsp-compile-inputs', self.tree,
                        dirs_exist_ok=True)
        shutil.copytree(ROOT / 'evidence/bsp-platform-audit/bsp', self.tree,
                        dirs_exist_ok=True)
        shutil.copytree(ROOT / 'evidence/bsp-audio-audit', self.tree,
                        dirs_exist_ok=True)
        subprocess.run(['git', 'init', '-q', str(self.tree)], check=True)
        for name in ('bsp-build-paths.patch', 'bsp-nanohub-feature-guards.patch'):
            patch = str(ROOT / 'patches' / name)
            subprocess.run(['git', 'apply', '--check', patch], cwd=self.tree,
                           check=True)
            subprocess.run(['git', 'apply', patch], cwd=self.tree, check=True)

    def compile(self, text, enabled, execute=True):
        args = ['cc', '-x', 'c', '-std=c11', '-Wall', '-Wextra', '-Werror',
                '-I', str(self.tree / SENSOR / 'core')]
        if enabled:
            args.append('-DCONFIG_OPLUS_FEATURE_SENSOR_ALGORITHM=1')
        binary = self.tree / 'dispatch-check'
        result = subprocess.run(args + ['-', '-o', str(binary)], input=text,
                                text=True, capture_output=True)
        if execute:
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(binary)], check=True)
        return result

    def dispatch_program(self, patched):
        path = SENSOR / 'mtk_nanohub/mtk_nanohub.c'
        source = ((self.tree / path) if patched else
                  (ROOT / 'evidence/bsp-compile-inputs' / path)).read_text()
        start = source.index('\t\tcase ID_STEP_DETECTOR:')
        end = source.index('\t\tcase ID_TILT_DETECTOR:', start)
        cases = source[start:end]
        return '''#include "hf_sensor_type.h"
#include <assert.h>
struct data { int time_stamp, sensor_type, flush_action;
              struct { int state; } smd_t; };
struct event { int timestamp, sensor_type, action, word[1]; };
static int id_to_type(int id) { return id + ID_OFFSET; }
static struct event dispatch(struct data *data) {
    struct event event = {0};
    switch (data->sensor_type) {
''' + cases + '''    default: event.word[0] = -1; break;
    }
    return event;
}
int main(void) {
    int ids[] = {ID_STEP_DETECTOR, ID_SIGNIFICANT_MOTION, ID_GLANCE_GESTURE,
        ID_MOTION_DETECT, ID_PICK_UP_GESTURE, ID_STATIONARY_DETECT,
        ID_WAKE_GESTURE,
#ifdef CONFIG_OPLUS_FEATURE_SENSOR_ALGORITHM
        ID_PALM_DETECT, ID_BACK_TAP_DETECT, ID_ROTATION_DETECT,
#endif
    };
    for (unsigned int i = 0; i < sizeof(ids)/sizeof(ids[0]); ++i) {
        struct data data = {123, ids[i], 4, {7}};
        struct event event = dispatch(&data);
        assert(event.timestamp == 123);
        assert(event.sensor_type == ids[i] + ID_OFFSET);
        assert(event.action == 4 && event.word[0] == 7);
    }
    struct data unknown = {0, -1, 0, {0}};
    assert(dispatch(&unknown).word[0] == -1);
    return 0;
}
'''

    def test_original_reproduces_disabled_feature_failure(self):
        result = self.compile(self.dispatch_program(False), False, execute=False)
        self.assertNotEqual(result.returncode, 0)
        for name in ('ID_PALM_DETECT', 'ID_BACK_TAP_DETECT', 'ID_ROTATION_DETECT'):
            self.assertIn(name, result.stderr)
        self.compile(self.dispatch_program(False), True)

    def test_event_payload_with_feature_enabled_and_disabled(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.compile(self.dispatch_program(True), enabled)

    def test_mt6833_camera_selects_existing_implementations(self):
        makefile = self.tree / CAMERA / 'Makefile'
        program = f'''srctree := {self.tree}
src := {CAMERA}
DEVICE_MODULES_PATH := {self.tree / DM}
CONFIG_MACH_CAMERA_MT6833 := y
CONFIG_MTK_IMGSENSOR_ISP6S_MON := m
include {makefile}
.PHONY: check
check:
\t@test "$(MTK_DERIVED_PLATFORM)" = mt6833
\t@test "$(ARCH_MTK_PROJECT)" = k6833v1_64
\t@test "$(filter camera_hw_mt6833/imgsensor_cfg_table.o,$(imgsensor_isp6s_mon-objs))" = camera_hw_mt6833/imgsensor_cfg_table.o
\t@test "$(filter seninf_mt6833/seninf_impl.o,$(imgsensor_isp6s_mon-objs))" = seninf_mt6833/seninf_impl.o
\t@test -z "$(filter seninf/seninf_impl.o ../../common/v1_1/seninf_clk.o,$(imgsensor_isp6s_mon-objs))"
'''
        result = subprocess.run(['make', '--no-print-directory', '-f', '-', 'check'],
                                input=program, cwd=self.tree, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for path in ('camera_hw_mt6833/imgsensor_cfg_table.c',
                     'seninf_mt6833/seninf_impl.c'):
            self.assertTrue((self.tree / CAMERA / path).is_file())

    def audio_objects(self, extension, codec):
        """Follow the actual three-level make path for the selected SIA codec."""
        codecs = self.tree / DM / 'sound/soc/codecs/Makefile'
        audio = self.tree / 'vendor/oplus/kernel/audio'
        program = f'''srctree := {self.tree}
DEVICE_MODULES_PATH := {self.tree / DM}
CONFIG_OPLUS_MTK_AUDIO_EXT := {extension}
CONFIG_SND_SOC_SIA91XX_V3_1_0 := {codec}
include {codecs}
ifneq ($(filter audio/,$(obj-y) $(obj-m)),)
obj-y :=
obj-m :=
include {audio / 'Kbuild'}
ifneq ($(filter codecs/sia91xx_v3.1.0/,$(obj-y) $(obj-m)),)
obj-y :=
obj-m :=
include {audio / 'codecs/sia91xx_v3.1.0/Makefile'}
$(info REACHED_SIA_OBJECTS=$(obj-m))
$(info SIA_COMPONENTS=$(snd-soc-sipa-objs))
endif
endif
.PHONY: check
check:
\t@:
'''
        result = subprocess.run(['make', '--no-print-directory', '-f', '-', 'check'],
                                input=program, cwd=self.tree, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_selected_audio_provider_survives_disabled_extension(self):
        # Reproduce the actual diagnostic config: codec=m, extension unset.
        self.assertNotIn('REACHED_SIA_OBJECTS=', self.audio_objects('', 'm'))
        patch = str(ROOT / 'patches/bsp-audio-traversal.patch')
        subprocess.run(['git', 'apply', '--check', patch], cwd=self.tree, check=True)
        subprocess.run(['git', 'apply', patch], cwd=self.tree, check=True)
        for extension in ('', 'm', 'y'):
            with self.subTest(extension=extension):
                result = self.audio_objects(extension, 'm')
                self.assertIn('REACHED_SIA_OBJECTS=snd-soc-sipa.o snd-soc-sipa-tuning.o',
                              result)
                self.assertIn('sipa_aux_dev_if.o', result)
        # Traversal must still obey the codec's own disabled option.
        self.assertNotIn('REACHED_SIA_OBJECTS=', self.audio_objects('', ''))


if __name__ == '__main__':
    unittest.main()
