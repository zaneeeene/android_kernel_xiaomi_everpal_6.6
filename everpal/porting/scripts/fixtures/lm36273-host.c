#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#include <sys/types.h>

typedef uint8_t u8;
#define __init
#define __exit
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1U << (n))
#define I2C_FUNC_I2C 1
#define THIS_MODULE ((void *)1)
#define DEFINE_MUTEX(name) pthread_mutex_t name = PTHREAD_MUTEX_INITIALIZER
#define EXPORT_SYMBOL(name)
#define EXPORT_SYMBOL_GPL(name)
#define MODULE_DEVICE_TABLE(kind, table)
#define MODULE_AUTHOR(value)
#define MODULE_DESCRIPTION(value)
#define MODULE_LICENSE(value)
#define module_init(fn)
#define module_exit(fn)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define LCM_LOGI(...) ((void)0)

struct i2c_adapter { bool supported; } adapter = { true };
struct i2c_client { struct i2c_adapter *adapter; } client = { &adapter }, second = { &adapter };
struct of_device_id { const char *compatible; };
struct i2c_device_id { char name[20]; unsigned long data; };
struct i2c_driver {
    struct { const char *name; const struct of_device_id *of_match_table; } driver;
    int (*probe)(struct i2c_client *);
    void (*remove)(struct i2c_client *);
    const struct i2c_device_id *id_table;
};
struct device_node { int unused; } chosen;
static int node_refs, boot_bytes;
static bool chosen_exists = true;
static const char *bootargs = "androidboot.lcm_white_ponit_x=5 androidboot.lcm_white_ponit_y=7 androidboot.lcm_white_ponit_lv=90";
static const char *saved_command_line;
static int registration_error;
static bool registered;
static pthread_mutex_t io_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t io_cond = PTHREAD_COND_INITIALIZER;
static bool block_send, send_entered, release_send;
static atomic_bool client_dead;
static atomic_bool remover_started, remover_done;
static struct { unsigned char reg, value; pthread_t owner; } writes[20000];
static size_t write_count;
static int faults[20000];
static unsigned int delays[20000];
static size_t delay_count;

static void mutex_lock(pthread_mutex_t *lock) { assert(!pthread_mutex_lock(lock)); }
static void mutex_unlock(pthread_mutex_t *lock) { assert(!pthread_mutex_unlock(lock)); }
static int i2c_check_functionality(struct i2c_adapter *a, int functions)
{
    assert(functions == I2C_FUNC_I2C); return a->supported;
}
static int i2c_master_send(const struct i2c_client *c, const char *data, int bytes)
{
    assert((c == &client || c == &second) && bytes == 2);
    mutex_lock(&io_lock);
    assert(!atomic_load(&client_dead));
    assert(write_count < ARRAY_SIZE(writes));
    size_t index = write_count++;
    writes[index].reg = (unsigned char)data[0];
    writes[index].value = (unsigned char)data[1];
    writes[index].owner = pthread_self();
    if (block_send) {
        block_send = false; send_entered = true;
        assert(!pthread_cond_broadcast(&io_cond));
        while (!release_send) assert(!pthread_cond_wait(&io_cond, &io_lock));
    }
    int result = faults[index];
    mutex_unlock(&io_lock);
    return result;
}
static void msleep(unsigned int ms)
{
    assert(delay_count < ARRAY_SIZE(delays)); delays[delay_count++] = ms;
}
static void usleep_range(unsigned long low, unsigned long high)
{
    assert(low == 2000 && high >= low); msleep((unsigned int)(low / 1000));
}
static void mdelay(unsigned int ms) { msleep(ms); }
static int kstrtouint(const char *text, unsigned int base, unsigned int *value)
{
    if (!*text || *text == '-') return -EINVAL;
    char *end;
    errno = 0;
    unsigned long parsed = strtoul(text, &end, base);
    if (errno || parsed > UINT_MAX) return -ERANGE;
    if (*end) return -EINVAL;
    *value = (unsigned int)parsed; return 0;
}
static struct device_node *of_find_node_by_path(const char *path)
{
    assert(!strcmp(path, "/chosen"));
    if (!chosen_exists) return NULL;
    node_refs++; return &chosen;
}
static const void *of_get_property(struct device_node *node, const char *key, int *bytes)
{
    assert(node == &chosen && !strcmp(key, "bootargs"));
    *bytes = boot_bytes; return bootargs;
}
static void of_node_put(struct device_node *node)
{
    assert(node == &chosen && node_refs > 0); node_refs--;
}
static int i2c_add_driver(struct i2c_driver *driver)
{
    assert(!registered && driver->probe && driver->remove);
    assert(!strcmp(driver->driver.name, "I2C_LCD_BIAS"));
    assert(!strcmp(driver->driver.of_match_table[0].compatible, "mediatek,i2c_lcd_bias"));
    assert(!strcmp(driver->id_table[0].name, "I2C_LCD_BIAS"));
    if (registration_error) return registration_error;
    registered = true; return 0;
}
static void i2c_del_driver(struct i2c_driver *driver)
{
    assert(registered); driver->remove(&client); registered = false;
}

