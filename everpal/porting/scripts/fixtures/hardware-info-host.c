#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/types.h>

#define __user
#define __init
#define __exit
#define THIS_MODULE ((void *)1)
#define PAGE_SIZE 4096
#define MISC_DYNAMIC_MINOR 255
#define DEFINE_MUTEX(name) pthread_mutex_t name = PTHREAD_MUTEX_INITIALIZER
#define module_init(fn)
#define module_exit(fn)
#define EXPORT_SYMBOL_GPL(fn)
#define MODULE_LICENSE(value)
#define MODULE_AUTHOR(value)
#define MODULE_DESCRIPTION(value)
struct file { int unused; } file;
struct inode { int unused; } inode;
struct device { int unused; } device;
struct device_attribute { ssize_t (*show)(struct device *, struct device_attribute *, char *); };
#define DEVICE_ATTR(name, mode, showfn, storefn) struct device_attribute dev_attr_##name = { showfn }
struct platform_device { struct device dev; } platform;
struct file_operations {
    void *owner;
    int (*open)(struct inode *, struct file *);
    long (*unlocked_ioctl)(struct file *, unsigned int, unsigned long);
    long (*compat_ioctl)(struct file *, unsigned int, unsigned long);
};
struct miscdevice { int minor; const char *name; const struct file_operations *fops; };
struct platform_driver {
    struct { const char *name; void *owner; } driver;
    int (*probe)(struct platform_device *);
    int (*remove)(struct platform_device *);
};
struct device_node { int unused; } chosen;
static bool chosen_exists = true;
static const char *bootargs = "xboard_id=bad board_id=evergreen hw_id=rev1";
static int bootbytes, node_refs;
#ifndef MODULE
static const char *saved_command_line;
#endif
static bool fail_from_user, fail_to_user;
static size_t copied_in, copied_out;
static int misc_error, platform_error, attribute_error;
static bool misc_live, platform_live, attribute_live;
static char lifecycle[32];
static size_t lifecycle_used;

static void mutex_lock(pthread_mutex_t *lock) { assert(!pthread_mutex_lock(lock)); }
static void mutex_unlock(pthread_mutex_t *lock) { assert(!pthread_mutex_unlock(lock)); }
static ssize_t strscpy(char *to, const char *from, size_t size)
{
    size_t length = strnlen(from, size);
    if (length >= size) return -E2BIG;
    memcpy(to, from, length + 1); return (ssize_t)length;
}
static int copy_from_user(void *to, const void *from, size_t size)
{
    copied_in = size;
    if (fail_from_user) return 1;
    memcpy(to, from, size); return 0;
}
static int copy_to_user(void *to, const void *from, size_t size)
{
    copied_out = size;
    if (fail_to_user) return 1;
    memcpy(to, from, size); return 0;
}
static void *compat_ptr(unsigned long arg) { return (void *)arg; }
static struct device_node *of_find_node_by_path(const char *path)
{
    assert(!strcmp(path, "/chosen"));
    if (!chosen_exists) return NULL;
    node_refs++; return &chosen;
}
static const void *of_get_property(struct device_node *node, const char *key, int *bytes)
{
    assert(node == &chosen && !strcmp(key, "bootargs"));
    *bytes = bootbytes; return bootargs;
}
static void of_node_put(struct device_node *node)
{
    assert(node == &chosen && node_refs > 0); node_refs--;
}
static int simple_open(struct inode *node, struct file *fp) { (void)node; (void)fp; return 0; }
static int sysfs_emit_at(char *buf, size_t at, const char *format, ...)
{
    assert(at < PAGE_SIZE);
    va_list args; va_start(args, format);
    int used = vsnprintf(buf + at, PAGE_SIZE - at, format, args);
    va_end(args);
    assert(used >= 0 && (size_t)used < PAGE_SIZE - at); return used;
}
static int misc_register(struct miscdevice *misc)
{
    assert(!misc_live && !strcmp(misc->name, "hardwareinfo"));
    assert(misc->fops->owner == THIS_MODULE && misc->fops->unlocked_ioctl && misc->fops->compat_ioctl);
    lifecycle[lifecycle_used++] = 'm';
    if (misc_error) return misc_error;
    misc_live = true; return 0;
}
static void misc_deregister(struct miscdevice *misc)
{
    (void)misc; assert(misc_live); misc_live = false; lifecycle[lifecycle_used++] = 'M';
}
static int platform_driver_register(struct platform_driver *driver)
{
    assert(!platform_live && !strcmp(driver->driver.name, "boardinfo"));
    lifecycle[lifecycle_used++] = 'p';
    if (platform_error) return platform_error;
    platform_live = true; return 0;
}
static void platform_driver_unregister(struct platform_driver *driver)
{
    assert(platform_live); platform_live = false; lifecycle[lifecycle_used++] = 'P';
    if (attribute_live) assert(!driver->remove(&platform));
}
static int device_create_file(struct device *dev, struct device_attribute *attr)
{
    (void)dev; assert(attr && attr->show && !attribute_live);
    if (attribute_error) return attribute_error;
    attribute_live = true; return 0;
}
static void device_remove_file(struct device *dev, struct device_attribute *attr)
{
    (void)dev; (void)attr; assert(attribute_live); attribute_live = false;
}

