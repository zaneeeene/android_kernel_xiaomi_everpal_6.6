/* Host recorders only. No mock implementation is installed in kernel sources. */
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#define __user
#define ERESTARTSYS 512
#define GFP_KERNEL 0
#define NVT_TOUCH_ESD_PROTECT 1
#define EVENT_MAP_HOST_CMD 0x50
#define NVT_LOG(...) do {} while (0)
#define NVT_ERR(...) do {} while (0)
typedef int64_t loff_t;
struct file { int unused; };
struct fake_map { uint32_t EVENT_BUF_ADDR; };
struct fake_state { int lock; void *client; struct fake_map *mmap; };
static struct fake_map map;
static struct fake_state state = { .mmap = &map };
static struct fake_state *ts = &state;
static int lock_error, page_error, read_error, write_error, copy_error;
static int locks, live_allocations, page_calls, read_calls, write_calls;
static uint8_t register_value, command[3];
static size_t command_length;

static void msleep(unsigned int delay) { (void)delay; }
static void nvt_esd_check_enable(bool enabled) { (void)enabled; }
static int mutex_lock_interruptible(int *lock)
{
    (void)lock;
    if (lock_error) return lock_error;
    assert(!locks);
    locks++;
    return 0;
}
static void mutex_unlock(int *lock) { (void)lock; assert(locks == 1); locks--; }
static int nvt_set_page(uint32_t page) { (void)page; page_calls++; return page_error; }
static int CTP_SPI_READ(void *client, uint8_t *buf, uint16_t len)
{
    (void)client; assert(len == 2); read_calls++;
    if (!read_error) buf[1] = register_value;
    return read_error;
}
static int CTP_SPI_WRITE(void *client, uint8_t *buf, uint16_t len)
{
    (void)client; assert(len <= sizeof(command)); write_calls++;
    memcpy(command, buf, len); command_length = len;
    return write_error;
}
static int copy_from_user(void *to, const void *from, size_t count)
{
    if (copy_error) return 1;
    memcpy(to, from, count); return 0;
}
static int copy_to_user(void *to, const void *from, size_t count)
{
    if (copy_error) return 1;
    memcpy(to, from, count); return 0;
}
static void *kzalloc(size_t count, int flags)
{
    (void)flags;
    void *p = calloc(1, count);
    assert(p); live_allocations++; return p;
}
static void kfree(void *p) { if (p) { live_allocations--; free(p); } }
static int kstrtou8(const char *s, unsigned int base, uint8_t *value)
{
    char *end;
    if (*s == '-' || *s == ' ' || !*s) return -EINVAL;
    unsigned long v = strtoul(s, &end, base);
    if (end == s) return -EINVAL;
    if (*end == '\n') end++;
    if (*end) return -EINVAL;
    if (v > UINT8_MAX) return -ERANGE;
    *value = v; return 0;
}
static int scnprintf(char *buf, size_t size, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(buf, size, fmt, args);
    va_end(args);
    return n < (int)size ? n : (int)size - 1;
}
static ssize_t simple_read_from_buffer(char *buf, size_t count, loff_t *pos,
                                      const char *source, size_t available)
{
    if (*pos < 0) return -EINVAL;
    if ((uint64_t)*pos >= available || !count) return 0;
    if (count > available - (size_t)*pos) count = available - (size_t)*pos;
    if (copy_to_user(buf, source + *pos, count)) return -EFAULT;
    *pos += count;
    return count;
}

/* DRIVER_FUNCTIONS */

typedef ssize_t (*read_cb)(struct file *, char *, size_t, loff_t *);
typedef ssize_t (*write_cb)(struct file *, const char *, size_t, loff_t *);
static read_cb readers[] = { nvt_pf_switch_proc_read, nvt_sensitivity_switch_proc_read,
                            nvt_er_range_switch_proc_read, nvt_edge_reject_switch_proc_read };
static write_cb writers[] = { nvt_pf_switch_proc_write, nvt_sensitivity_switch_proc_write,
                             nvt_er_range_switch_proc_write, nvt_edge_reject_switch_proc_write };
