/* Host-only proc registration model; production code uses kernel procfs. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#define GFP_KERNEL 0
#define S_IRUGO 0444
#define KERN_ERR ""
#define NVT_LOG(...) ((void)0)
#define NVT_ERR(...) ((void)0)
#define printk(...) ((void)0)

struct proc_ops { int unused; };
struct proc_dir_entry {
	const char *name;
	struct proc_dir_entry *parent;
	bool live, manufacturing;
};
struct nvt_ts_data { bool pen_support; } instance;
static struct nvt_ts_data *ts = &instance;
static struct proc_dir_entry entries[64];
static unsigned int entry_count, create_calls, create_fail;
static unsigned int alloc_calls, alloc_fail, allocations, expected_allocations;
static bool manufacturing;

static unsigned int live_count(void)
{
	unsigned int count = 0;
	for (unsigned int i = 0; i < entry_count; i++)
		count += entries[i].live;
	return count;
}
static void *kzalloc(size_t count, int flags)
{
	(void)flags;
	assert(live_count() == 0); /* Never allocate shared buffers after publication. */
	if (++alloc_calls == alloc_fail)
		return NULL;
	void *p = calloc(1, count);
	assert(p);
	allocations++;
	return p;
}
static void kfree(void *p)
{
	assert(live_count() == 0); /* proc_remove must drain every entry first. */
	if (p) {
		assert(allocations > 0);
		allocations--;
		free(p);
	}
}
static struct proc_dir_entry *proc_create(const char *name, unsigned int mode,
		struct proc_dir_entry *parent, const struct proc_ops *ops)
{
	(void)mode;
	(void)ops;
	if (manufacturing)
		assert(allocations == expected_allocations);
	if (++create_calls == create_fail)
		return NULL;
	assert(entry_count < 64 && (!parent || parent->live));
	for (unsigned int i = 0; i < entry_count; i++)
		assert(!entries[i].live || entries[i].parent != parent ||
		       strcmp(entries[i].name, name));
	struct proc_dir_entry *p = &entries[entry_count++];
	*p = (struct proc_dir_entry){name, parent, true, manufacturing};
	return p;
}
static struct proc_dir_entry *proc_mkdir(const char *name, struct proc_dir_entry *parent)
{
	return proc_create(name, 0555, parent, NULL);
}
static void proc_remove(struct proc_dir_entry *entry)
{
	if (!entry)
		return;
	assert(entry->live);
	if (entry->manufacturing)
		assert(allocations == expected_allocations); /* callbacks can still read. */
	for (unsigned int i = 0; i < entry_count; i++)
		if (entries[i].live && entries[i].parent == entry)
			proc_remove(&entries[i]);
	entry->live = false;
}
static void remove_proc_entry(const char *name, struct proc_dir_entry *parent)
{
	for (unsigned int i = 0; i < entry_count; i++)
		if (entries[i].live && entries[i].parent == parent && !strcmp(entries[i].name, name)) {
			proc_remove(&entries[i]);
			return;
		}
	assert(!"removing an unowned proc name");
}

/* DRIVER_DECLARATIONS */
/* DRIVER_FUNCTIONS */

static void cleared(void)
{
	assert(live_count() == 0 && allocations == 0);
	/* DRIVER_CLEARED_ASSERTIONS */
	entry_count = create_calls = alloc_calls = 0;
}

int main(int argc, char **argv)
{
	assert(argc == 3);
	ts->pen_support = atoi(argv[2]);
	expected_allocations = ts->pen_support ? 37 : 13;
	if (!strcmp(argv[1], "ext-success")) {
		for (unsigned int repeat = 0; repeat < 2; repeat++) {
			assert(nvt_extra_proc_init() == 0);
			assert(live_count() == (ts->pen_support ? 10 : 9));
			nvt_extra_proc_deinit();
			nvt_extra_proc_deinit();
			cleared();
		}
	} else if (!strcmp(argv[1], "ext-failures")) {
		for (unsigned int failure = 1; failure <= (ts->pen_support ? 10U : 9U); failure++) {
			create_fail = failure;
			assert(nvt_extra_proc_init() == -ENOMEM);
			cleared();
		}
	} else {
		manufacturing = true;
		if (!strcmp(argv[1], "mp-success")) {
			for (unsigned int repeat = 0; repeat < 2; repeat++) {
				assert(nvt_mp_proc_init() == 0);
				assert(live_count() == 6 && allocations == expected_allocations);
				nvt_mp_proc_deinit();
				nvt_mp_proc_deinit();
				cleared();
			}
		} else if (!strcmp(argv[1], "mp-allocation-failures")) {
			for (unsigned int failure = 1; failure <= expected_allocations; failure++) {
				alloc_fail = failure;
				assert(nvt_mp_proc_init() == -ENOMEM);
				assert(create_calls == 0);
				cleared();
			}
		} else if (!strcmp(argv[1], "mp-proc-failures")) {
			for (unsigned int failure = 1; failure <= 6; failure++) {
				create_fail = failure;
				assert(nvt_mp_proc_init() == -ENOMEM);
				cleared();
			}
		} else {
			assert(!"unknown case");
		}
	}
	printf("PASS %s pen=%d\n", argv[1], ts->pen_support);
	return 0;
}