/* DRIVER_ABI */
/* DRIVER_SOURCE */

static const struct { unsigned int command; int item; } original_gets[] = {
/* STOCK_GET_CONTRACT */
};

static void set_bootargs(const char *text)
{
    bootargs = text; bootbytes = text ? (int)strlen(text) + 1 : 0;
#ifndef MODULE
    saved_command_line = text ? text : "";
#endif
}
static long ioctl_get(unsigned int cmd, char *value)
{
    return hardwareinfo_ioctl(&file, cmd, (unsigned long)value);
}
static void *writer(void *unused)
{
    (void)unused;
    char value[64];
    for (int i = 0; i < 3000; i++) {
        memset(value, i % 2 ? 'A' : 'B', 63); value[63] = 0;
        assert(!hardwareinfo_set_prop(HARDWARE_TP, value));
    }
    return NULL;
}
static void *reader(void *unused)
{
    (void)unused;
    char value[65];
    for (int i = 0; i < 3000; i++) {
        memset(value, 0, sizeof(value));
        /* Avoid sharing the host-only copy recorder between readers. */
        assert(!hardwareinfo_ioctl(&file, HARDWARE_TP_GET, (unsigned long)value));
        assert(strlen(value) == 63 && (value[0] == 'A' || value[0] == 'B'));
        for (int j = 1; j < 63; j++) assert(value[j] == value[0]);
    }
    return NULL;
}

