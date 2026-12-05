#!/usr/bin/env python3
"""Run actual ringbuffer.c with a serial host shim, not kernel concurrency.

Allocation and interrupted-wait injection exercise failure paths. These checks
also exercise the actual sysfs write function with injected write errors. They
do not model kernel memory ordering, IRQs, I2C, concurrent writers or unbind.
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
#include <stdbool.h>
#include <sys/types.h>
#define ENOMEM 12
#define EPERM 1
#define EINVAL 22
#define EMSGSIZE 90
#define ERESTARTSYS 512
#define EAGAIN 11
#define GFP_KERNEL 0
typedef struct { int value; } atomic_t;
static int atomic_read(const atomic_t *p) { return p->value; }
static void atomic_set(atomic_t *p, int value) { p->value = value; }
static int atomic_read_acquire(const atomic_t *p) { return atomic_read(p); }
static void atomic_set_release(atomic_t *p, int value) { atomic_set(p, value); }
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
STORE_SHIM = r'''
struct aw8697 {
    struct { unsigned int base_addr; } ram;
    atomic_t is_in_write_loop;
    wait_queue_head_t stop_wait_q;
};
struct device { struct aw8697 *driver; };
struct device_attribute { int unused; };
static struct aw8697 fixture;
static void *dev_get_drvdata(struct device *dev) { return dev->driver; }
#define min(a, b) ((a) < (b) ? (a) : (b))
static int write_calls, fail_on_write, stop_wakes;
static int traced_write(const char *buf, int32_t size) {
    ++write_calls;
    /* EOF must not be visible before final payload publication. */
    assert(!atomic_read(&grb->eof));
    if (write_calls > 1) assert(stop_wakes > 0);
    if (write_calls == fail_on_write) return -ERESTARTSYS;
    return write_rb(buf, size);
}
static void traced_wake(wait_queue_head_t *queue) {
    if (queue == &fixture.stop_wait_q) ++stop_wakes;
}
#define write_rb traced_write
#undef wake_up_interruptible
#define wake_up_interruptible(q) traced_wake(q)
'''
STORE_CHECKS = r'''
#undef write_rb
static void reset_store(unsigned int base_addr, int failure) {
    rb_init();
    fixture.ram.base_addr = base_addr;
    fail_on_write = failure;
    write_calls = stop_wakes = 0;
}
static void check_store(void) {
    char payload[20] = "123456789abcdefghi", output[20];
    struct device dev = {&fixture};
    assert(create_rb() == 0);
    reset_store(32, 0); /* period = 8 */
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 20) == 20);
    assert(write_calls == 3 && stop_wakes == 4);
    assert(atomic_read(&grb->eof) == 1);
    assert(get_rb_avalible_size() == 20);
    assert(read_rb(output, 20) == 20 && memcmp(output, payload, 20) == 0);
    assert(atomic_read(&fixture.is_in_write_loop) == 0);

    reset_store(32, 2);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 20) == 8);
    assert(atomic_read(&grb->eof) == 0 && get_rb_avalible_size() == 8);
    assert(atomic_read(&fixture.is_in_write_loop) == 0);
    fail_on_write = 0;
    assert(aw8697_custom_wave_store(&dev, NULL, payload + 8, 12) == 12);
    assert(atomic_read(&grb->eof) == 1 && get_rb_avalible_size() == 20);
    assert(read_rb(output, 20) == 20 && memcmp(output, payload, 20) == 0);

    reset_store(32, 1);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 4) == -ERESTARTSYS);
    assert(atomic_read(&grb->eof) == 0 && get_rb_avalible_size() == 0);
    assert(atomic_read(&fixture.is_in_write_loop) == 0 && stop_wakes == 1);
    reset_store(32, 0);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 16) == 16);
    assert(atomic_read(&grb->eof) == 0);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 0) == 0);
    assert(atomic_read(&grb->eof) == 1);
    reset_store(0, 0);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 4) == -EAGAIN);
    assert(write_calls == 0 && atomic_read(&grb->eof) == 0);
    reset_store(4 * 8193, 0);
    assert(aw8697_custom_wave_store(&dev, NULL, payload, 4) == -EMSGSIZE);
    assert(write_calls == 0 && atomic_read(&grb->eof) == 0);
    assert(release_rb() == 0 && live_allocations == 0);
    puts("PASS: sysfs EOF order, per-chunk wakeups, partial-progress retry, write errors and period bounds");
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
    check_store();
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
        driver = (ROOT / 'drivers/aw8697/aw8697.c').read_text()
        start = driver.index('static ssize_t aw8697_custom_wave_store(')
        end = driver.index('\nstatic ssize_t ', start + 1)
        store = driver[start:end].replace('struct device_attribute *attr,',
                    'struct device_attribute *attr __attribute__((unused)),')
        program = (SHIM + '\n#include "' + str(source) + '"\n' +
                   STORE_SHIM + store + STORE_CHECKS + CHECKS)
        binary = temporary / 'ringbuffer-check'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        '-I', str(temporary), '-x', 'c', '-', '-o', str(binary)],
                       input=program, text=True, check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == '__main__':
    main()
