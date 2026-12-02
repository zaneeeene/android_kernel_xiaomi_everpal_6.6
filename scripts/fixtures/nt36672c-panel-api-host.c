#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define READ_ONCE(v) __atomic_load_n(&(v), __ATOMIC_RELAXED)
#define WRITE_ONCE(v, n) __atomic_store_n(&(v), (n), __ATOMIC_RELAXED)
struct drm_panel { int unused; } panel, other;
struct spi_device { int unused; } spi;
struct mmap { uint32_t EVENT_BUF_ADDR; } memory = { 0x21c00 };
struct nvt_ts_data { pthread_mutex_t lock; struct spi_device *client; struct mmap *mmap; } state;
static pthread_mutex_t nvt_panel_lock = PTHREAD_MUTEX_INITIALIZER;
static struct nvt_ts_data *nvt_panel_provider;
static struct drm_panel *nvt_provider_panel;
static bool nvt_gesture_wakeup_requested;
static uint32_t SWRST_N8_ADDR = 0x3f0fe, SPI_RD_FAST_ADDR = 0x3f310;
static struct { char kind; uint32_t address, value; } operations[64];
static size_t count;
static int failures[64];
static bool block_io, entered, release_io;
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t condition = PTHREAD_COND_INITIALIZER;
static atomic_bool removing, removed;

static void mutex_lock(pthread_mutex_t *p) { assert(!pthread_mutex_lock(p)); }
static void mutex_unlock(pthread_mutex_t *p) { assert(!pthread_mutex_unlock(p)); }
static int record(char kind, uint32_t address, uint32_t value)
{
    mutex_lock(&gate);
    assert(count < ARRAY_SIZE(operations));
    size_t index = count++;
    operations[index].kind = kind; operations[index].address = address; operations[index].value = value;
    if (block_io) {
        block_io = false; entered = true; assert(!pthread_cond_broadcast(&condition));
        while (!release_io) assert(!pthread_cond_wait(&condition, &gate));
    }
    mutex_unlock(&gate);
    return failures[index];
}
static int nvt_write_addr(uint32_t address, uint8_t value) { return record('w', address, value); }
static int nvt_set_page(uint32_t address) { return record('p', address, 0); }
static int CTP_SPI_READ(struct spi_device *device, uint8_t *buf, uint16_t length)
{
    assert(device == &spi && length == 2 && buf[0] == 0x20);
    int ret = record('r', buf[0], 0); buf[1] = 0xaa; return ret;
}
static void msleep(unsigned int delay) { assert(delay == 5); }

/* DRIVER_FUNCTIONS */

static void reset(void) { count = 0; memset(failures, 0, sizeof(failures)); }
static void *recover(void *unused)
{
    (void)unused; assert(!nvt_panel_vdd_recover(&panel)); return NULL;
}
static void *unpublish(void *unused)
{
    (void)unused; atomic_store(&removing, true); nvt_unpublish_panel(&state);
    atomic_store(&removed, true); return NULL;
}
int main(int argc, char **argv)
{
    assert(argc == 2); assert(!pthread_mutex_init(&state.lock, NULL));
    state.client = &spi; state.mmap = &memory;
    if (!strcmp(argv[1], "availability")) {
        assert(nvt_panel_bootloader_reset(NULL) == -EINVAL);
        assert(nvt_panel_vdd_recover(NULL) == -EINVAL);
        assert(nvt_panel_gesture_enabled(NULL) == -EINVAL);
        assert(nvt_panel_bootloader_reset(&panel) == -ENODEV);
        assert(nvt_panel_vdd_recover(&panel) == -ENODEV);
        assert(nvt_panel_gesture_enabled(&panel) == -ENODEV);
        nvt_panel_provider = &state; nvt_provider_panel = &panel;
        assert(nvt_panel_bootloader_reset(&other) == -ENODEV && !count);
        assert(nvt_panel_vdd_recover(&other) == -ENODEV && !count);
        assert(!nvt_panel_gesture_enabled(&panel));
        nvt_set_gesture_wakeup_requested(true); assert(nvt_panel_gesture_enabled(&panel) == 1);
        assert(nvt_panel_gesture_enabled(&other) == -ENODEV);
        state.mmap = NULL; assert(nvt_panel_vdd_recover(&panel) == -ENODEV && !count);
    } else {
        nvt_panel_provider = &state; nvt_provider_panel = &panel;
        if (!strcmp(argv[1], "sequence")) {
            assert(!nvt_panel_bootloader_reset(&panel) && count == 2);
            assert(operations[0].address == SWRST_N8_ADDR && operations[0].value == 0x69);
            assert(operations[1].address == SPI_RD_FAST_ADDR && !operations[1].value);
            reset(); assert(!nvt_panel_vdd_recover(&panel) && count == 13);
            const uint32_t address[] = { 0x3F302, 0x3F344, 0x3F50E, 0x3F384, 0x3F380, 0x3F020 };
            const uint8_t value[] = { 0x1f, 2, 0xa, 0, 1, 0xaa };
            for (size_t i = 0; i < 6; i++) assert(operations[i].kind == 'w' && operations[i].address == address[i] && operations[i].value == value[i]);
            assert(operations[6].kind == 'p' && operations[6].address == 0x3f020);
            assert(operations[7].kind == 'r' && operations[10].kind == 'p' && operations[11].kind == 'r');
            assert(operations[12].kind == 'p' && operations[12].address == memory.EVENT_BUF_ADDR);
            reset(); SPI_RD_FAST_ADDR = 0; assert(!nvt_panel_bootloader_reset(&panel) && count == 1);
        } else if (!strcmp(argv[1], "faults")) {
            for (size_t i = 0; i < 13; i++) {
                reset(); failures[i] = -EREMOTEIO;
                assert(nvt_panel_vdd_recover(&panel) == -EREMOTEIO);
                assert(count == (i < 12 ? i + 2 : 13));
                assert(operations[count - 1].kind == 'p' && operations[count - 1].address == memory.EVENT_BUF_ADDR);
            }
            for (size_t i = 0; i < 2; i++) {
                reset(); failures[i] = -ENXIO;
                assert(nvt_panel_bootloader_reset(&panel) == -ENXIO && count == i + 1);
            }
            reset(); failures[0] = -EREMOTEIO; failures[1] = -ENXIO;
            assert(nvt_panel_vdd_recover(&panel) == -EREMOTEIO && count == 2);
        } else {
            assert(!strcmp(argv[1], "race"));
            pthread_t reader, remover; block_io = true;
            assert(!pthread_create(&reader, NULL, recover, NULL));
            mutex_lock(&gate);
            while (!entered) assert(!pthread_cond_wait(&condition, &gate));
            mutex_unlock(&gate);
            assert(!pthread_create(&remover, NULL, unpublish, NULL));
            while (!atomic_load(&removing)) { }
            assert(!atomic_load(&removed));
            mutex_lock(&gate); release_io = true; assert(!pthread_cond_broadcast(&condition)); mutex_unlock(&gate);
            assert(!pthread_join(reader, NULL) && !pthread_join(remover, NULL));
            assert(atomic_load(&removed) && !nvt_panel_provider && count == 13);
            assert(nvt_panel_vdd_recover(&panel) == -ENODEV && count == 13);
        }
    }
    nvt_unpublish_panel(&state);
    assert(!pthread_mutex_destroy(&state.lock));
    return 0;
}
