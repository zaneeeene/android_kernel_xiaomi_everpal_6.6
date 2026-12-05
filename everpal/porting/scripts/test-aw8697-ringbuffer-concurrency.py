#!/usr/bin/env python3
"""Exercise actual ringbuffer.c with C11 atomics and pthread wait queues.

One producer, one consumer and an advisory-size observer transfer patterned
data across repeated wraps. Separate checks wake a blocked writer by draining
space or forcing exit. This is bounded host testing, not Linux memory-model,
IRQ, multiwriter, reset/remove, device-lifetime or hardware validation.
"""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SHIM = r'''
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef EPERM
#define EPERM 1
#endif
#ifndef ENOMEM
#define ENOMEM 12
#endif
#ifndef EINVAL
#define EINVAL 22
#endif
#ifndef EMSGSIZE
#define EMSGSIZE 90
#endif
#define GFP_KERNEL 0
typedef struct { atomic_int value; } atomic_t;
static int atomic_read(const atomic_t *p) {
    return atomic_load_explicit(&p->value, memory_order_relaxed);
}
static int atomic_read_acquire(const atomic_t *p) {
    return atomic_load_explicit(&p->value, memory_order_acquire);
}
static void atomic_set(atomic_t *p, int value) {
    atomic_store_explicit(&p->value, value, memory_order_relaxed);
}
static void atomic_set_release(atomic_t *p, int value) {
    atomic_store_explicit(&p->value, value, memory_order_release);
}
typedef struct {
    pthread_mutex_t lock;
    pthread_cond_t changed;
    int waiters;
} wait_queue_head_t;
static void init_waitqueue_head(wait_queue_head_t *q) {
    assert(pthread_mutex_init(&q->lock, NULL) == 0);
    assert(pthread_cond_init(&q->changed, NULL) == 0);
    q->waiters = 0;
}
static void wake_up_interruptible(wait_queue_head_t *q) {
    assert(pthread_mutex_lock(&q->lock) == 0);
    assert(pthread_cond_broadcast(&q->changed) == 0);
    assert(pthread_mutex_unlock(&q->lock) == 0);
}
#define wait_event_interruptible(q, condition) ({ \
    wait_queue_head_t *queue = &(q); \
    assert(pthread_mutex_lock(&queue->lock) == 0); \
    while (!(condition)) { \
        ++queue->waiters; \
        assert(pthread_cond_broadcast(&queue->changed) == 0); \
        assert(pthread_cond_wait(&queue->changed, &queue->lock) == 0); \
        --queue->waiters; \
    } \
    assert(pthread_mutex_unlock(&queue->lock) == 0); \
    0; \
})
#define pr_debug(...) ((void)0)
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
static void *kzalloc(size_t size, int flags) {
    (void)flags;
    return calloc(1, size);
}
static void kfree(void *p) { free(p); }
'''
CHECKS = r'''
static void wait_for_blocked_writer(void) {
    wait_queue_head_t *q = &grb->wait_q;
    assert(pthread_mutex_lock(&q->lock) == 0);
    while (!q->waiters)
        assert(pthread_cond_wait(&q->changed, &q->lock) == 0);
    assert(pthread_mutex_unlock(&q->lock) == 0);
}
static int single_write_result;
static void *single_write(void *unused) {
    (void)unused;
    char byte = 0x69;
    single_write_result = write_rb(&byte, 1);
    return NULL;
}
static void check_waits(void) {
    char input[8192], output[8192];
    pthread_t writer;
    memset(input, 0x3c, sizeof(input));
    rb_init();
    assert(write_rb(input, sizeof(input)) == (int)sizeof(input));
    assert(pthread_create(&writer, NULL, single_write, NULL) == 0);
    wait_for_blocked_writer();
    assert(read_rb(output, 1) == 1 && output[0] == 0x3c);
    assert(pthread_join(writer, NULL) == 0);
    assert(single_write_result == 1);
    assert(read_rb(output, sizeof(output)) == (int)sizeof(output));
    assert(memcmp(output, input, sizeof(output) - 1) == 0);
    assert(output[sizeof(output) - 1] == 0x69);

    rb_init();
    assert(write_rb(input, sizeof(input)) == (int)sizeof(input));
    assert(pthread_create(&writer, NULL, single_write, NULL) == 0);
    wait_for_blocked_writer();
    rb_force_exit();
    assert(pthread_join(writer, NULL) == 0);
    assert(single_write_result == -EPERM);
    assert(read_rb(output, sizeof(output)) == (int)sizeof(output));
    assert(memcmp(output, input, sizeof(output)) == 0);
    puts("PASS: blocked writer resumes on space and exits on cancellation without overwriting payload");
}
#define TOTAL_BYTES (4U * 1024U * 1024U)
static atomic_bool producer_finished;
static unsigned char pattern(unsigned int offset) {
    return (unsigned char)((offset * 37U + offset / 251U) % 251U);
}
static void *produce(void *unused) {
    (void)unused;
    char data[1024];
    unsigned int offset = 0;
    while (offset < TOTAL_BYTES) {
        unsigned int count = 1U + (offset * 13U + 19U) % sizeof(data);
        if (count > TOTAL_BYTES - offset) count = TOTAL_BYTES - offset;
        for (unsigned int i = 0; i < count; ++i) data[i] = (char)pattern(offset + i);
        assert(write_rb(data, (int32_t)count) == (int)count);
        offset += count;
    }
    rb_end();
    atomic_store_explicit(&producer_finished, true, memory_order_release);
    return NULL;
}
static void *consume(void *unused) {
    (void)unused;
    char data[739];
    unsigned int offset = 0;
    while (offset < TOTAL_BYTES) {
        int32_t count = (int32_t)(1U + (offset * 29U + 7U) % sizeof(data));
        int received = read_rb(data, count);
        assert(received >= 0 && received <= count);
        assert((unsigned int)received <= TOTAL_BYTES - offset);
        for (int i = 0; i < received; ++i)
            assert((unsigned char)data[i] == pattern(offset + (unsigned int)i));
        offset += (unsigned int)received;
        if (!received) sched_yield();
    }
    return NULL;
}
static void *observe(void *unused) {
    (void)unused;
    do {
        int free_bytes = get_rb_free_size();
        int available = get_rb_avalible_size();
        assert(free_bytes >= 0 && free_bytes <= get_rb_max_size());
        assert(available >= 0 && available <= get_rb_max_size());
        sched_yield();
    } while (!atomic_load_explicit(&producer_finished, memory_order_acquire));
    return NULL;
}
int main(void) {
    pthread_t producer, consumer, observer;
    assert(create_rb() == 0);
    check_waits();
    /* Reset only after every earlier participant has stopped. */
    rb_init();
    atomic_init(&producer_finished, false);
    assert(pthread_create(&consumer, NULL, consume, NULL) == 0);
    assert(pthread_create(&observer, NULL, observe, NULL) == 0);
    assert(pthread_create(&producer, NULL, produce, NULL) == 0);
    assert(pthread_join(producer, NULL) == 0);
    assert(pthread_join(consumer, NULL) == 0);
    assert(pthread_join(observer, NULL) == 0);
    assert(get_rb_avalible_size() == 0 && rb_shoule_exit());
    assert(pthread_cond_destroy(&grb->wait_q.changed) == 0);
    assert(pthread_mutex_destroy(&grb->wait_q.lock) == 0);
    assert(release_rb() == 0);
    printf("PASS: %u patterned bytes transferred across concurrent wraps with an advisory-size observer\n", TOTAL_BYTES);
    return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory(prefix='everpal-aw8697-concurrent-',
                                     dir=os.environ.get('TMPDIR')) as directory:
        temporary = Path(directory)
        linux = temporary / 'linux'
        linux.mkdir()
        for name in ('errno', 'timer', 'workqueue', 'mutex', 'atomic', 'slab',
                     'kernel', 'sched'):
            (linux / (name + '.h')).write_text('/* Supplied by C11 host shim. */\n')
        source = ROOT / 'drivers/aw8697/ringbuffer.c'
        program = SHIM + '\n#include "' + str(source) + '"\n' + CHECKS
        binary = temporary / 'ringbuffer-concurrency-check'
        subprocess.run(['cc', '-std=gnu11', '-pthread', '-O2', '-Wall', '-Wextra',
                        '-Werror', '-I', str(temporary), '-x', 'c', '-',
                        '-o', str(binary)], input=program, text=True, check=True,
                       timeout=30)
        subprocess.run([str(binary)], check=True, timeout=30)


if __name__ == '__main__':
    main()
