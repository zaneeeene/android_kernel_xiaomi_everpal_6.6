#!/usr/bin/env python3
"""Run actual ringbuffer.c with a serial host shim, not kernel concurrency.

Allocation and interrupted-wait injection exercise failure paths. These checks
do not model kernel memory ordering, IRQs, I2C, sysfs writers or device unbind.
"""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SHIM = r'''
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#define ENOMEM 12
#define EPERM 1
#define EINVAL 22
#define EMSGSIZE 90
#define ERESTARTSYS 512
#define GFP_KERNEL 0
typedef struct { int value; } atomic_t;
static int atomic_read(const atomic_t *p) { return p->value; }
static void atomic_set(atomic_t *p, int value) { p->value = value; }
typedef int wait_queue_head_t;
#define init_waitqueue_head(p) (*(p) = 0)
#define wake_up_interruptible(p) ((void)(p))
#define wait_event_interruptible(q, condition) ((void)(q), (condition) ? 0 : -ERESTARTSYS)
#define pr_debug(...) ((void)0)
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
static int allocation_attempt, fail_at, live_allocations;
static void *kzalloc(size_t size, int flags) {
    (void)flags;
    if (++allocation_attempt == fail_at) return NULL;
    void *p = calloc(1, size);
    if (p) ++live_allocations;
    return p;
}
static void kfree(void *p) {
    if (p) { --live_allocations; free(p); }
}
'''
CHECKS = r'''
int main(void) {
    char input[8193], output[8200];
    for (unsigned i = 0; i < sizeof(input); ++i) input[i] = (char)(i % 113);
    for (int failure = 1; failure <= 2; ++failure) {
        allocation_attempt = 0;
        fail_at = failure;
        assert(create_rb() == -ENOMEM);
        assert(live_allocations == 0);
        assert(release_rb() == 0);
    }
    fail_at = 0;
    assert(create_rb() == 0 && live_allocations == 2);
    assert(get_rb_max_size() == 8192);
    memset(output, 0x5a, sizeof(output));
    assert(read_rb(output, 8) == 0 && output[0] == 0x5a);
    assert(write_rb(input, 3) == 3);
    assert(read_rb(output, 8) == 3);
    assert(memcmp(output, input, 3) == 0 && output[3] == 0x5a);
    assert(get_rb_avalible_size() == 0);
    assert(write_rb(input, 3) == 3);
    rb_end();
    memset(output, 0x5a, sizeof(output));
    assert(read_rb(output, 8) == 3);
    assert(memcmp(output, input, 3) == 0 && output[3] == 0x5a);
    assert(read_rb(output, 8) == 0);

    rb_init();
    assert(write_rb(input, 8190) == 8190);
    assert(read_rb(output, 8188) == 8188);
    assert(memcmp(output, input, 8188) == 0);
    assert(write_rb(input, 10) == 10);
    memset(output, 0x5a, sizeof(output));
    assert(read_rb(output, 16) == 12);
    assert(memcmp(output, input + 8188, 2) == 0);
    assert(memcmp(output + 2, input, 10) == 0 && output[12] == 0x5a);

    rb_init();
    assert(write_rb(input, -1) == -EINVAL);
    assert(write_rb(input, 8193) == -EMSGSIZE);
    assert(write_rb(input, 0) == 0);
    assert(get_rb_avalible_size() == 0);
    assert(read_rb(output, -1) == 0);
    assert(read_rb(output, 0) == 0);
    assert(write_rb(input, 8192) == 8192);
    assert(write_rb(input, 1) == -ERESTARTSYS);
    assert(get_rb_avalible_size() == 8192);
    assert(read_rb(output, 8192) == 8192);
    assert(memcmp(output, input, 8192) == 0);
    rb_force_exit();
    assert(write_rb(input, 1) == -EPERM);
    assert(release_rb() == 0 && live_allocations == 0);
    assert(release_rb() == 0 && live_allocations == 0);
    puts("PASS: allocation failures, empty/short/EOF reads, wraparound, capacity, invalid lengths, interrupted wait and forced exit");
    return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory(prefix='everpal-aw8697-ring-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        temporary = Path(directory)
        linux = temporary / 'linux'
        linux.mkdir()
        for name in ('errno', 'timer', 'workqueue', 'mutex', 'atomic', 'slab',
                     'kernel', 'sched'):
            (linux / (name + '.h')).write_text('/* Supplied by serial host shim. */\n')
        source = ROOT / 'drivers/aw8697/ringbuffer.c'
        program = SHIM + '\n#include "' + str(source) + '"\n' + CHECKS
        binary = temporary / 'ringbuffer-check'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        '-I', str(temporary), '-x', 'c', '-', '-o', str(binary)],
                       input=program, text=True, check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == '__main__':
    main()
