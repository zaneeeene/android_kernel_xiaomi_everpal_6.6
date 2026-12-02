#!/usr/bin/env python3
"""Validate the panel-facing NT36672C gesture-wake state API."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SOURCE = (ROOT / 'drivers/nt36672c/nt36xxx.c').read_text()
HEADER = (ROOT / 'drivers/nt36672c/nt36xxx.h').read_text()


def function(name):
    match = re.search(
        r'(?m)^(?:static\s+)?(?:void|bool|int32_t)\s+' + re.escape(name) +
        r'\s*\([^;]*?\)\s*\{.*?^\}', SOURCE, re.S)
    if not match:
        raise AssertionError('Missing actual NT36672C function: ' + name)
    return match.group(0)


class GestureApiChecks(unittest.TestCase):
    def test_panel_api_is_declared_exported_and_uses_single_copy_access(self):
        self.assertIn('bool nvt_touch_gesture_wakeup_enabled(void);', HEADER)
        self.assertIn('static bool nvt_gesture_wakeup_requested;', SOURCE)
        self.assertRegex(function('nvt_set_gesture_wakeup_requested'),
                         r'WRITE_ONCE\(nvt_gesture_wakeup_requested, enabled\)')
        self.assertRegex(function('nvt_touch_gesture_wakeup_enabled'),
                         r'return READ_ONCE\(nvt_gesture_wakeup_requested\)')
        self.assertIn('EXPORT_SYMBOL_GPL(nvt_touch_gesture_wakeup_enabled);', SOURCE)

    def test_only_valid_gesture_mode_updates_publish_the_panel_state(self):
        switch = function('nvt_switch_mode_work')
        valid = switch.index('if (value >= INPUT_EVENT_WAKUP_MODE_OFF')
        publish = switch.index('nvt_set_gesture_wakeup_requested(data->gesture_enabled)')
        invalid = switch.index('} else {', valid)
        self.assertLess(valid, publish)
        self.assertLess(publish, invalid)

    def test_probe_error_remove_and_shutdown_clear_the_panel_state(self):
        probe = function('nvt_ts_probe')
        remove = function('nvt_ts_remove')
        shutdown = function('nvt_ts_shutdown')
        self.assertLess(probe.index('nvt_set_gesture_wakeup_requested(false)'),
                        probe.index('kzalloc(sizeof(struct nvt_ts_data)'))
        self.assertIn('nvt_set_gesture_wakeup_requested(false);', probe[probe.index('err_create_class:'):])
        self.assertIn('nvt_set_gesture_wakeup_requested(false);', remove)
        self.assertIn('nvt_set_gesture_wakeup_requested(false);', shutdown)

    def test_actual_state_helpers_compile_and_publish_on_off(self):
        code = '\n'.join((
            '#include <stdbool.h>',
            '#include <assert.h>',
            '#define READ_ONCE(value) (value)',
            '#define WRITE_ONCE(value, next) ((value) = (next))',
            'static bool nvt_gesture_wakeup_requested;',
            function('nvt_set_gesture_wakeup_requested'),
            function('nvt_touch_gesture_wakeup_enabled'),
            'int main(void) {',
            '  assert(!nvt_touch_gesture_wakeup_enabled());',
            '  nvt_set_gesture_wakeup_requested(true);',
            '  assert(nvt_touch_gesture_wakeup_enabled());',
            '  nvt_set_gesture_wakeup_requested(false);',
            '  assert(!nvt_touch_gesture_wakeup_enabled());',
            '  return 0;',
            '}',
        ))
        with tempfile.TemporaryDirectory(
                prefix='everpal-gesture-api-', dir=os.environ.get('TMPDIR')) as temp:
            source = Path(temp) / 'gesture-api.c'
            binary = Path(temp) / 'gesture-api'
            source.write_text(code)
            result = subprocess.run(
                ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                 str(source), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