/* DRIVER_HEADER */
/* DRIVER_SOURCE */
/* STOCK_CONTROL */

static void reset_io(void)
{
    write_count = delay_count = 0;
    for (size_t i = 0; i < ARRAY_SIZE(faults); i++) faults[i] = 2;
}
static void expect_write(size_t n, unsigned int reg, unsigned int value)
{
    assert(n < write_count && writes[n].reg == reg && writes[n].value == value);
}
static void expect_output(int output, bool enabled)
{
    assert(write_count == (enabled ? 4U : 3U));
    expect_write(0, 0x04, output & 7);
    expect_write(1, 0x05, output >> 3);
    expect_write(2, 0x08, enabled ? 0x17 : 0);
    if (enabled) expect_write(3, 0x03, 0xcd);
}
static void rebind(void)
{
    lm36273_remove(&client); atomic_store(&client_dead, false);
    assert(!lm36273_probe(&client)); reset_io();
}
static void *set_brightness(void *unused)
{
    (void)unused; assert(!lm36273_brightness_set(255)); return NULL;
}
static void *remove_client(void *unused)
{
    (void)unused; atomic_store(&remover_started, true);
    lm36273_remove(&client); atomic_store(&client_dead, true);
    atomic_store(&remover_done, true); return NULL;
}
static void *writer(void *argument)
{
    int level = *(int *)argument;
    for (int i = 0; i < 500; i++) assert(!lm36273_brightness_set(level));
    return NULL;
}

