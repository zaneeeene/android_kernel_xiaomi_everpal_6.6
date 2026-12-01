/* Kernel-service mocks for testing the unchanged compiled bridge source.
 * Not included in a kernel build or shipped as driver implementations.
 */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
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
#define CONFIG_COMPAT 1
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define MISC_DYNAMIC_MINOR 255
#define DL_FLAG_AUTOREMOVE_CONSUMER 1
#define EXPORT_SYMBOL_GPL(name)
#define MODULE_DEVICE_TABLE(type, name)
#define MODULE_DESCRIPTION(text)
#define MODULE_LICENSE(text)
#define subsys_initcall(name)
#define module_exit(name)
#define no_llseek NULL
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#define container_of(ptr, type, member) \
	((type *)((char *)(ptr) - offsetof(type, member)))
#define ERR_PTR(error) ((void *)(intptr_t)(error))
#define PTR_ERR(ptr) ((intptr_t)(ptr))
#define IS_ERR(ptr) ((uintptr_t)(ptr) >= (uintptr_t)-4095)

struct module { atomic_int refs; bool going; };
static struct module provider_module;
#define THIS_MODULE (&provider_module)

struct mutex { pthread_mutex_t lock; };
#define __MUTEX_INITIALIZER(name) { .lock = PTHREAD_MUTEX_INITIALIZER }
static _Thread_local int lock_depth;
static _Thread_local bool unregister_thread;
static atomic_bool unregister_lock_entered;
static void mutex_lock(struct mutex *m)
{
	if (unregister_thread)
		atomic_store(&unregister_lock_entered, true);
	assert(!pthread_mutex_lock(&m->lock));
	lock_depth++;
}
static void mutex_unlock(struct mutex *m)
{
	lock_depth--;
	assert(!pthread_mutex_unlock(&m->lock));
}

typedef int wait_queue_head_t;
#define __WAIT_QUEUE_HEAD_INITIALIZER(name) 0
struct kref { atomic_int count; };
static void kref_init(struct kref *r) { atomic_init(&r->count, 1); }
static void kref_get(struct kref *r) { assert(atomic_fetch_add(&r->count, 1) > 0); }
static void kref_put(struct kref *r, void (*release)(struct kref *))
{
	int previous = atomic_fetch_sub(&r->count, 1);
	assert(previous > 0);
	if (previous == 1)
		release(r);
}

struct inode { int unused; };
struct file { void *private_data; };
struct file_operations {
	struct module *owner;
	int (*open)(struct inode *, struct file *);
	long (*unlocked_ioctl)(struct file *, unsigned int, unsigned long);
	long (*compat_ioctl)(struct file *, unsigned int, unsigned long);
	int (*release)(struct inode *, struct file *);
	void *llseek;
};
struct kobject { int unused; };
struct device { void *of_node; void *data; struct kobject kobj; };
struct class { int unused; };
struct attribute { const char *name; unsigned int mode; };
struct device_attribute { struct attribute attr; };
#define DEVICE_ATTR(name, mode, show, store) \
	struct device_attribute dev_attr_##name = { .attr = { #name, mode } }
struct attribute_group { struct attribute **attrs; };
struct miscdevice {
	int minor;
	const char *name;
	const struct file_operations *fops;
	struct device *parent;
};
struct of_device_id { const char *compatible; };
struct platform_device { struct device dev; };
struct platform_driver {
	int (*probe)(struct platform_device *);
	int (*remove)(struct platform_device *);
	struct { const char *name; const struct of_device_id *of_match_table; } driver;
};
struct device_link { unsigned int flags; struct device *consumer, *supplier; };

static int allocations, allocation_call, fail_allocation;
static bool fail_misc, fail_class, fail_device, fail_sysfs, fail_link;
static int registered_misc, classes, devices, groups, notifications;
static bool fail_copy_in, fail_copy_out;
static struct device_link observed_link;
static int xiaomi_touch_dev_open(struct inode *, struct file *);