int main(int argc, char **argv)
{
    assert(argc == 2); set_bootargs(bootargs);
    if (!strcmp(argv[1], "lifetime")) {
        misc_error = -ENOMEM;
        assert(hardwareinfo_init_module() == -ENOMEM && !misc_live && !platform_live);
        misc_error = 0; platform_error = -EIO;
        assert(hardwareinfo_init_module() == -EIO && !misc_live && !platform_live);
        assert(lifecycle_used == 4 && !memcmp(lifecycle, "mmpM", 4));
        platform_error = 0;
        assert(!hardwareinfo_init_module() && misc_live && platform_live);
        attribute_error = -ENOMEM;
        assert(boardinfo_probe(&platform) == -ENOMEM && !attribute_live);
        attribute_error = 0; assert(!boardinfo_probe(&platform) && attribute_live);
        hardwareinfo_exit_module(); assert(!misc_live && !platform_live && !attribute_live);
        assert(!memcmp(lifecycle, "mmpMmpMP", 8));
        return 0;
    }
    assert(!hardwareinfo_init_module());
    char value[64] = {0}, output[128];
    if (!strcmp(argv[1], "publication")) {
        assert(hardwareinfo_set_prop(-1, "bad") == -EINVAL);
        assert(hardwareinfo_set_prop(HARDWARE_MAX_ITEM, "bad") == -EINVAL);
        assert(hardwareinfo_set_prop(HARDWARE_TP, NULL) == -EINVAL);
        memset(value, 'x', sizeof(value));
        assert(hardwareinfo_set_prop(HARDWARE_TP, value) == -E2BIG);
        value[63] = 0; assert(!hardwareinfo_set_prop(HARDWARE_TP, value));
        assert(!strcmp(value, Tp_name));
        for (size_t i = 0; i < sizeof(original_gets) / sizeof(original_gets[0]); i++) {
            unsigned int cmd = original_gets[i].command; int item = original_gets[i].item;
            assert(_IOC_SIZE(cmd) == 64);
            snprintf(value, sizeof(value), "published-%d", item);
            assert(!hardwareinfo_set_prop(item, value));
            memset(output, 0x5a, sizeof(output));
            assert(!ioctl_get(cmd, output));
            const char *expected = item == HARDWARE_BOARD_ID ? "evergreen" :
                                   item == HARDWARE_HARDWARE_ID ? "rev1" : value;
            size_t length = strlen(expected);
            assert(copied_out == length && !memcmp(output, expected, length));
            assert(output[length] == 0x5a);
        }
        assert(ioctl_get(0, output) == -EINVAL);
        memset(Tp_name, 'z', sizeof(Tp_name));
        assert(ioctl_get(HARDWARE_TP_GET, output) == -EOVERFLOW);
    } else if (!strcmp(argv[1], "ioctl")) {
        const unsigned int sets[] = { HARDWARE_BACK_CAM_MOUDULE_ID_SET, HARDWARE_FRONT_CAM_MODULE_ID_SET };
        const unsigned int gets[] = { HARDWARE_BACK_CAM_MOUDULE_ID_GET, HARDWARE_FRONT_CAM_MODULE_ID_GET };
        for (int i = 0; i < 2; i++) {
            memset(value, 0, sizeof(value)); strcpy(value, "longer-than-pointer-module-identity");
            assert(_IOC_SIZE(sets[i]) == sizeof(value));
            fail_from_user = true;
            assert(ioctl_get(sets[i], value) == -EFAULT); fail_from_user = false;
            assert(!ioctl_get(sets[i], value) && copied_in == sizeof(value));
            memset(output, 0, sizeof(output)); assert(!ioctl_get(gets[i], output));
            assert(!strcmp(output, value));
            memset(value, 'x', sizeof(value)); assert(ioctl_get(sets[i], value) == -E2BIG);
            fail_to_user = true; assert(ioctl_get(gets[i], output) == -EFAULT); fail_to_user = false;
            assert(!hardwareinfo_compat_ioctl(&file, gets[i], (unsigned long)output));
        }
    } else if (!strcmp(argv[1], "boot")) {
        assert(!hardwareinfo_parse_boot_arg("board_id=ok", 12, "board_id=", value));
        assert(!strcmp(value, "ok"));
        assert(hardwareinfo_parse_boot_arg("xboard_id=bad", 14, "board_id=", value) == -ENODATA);
        assert(hardwareinfo_parse_boot_arg("board_id=x", 10, "board_id=", value) == -EINVAL);
        char big[100]; memset(big, 'x', sizeof(big)); memcpy(big, "board_id=", 9); big[99] = 0;
        assert(hardwareinfo_parse_boot_arg(big, sizeof(big), "board_id=", value) == -E2BIG);
        set_bootargs("board_id=first board_id=second");
        assert(!hardwareinfo_boot_arg("board_id=", value) && !strcmp(value, "first"));
        assert(node_refs == 0);
        set_bootargs(""); assert(hardwareinfo_boot_arg("hw_id=", value) == -ENODATA);
#ifdef MODULE
        chosen_exists = false;
        assert(hardwareinfo_boot_arg("board_id=", value) == -ENODATA);
        chosen_exists = true; set_bootargs(NULL);
        assert(hardwareinfo_boot_arg("board_id=", value) == -ENODATA);
        bootargs = "not-terminated"; bootbytes = 3;
        assert(hardwareinfo_boot_arg("board_id=", value) == -EINVAL);
        assert(node_refs == 0);
#endif
    } else if (!strcmp(argv[1], "sysfs")) {
        for (int i = 0; i < HARDWARE_MAX_ITEM; i++) {
            assert(hardwareinfo_items[i]);
            memset(value, 'V', 63); value[63] = 0; assert(!hardwareinfo_set_prop(i, value));
        }
        memset(Lcm_name, 'L', sizeof(Lcm_name));
        struct { char before[16], page[PAGE_SIZE], after[16]; } guarded;
        memset(&guarded, 0x5a, sizeof(guarded));
        ssize_t used = show_boardinfo(&device, &dev_attr_boardinfo, guarded.page);
        assert(used > 0 && used < PAGE_SIZE && guarded.page[used] == 0);
        for (int i = 0; i < 16; i++) assert(guarded.before[i] == 0x5a && guarded.after[i] == 0x5a);
    } else {
        assert(!strcmp(argv[1], "concurrency"));
        memset(value, 'A', 63); value[63] = 0; assert(!hardwareinfo_set_prop(HARDWARE_TP, value));
        pthread_t publishing, reading;
        assert(!pthread_create(&publishing, NULL, writer, NULL));
        assert(!pthread_create(&reading, NULL, reader, NULL));
        assert(!pthread_join(publishing, NULL)); assert(!pthread_join(reading, NULL));
    }
    hardwareinfo_exit_module();
    puts("PASS hardware-info source/ABI/fault/ownership checks");
    return 0;
}