static const char *labels[] = { "pf_switch", "sensitivity_switch", "er_range_switch",
                                "edge_reject_switch" };
static const uint8_t maxima[] = { 4, 4, 3, 3 }, minima[] = { 0, 0, 0, 1 };

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    for (size_t i = 0; i < sizeof(readers) / sizeof(readers[0]); i++) {
        char buf[128], expected[80];
        loff_t pos = 0;
        memset(buf, 0x5a, sizeof(buf));
        if (!strcmp(test, "read-short")) {
            assert(readers[i](NULL, buf, 1, &pos) == 1);
            assert(buf[0] == labels[i][0] && buf[1] == 0x5a && pos == 1);
        } else if (!strcmp(test, "read-eof")) {
            int n = snprintf(expected, sizeof(expected), "%s: 0\n", labels[i]);
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == n);
            assert(!memcmp(buf, expected, n) && buf[n] == 0x5a);
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == 0);
            pos = -1;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == -EINVAL);
        } else if (!strcmp(test, "read-independent")) {
            loff_t second = 0;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) > 0);
            assert(readers[i](NULL, buf, sizeof(buf), &second) > 0);
        } else if (!strcmp(test, "read-faults")) {
            page_error = -EIO;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == -EIO);
            assert(pos == 0 && buf[0] == 0x5a && !locks);
            page_error = 0; read_error = -ETIMEDOUT;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == -ETIMEDOUT);
            assert(pos == 0 && buf[0] == 0x5a && !locks);
            read_error = 0; lock_error = 1;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == -ERESTARTSYS);
            lock_error = 0; copy_error = 1;
            assert(readers[i](NULL, buf, sizeof(buf), &pos) == -EFAULT);
            assert(pos == 0 && !locks);
            copy_error = 0;
            int calls = page_calls;
            assert(readers[i](NULL, buf, 0, &pos) == 0 && page_calls == calls);
        } else if (!strcmp(test, "write-valid")) {
            for (uint8_t v = minima[i]; v <= maxima[i]; v++) {
                char value[] = { '0' + v, '\n' };
                assert(writers[i](NULL, value, sizeof(value), &pos) == 2);
                assert(!locks && !live_allocations && command[0] == EVENT_MAP_HOST_CMD);
                if (i < 3) {
                    assert(command_length == 3 && command[1] == 0x70 + i && command[2] == v);
                } else {
                    assert(command_length == 2 && command[1] == 0xb9 + v);
                }
            }
        } else if (!strcmp(test, "write-invalid")) {
            int calls = page_calls;
            assert(writers[i](NULL, "", 0, &pos) == -EINVAL);
            assert(writers[i](NULL, "123", 3, &pos) == -EINVAL);
            assert(writers[i](NULL, "x", 1, &pos) < 0);
            assert(writers[i](NULL, "1x", 2, &pos) < 0);
            assert(writers[i](NULL, "-1", 2, &pos) < 0);
            assert(writers[i](NULL, "9", 1, &pos) == -EINVAL);
            if (i == 3) assert(writers[i](NULL, "0", 1, &pos) == -EINVAL);
            assert(!locks && !live_allocations && page_calls == calls);
        } else if (!strcmp(test, "write-lock")) {
            lock_error = 1;
            assert(writers[i](NULL, "1", 1, &pos) == -ERESTARTSYS);
            assert(!live_allocations && !locks);
        } else if (!strcmp(test, "write-errors")) {
            copy_error = 1;
            assert(writers[i](NULL, "1", 1, &pos) == -EFAULT);
            copy_error = 0; page_error = -EIO;
            assert(writers[i](NULL, "1", 1, &pos) == -EIO);
            page_error = 0; write_error = -ETIMEDOUT;
            assert(writers[i](NULL, "1", 1, &pos) == -ETIMEDOUT);
            write_error = 0;
            assert(!live_allocations && !locks);
        } else {
            assert(!"Unknown test");
        }
    }
    printf("PASS %s\n", test);
    return 0;
}