static void *kzalloc(size_t size, int flags)
{
	(void)flags;
	if (++allocation_call == fail_allocation)
		return NULL;
	void *p = calloc(1, size);
	assert(p);
	allocations++;
	return p;
}
static void kfree(void *p)
{
	if (p) {
		allocations--;
		assert(allocations >= 0);
		free(p);
	}
}
static int try_module_get(struct module *owner)
{
	if (!owner)
		return 1;
	if (owner->going)
		return 0;
	atomic_fetch_add(&owner->refs, 1);
	return 1;
}
static void module_put(struct module *owner)
{
	if (owner)
		assert(atomic_fetch_sub(&owner->refs, 1) > 0);
}
static size_t copy_from_user(void *to, const void *from, size_t size)
{
	assert(size == 6 * sizeof(int));
	if (fail_copy_in)
		return size;
	memcpy(to, from, size);
	return 0;
}
static size_t copy_to_user(void *to, const void *from, size_t size)
{
	assert(size == 6 * sizeof(int));
	if (fail_copy_out)
		return size;
	memcpy(to, from, size);
	return 0;
}
static long compat_ptr_ioctl(struct file *f, unsigned int cmd, unsigned long arg)
{
	(void)f; (void)cmd; (void)arg;
	/* Only the real kernel compat helper is used in the ARM64 module build. */
	return -ENOSYS;
}
static void *dev_get_drvdata(struct device *d) { return d->data; }
static void platform_set_drvdata(struct platform_device *p, void *data)
{
	p->dev.data = data;
}
static void *platform_get_drvdata(struct platform_device *p) { return p->dev.data; }
static int of_property_read_string(void *node, const char *key, const char **out)
{
	assert(!strcmp(key, "touch,name"));
	if (!node)
		return -EINVAL;
	*out = "xiaomi-touch";
	return 0;
}
static int misc_register(struct miscdevice *m)
{
	struct file unopened = {0};
	assert(!lock_depth);
	assert(!strcmp(m->name, "xiaomi-touch"));
	assert(xiaomi_touch_dev_open(NULL, &unopened) == -ENODEV);
	if (fail_misc)
		return -EIO;
	registered_misc++;
	return 0;
}
static void misc_deregister(struct miscdevice *m)
{
	(void)m;
	assert(!lock_depth);
	assert(registered_misc-- == 1);
}
static struct class *class_create(const char *name)
{
	assert(!strcmp(name, "touch"));
	if (fail_class)
		return ERR_PTR(-ENOMEM);
	classes++;
	return calloc(1, sizeof(struct class));
}
static void class_destroy(struct class *c)
{
	assert(!lock_depth && classes-- == 1);
	free(c);
}
static struct device *device_create(struct class *c, struct device *parent,
				   unsigned int devt, void *data, const char *name)
{
	assert(c && parent && devt == 'T' && !strcmp(name, "touch_dev"));
	if (fail_device)
		return ERR_PTR(-ENOMEM);
	struct device *d = calloc(1, sizeof(*d));
	assert(d);
	d->data = data;
	devices++;
	return d;
}
static void device_unregister(struct device *d)
{
	assert(!lock_depth && devices-- == 1);
	free(d);
}
static int sysfs_create_group(struct kobject *k, const struct attribute_group *g)
{
	(void)k;
	assert(!strcmp(g->attrs[0]->name, "palm_sensor"));
	assert(g->attrs[0]->mode == 0664);
	if (fail_sysfs)
		return -EIO;
	groups++;
	return 0;
}
static void sysfs_remove_group(struct kobject *k, const struct attribute_group *g)
{
	(void)k; (void)g;
	assert(!lock_depth && groups-- == 1);
}
static void sysfs_notify(struct kobject *k, const char *dir, const char *name)
{
	assert(k && !dir && !strcmp(name, "palm_sensor"));
	notifications++;
}
static ssize_t sysfs_emit(char *out, const char *format, int value)
{
	return sprintf(out, format, value);
}
static int kstrtouint(const char *s, unsigned int base, unsigned int *out)
{
	char *end;
	if (!s[0] || s[0] == '-')
		return -EINVAL;
	errno = 0;
	unsigned long value = strtoul(s, &end, base);
	if (errno || value > UINT_MAX)
		return -ERANGE;
	if (end == s || (*end && strcmp(end, "\n")))
		return -EINVAL;
	*out = value;
	return 0;
}
static struct device_link *device_link_add(struct device *consumer,
					   struct device *supplier, unsigned int flags)
{
	if (fail_link)
		return NULL;
	observed_link = (struct device_link){flags, consumer, supplier};
	return &observed_link;
}
static int platform_driver_register(struct platform_driver *p)
{
	assert(p->probe && p->remove && !strcmp(p->driver.name, "xiaomi-touch"));
	return 0;
}
static void platform_driver_unregister(struct platform_driver *p) { (void)p; }