int main(int argc, char **argv)
{
    assert(argc == 2); reset_io();
    boot_bytes = (int)strlen(bootargs) + 1; saved_command_line = bootargs;
    if (!strcmp(argv[1], "stock")) {
        stock_client = NULL;
        assert(stock_write(0x02, 0x38) == 0 && !write_count);
        stock_client = &client; faults[0] = 1;
        assert(stock_write(0x02, 0x38) == 1);
        reset_io(); faults[0] = -EREMOTEIO;
        assert(stock_configure() == 2 && write_count == 2);
        expect_write(0, 0x02, 0x38); expect_write(1, 0x03, 0x85);
        puts("Stock controls reproduce missing-client success, short-send acceptance, skipped voltage writes and lost first error.");
        return 0;
    }
    if (!strcmp(argv[1], "lifetime")) {
        assert(lm36273_bl_bias_conf() == -ENODEV);
        assert(lm36273_bias_enable(1, 1) == -ENODEV);
        assert(lm36273_brightness_set(255) == -ENODEV);
        assert(hbm_brightness_set(1) == -ENODEV);
        assert(hbm_brightness_get() == -ENODEV && lcm_get_cur_level() == -ENODEV);
        assert(lm36273_set_panel_variant(LM36273_PANEL_K16A_CSOT) == -ENODEV);
        adapter.supported = false;
        assert(lm36273_probe(&client) == -EOPNOTSUPP);
        adapter.supported = true; registration_error = -ENOMEM;
        assert(lm36273_init() == -ENOMEM && !registered && !node_refs);
        registration_error = 0; assert(!lm36273_init() && registered);
        assert(!lm36273_probe(&client) && !write_count);
        assert(lm36273_probe(&second) == -EBUSY);
        lm36273_remove(&second); assert(!lm36273_brightness_set(255));
        lm36273_exit(); assert(!registered);
        reset_io(); assert(lm36273_brightness_set(100) == -ENODEV && !write_count);
        rebind(); assert(!hbm_brightness_get() && !lcm_get_cur_level());
        assert(hbm_brightness_set(3) == -ENODATA);
        return 0;
    }
    assert(!lm36273_probe(&client));
    if (!strcmp(argv[1], "config")) {
        assert(!lm36273_bl_bias_conf() && write_count == 4);
        expect_write(0, 0x02, 0x38); expect_write(1, 0x03, 0x85);
        expect_write(2, 0x0d, 0x1e); expect_write(3, 0x0e, 0x1e);
        assert(delay_count == 1 && delays[0] == 2);
        const int errors[] = { -EREMOTEIO, 0, 1, 3 };
        for (size_t i = 0; i < 4; i++) for (size_t j = 0; j < ARRAY_SIZE(errors); j++) {
            reset_io(); faults[i] = errors[j];
            assert(lm36273_bl_bias_conf() == (errors[j] < 0 ? errors[j] : -EIO));
            assert(write_count == i + 1);
        }
    } else if (!strcmp(argv[1], "bias")) {
        assert(lm36273_bias_enable(2, 1) == -EINVAL && !write_count);
        assert(lm36273_bias_enable(1, -1) == -EINVAL && !write_count);
        assert(!lm36273_bias_enable(1, 1) && write_count == 2);
        expect_write(0, 0x09, 0x9c); expect_write(1, 0x09, 0x9e);
        assert(delay_count == 1 && delays[0] == 1);
        reset_io(); assert(!lm36273_bias_enable(0, 3) && write_count == 3);
        expect_write(0, 0x09, 0x9c); expect_write(1, 0x09, 0x98); expect_write(2, 0x09, 0x18);
        assert(delay_count == 2 && delays[0] == 3 && delays[1] == 3);
        reset_io(); assert(!lm36273_bias_enable(1, 500) && delays[0] == 100);
        for (size_t i = 0; i < 2; i++) {
            reset_io(); faults[i] = -EREMOTEIO;
            assert(lm36273_bias_enable(1, 0) == -EREMOTEIO && write_count == i + 1);
        }
        for (size_t i = 0; i < 3; i++) {
            reset_io(); faults[i] = -EREMOTEIO;
            assert(lm36273_bias_enable(0, 3) == -EREMOTEIO && write_count == 3);
        }
        reset_io(); faults[0] = -EREMOTEIO; faults[1] = -ENXIO; faults[2] = 1;
        assert(lm36273_bias_enable(0, 3) == -EREMOTEIO && write_count == 3);
    } else if (!strcmp(argv[1], "brightness")) {
        assert(lm36273_brightness_set(-1) == -EINVAL && !write_count);
        const int levels[] = { 0, 1, 2, 85, 255, 1024, 2047, INT_MAX };
        for (size_t i = 0; i < ARRAY_SIZE(levels); i++) {
            reset_io(); assert(!lm36273_brightness_set(levels[i]));
            int limited = levels[i] > 2047 ? 2047 : levels[i];
            expect_output(limited * 180 / 255, limited != 0);
            assert(lcm_get_cur_level() == limited);
        }
        const int errors[] = { -EREMOTEIO, 0, 1, 3 };
        for (size_t i = 0; i < 4; i++) for (size_t j = 0; j < ARRAY_SIZE(errors); j++) {
            reset_io(); assert(!lm36273_brightness_set(255));
            reset_io(); faults[i] = errors[j];
            assert(lm36273_brightness_set(1024) == (errors[j] < 0 ? errors[j] : -EIO));
            assert(lcm_get_cur_level() == 255 && write_count == i + 1);
            reset_io(); assert(!lm36273_brightness_set(1024));
            expect_output(1024 * 180 / 255, true);
        }
    } else if (!strcmp(argv[1], "hbm")) {
        assert(hbm_brightness_set(-1) == -EINVAL && hbm_brightness_set(4) == -EINVAL);
        assert(hbm_brightness_set(3) == -ENODATA && !write_count);
        assert(lm36273_set_panel_variant(LM36273_PANEL_UNKNOWN) == -EINVAL);
        assert(!lm36273_set_panel_variant(LM36273_PANEL_K16A_TIANMA));
        assert(!hbm_brightness_set(3)); expect_output(0, false);
        reset_io(); assert(!lm36273_brightness_set(255)); expect_output(1750, true);
        reset_io(); assert(!lm36273_brightness_set(1024)); expect_output(1750, true);
        reset_io(); assert(!hbm_brightness_set(0)); expect_output(1024 * 180 / 255, true);
        const int expected[] = { 0, 1533, 1622, 1750 };
        for (int i = 1; i <= 3; i++) {
            reset_io(); assert(!hbm_brightness_set(i)); expect_output(expected[i], true);
            assert(hbm_brightness_get() == i);
        }
        reset_io(); faults[2] = -EREMOTEIO;
        assert(lm36273_set_panel_variant(LM36273_PANEL_K16A_CSOT) == -EREMOTEIO);
        assert(lm36273_panel == LM36273_PANEL_K16A_TIANMA);
        reset_io(); assert(!lm36273_set_panel_variant(LM36273_PANEL_K16A_CSOT));
        expect_output(1726, true);
        for (size_t i = 0; i < 4; i++) {
            reset_io(); faults[i] = -EREMOTEIO;
            assert(hbm_brightness_set(1) == -EREMOTEIO && hbm_brightness_get() == 3);
            reset_io(); assert(!hbm_brightness_set(3)); expect_output(1726, true);
        }
        reset_io(); assert(!lm36273_brightness_set(0)); expect_output(0, false);
        reset_io(); assert(!hbm_brightness_set(0)); expect_output(0, false);
    } else if (!strcmp(argv[1], "calibration")) {
        struct lm36273_white_point point;
        assert(lm36273_get_white_point(NULL) == -EINVAL);
        lm36273_load_calibration(); assert(!node_refs);
        assert(!lm36273_get_white_point(&point));
        assert(point.valid == 7 && point.x == 177 && point.y == 199 && point.luminance == 90);
        const char *invalid[] = { "", "androidboot.lcm_white_ponit_x=-1", "androidboot.lcm_white_ponit_y=4294967295",
            "xandroidboot.lcm_white_ponit_x=5", "androidboot.lcm_white_ponit_x=4294967296",
            "androidboot.lcm_white_ponit_lv=oops", "androidboot.lcm_white_ponit_x=", "androidboot.lcm_white_ponit_x=1234567890123456" };
        for (size_t i = 0; i < ARRAY_SIZE(invalid); i++) {
            lm36273_parse_calibration(invalid[i], strlen(invalid[i]) + 1);
            assert(!lm36273_get_white_point(&point) && !point.valid && !point.x && !point.y && !point.luminance);
        }
        char unterminated[] = { 'x', 'y', 'z' };
        lm36273_parse_calibration(unterminated, sizeof(unterminated));
        assert(!lm36273_get_white_point(&point) && !point.valid);
        lm36273_parse_calibration(NULL, 0); assert(!node_refs);
        const char *partial = "androidboot.lcm_white_ponit_x=bad androidboot.lcm_white_ponit_y=8 androidboot.lcm_white_ponit_lv=4294967295";
        lm36273_parse_calibration(partial, strlen(partial) + 1);
        assert(!lm36273_get_white_point(&point) && point.valid == 6 && point.x == 0 && point.y == 200 && point.luminance == UINT_MAX);
#ifdef MODULE
        chosen_exists = false; lm36273_load_calibration(); assert(!node_refs);
        chosen_exists = true; boot_bytes = -1; lm36273_load_calibration(); assert(!node_refs);
        assert(!lm36273_get_white_point(&point) && !point.valid);
#endif
    } else if (!strcmp(argv[1], "concurrency")) {
        pthread_t threads[2]; int levels[] = { 255, 1024 };
        assert(!pthread_create(&threads[0], NULL, writer, &levels[0]));
        assert(!pthread_create(&threads[1], NULL, writer, &levels[1]));
        assert(!pthread_join(threads[0], NULL) && !pthread_join(threads[1], NULL));
        assert(write_count == 4000);
        for (size_t i = 0; i < write_count; i += 4) {
            assert(writes[i].reg == 0x04 && writes[i + 1].reg == 0x05 && writes[i + 2].reg == 0x08 && writes[i + 3].reg == 0x03);
            for (size_t j = 1; j < 4; j++) assert(pthread_equal(writes[i].owner, writes[i + j].owner));
            int output = writes[i].value | (writes[i + 1].value << 3);
            assert(output == 180 || output == 1024 * 180 / 255);
        }
    } else if (!strcmp(argv[1], "remove-race")) {
        pthread_t setter, remover;
        block_send = true;
        assert(!pthread_create(&setter, NULL, set_brightness, NULL));
        mutex_lock(&io_lock);
        while (!send_entered) assert(!pthread_cond_wait(&io_cond, &io_lock));
        mutex_unlock(&io_lock);
        assert(!pthread_create(&remover, NULL, remove_client, NULL));
        while (!atomic_load(&remover_started)) { }
        assert(!atomic_load(&remover_done));
        mutex_lock(&io_lock); release_send = true;
        assert(!pthread_cond_broadcast(&io_cond)); mutex_unlock(&io_lock);
        assert(!pthread_join(setter, NULL) && !pthread_join(remover, NULL));
        assert(atomic_load(&remover_done) && write_count == 4);
        assert(lm36273_brightness_set(255) == -ENODEV && write_count == 4);
        rebind(); assert(!lm36273_brightness_set(255)); expect_output(180, true);
    } else {
        assert(!"Unknown case");
    }
    lm36273_remove(&client);
    return 0;
}
