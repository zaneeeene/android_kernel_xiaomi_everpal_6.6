/* Host-only services for the actual diagnostic file functions. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef int64_t loff_t;
#define GFP_KERNEL 0
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define NVT_LOG(...) ((void)0)
#define NVT_ERR(...) ((void)0)
#define printk(...) ((void)0)
#define nvt_print_data_log_in_one_line(data, count) ((void)0)
#define NVT_DUMP_PARTITION_PATH "/data/local/tmp"
/* DRIVER_CONSTANTS */

struct file { size_t size; unsigned char data[1024 * 1024]; };
static struct file output;
static int allocation_fail, allocations, open_error, close_error, opens, closes;
static size_t max_write = SIZE_MAX, fail_after = SIZE_MAX, written_total;
static int write_error = -ENOSPC, page_error, spi_error, spi_reads;
static unsigned int Key_Channel = TOUCH_KEY_NUM;

static void *kmalloc(size_t count, int flags)
{
	(void)flags;
	if (allocation_fail)
		return NULL;
	void *p = malloc(count);
	assert(p);
	allocations++;
	return p;
}
static void *kzalloc(size_t count, int flags)
{
	void *p = kmalloc(count, flags);
	if (p)
		memset(p, 0, count);
	return p;
}
static void kfree(void *p)
{
	if (p) {
		allocations--;
		free(p);
	}
}
static int scnprintf(char *buffer, size_t count, const char *format, ...)
{
	va_list args;
	va_start(args, format);
	int length = vsnprintf(buffer, count, format, args);
	va_end(args);
	return length < (int)count ? length : (int)count - 1;
}
static struct file *filp_open(const char *path, int flags, int mode)
{
	assert(path && mode == 0644);
	opens++;
	if (open_error)
		return (struct file *)(intptr_t)open_error;
	if (flags & O_TRUNC)
		output.size = 0;
	return &output;
}
static int filp_close(struct file *file, void *owner)
{
	assert(file == &output && !owner);
	closes++;
	return close_error;
}
static ssize_t kernel_write(struct file *file, const char *data, size_t count, loff_t *pos)
{
	assert(file == &output && *pos >= 0);
	if (written_total >= fail_after)
		return write_error;
	if (count > max_write)
		count = max_write;
	if (count > fail_after - written_total)
		count = fail_after - written_total;
	assert((size_t)*pos + count <= sizeof(output.data));
	memcpy(output.data + *pos, data, count);
	*pos += count;
	if ((size_t)*pos > output.size)
		output.size = *pos;
	written_total += count;
	return count;
}

struct nvt_ts_data { void *client; } instance;
static struct nvt_ts_data *ts = &instance;
static int nvt_set_page(uint32_t address) { (void)address; return page_error; }
static int CTP_SPI_READ(void *client, uint8_t *data, uint16_t count)
{
	(void)client;
	spi_reads++;
	if (spi_error)
		return spi_error;
	for (uint16_t i = 1; i < count; i++)
		data[i] = (uint8_t)(i - 1);
	return 0;
}

#ifdef ORIGINAL
typedef int mm_segment_t;
#define KERNEL_DS 0
#define __user
static int get_fs(void) { return 0; }
static void set_fs(int value) { (void)value; }
#define vfs_write kernel_write
#endif

/* DRIVER_FUNCTIONS */

static int save_csv(int32_t *data, uint8_t x, uint8_t y, loff_t *offset)
{
#ifdef ORIGINAL
	return nvt_save_rawdata_to_csv(data, x, y, "test.csv", (uint32_t)*offset);
#else
	return nvt_save_rawdata_to_csv(data, x, y, "test.csv", offset);
#endif
}

static void csv_case(const char *name)
{
	int32_t data[6 + TOUCH_KEY_NUM] = {1, -2, 32767, 0, 99999, -9999};
	loff_t pos = 0;
	if (!strcmp(name, "format") || !strcmp(name, "short-write")) {
		const char *expected = "    1,    -2, 32767, \r\n    0, 99999, -9999, \r\n";
		if (!strcmp(name, "short-write"))
			max_write = 3;
		assert(save_csv(data, 3, 2, &pos) == 0);
		assert(!memcmp(output.data, expected, strlen(expected)));
		size_t length = strlen(expected);
#if TOUCH_KEY_NUM > 0
		const char *keys = "    0,     0,     0, \r\n";
		assert(!memcmp(output.data + length, keys, strlen(keys)));
		length += strlen(keys);
#endif
		assert(output.size == length);
#ifndef ORIGINAL
		assert(pos == (loff_t)length);
#endif
	} else if (!strcmp(name, "range-append")) {
		data[0] = INT32_MIN;
		data[1] = INT32_MAX;
		data[2] = -32768;
		const char *expected = "-2147483648, 2147483647, -32768, \r\n";
		assert(save_csv(data, 3, 1, &pos) == 0);
		assert(!memcmp(output.data, expected, strlen(expected)));
		loff_t first = pos;
		assert(save_csv(data, 3, 1, &pos) == 0);
		assert(pos == 2 * first);
		assert(!memcmp(output.data, output.data + first, first));
	} else if (!strcmp(name, "large-matrix")) {
		size_t count = 255 * 255 + TOUCH_KEY_NUM;
		int32_t *large = calloc(count, sizeof(*large));
		assert(large);
		assert(save_csv(large, 255, 255, &pos) == 0);
		assert(output.size == 255 * (255 * 7 + 2)
#if TOUCH_KEY_NUM > 0
			+ TOUCH_KEY_NUM * 7 + 2
#endif
		);
		free(large);
	} else if (!strcmp(name, "write-errors")) {
		fail_after = 4;
		assert(save_csv(data, 3, 2, &pos) == -ENOSPC);
		assert(pos == 0 && closes == 1 && allocations == 0);
		fail_after = 0;
		write_error = 0;
		assert(save_csv(data, 3, 2, &pos) == -EIO);
		assert(pos == 0 && closes == 2 && allocations == 0);
	} else if (!strcmp(name, "resource-errors")) {
		allocation_fail = 1;
		assert(save_csv(data, 3, 2, &pos) == -ENOMEM && opens == 0);
		allocation_fail = 0;
		open_error = -EACCES;
		assert(save_csv(data, 3, 2, &pos) == -EACCES && closes == 0);
		assert(allocations == 0);
		open_error = 0;
		close_error = -EIO;
		assert(save_csv(data, 3, 2, &pos) == -EIO && pos == 0);
		assert(closes == 1 && allocations == 0);
	} else if (!strcmp(name, "invalid")) {
		assert(save_csv(data, 0, 2, &pos) == -EINVAL);
		assert(save_csv(data, 3, 0, &pos) == -EINVAL);
		assert(save_csv(NULL, 3, 2, &pos) == -EINVAL);
		assert(save_csv(data, 3, 2, NULL) == -EINVAL);
		pos = -1;
		assert(save_csv(data, 3, 2, &pos) == -EINVAL);
#if TOUCH_KEY_NUM > 0
		pos = 0;
		Key_Channel = TOUCH_KEY_NUM + 1;
		assert(save_csv(data, 3, 2, &pos) == -EINVAL);
#endif
		assert(opens == 0 && allocations == 0);
	} else if (!strcmp(name, "truncate")) {
		memset(output.data, 'x', 1000);
		output.size = 1000;
		assert(save_csv(data, 3, 2, &pos) == 0);
		assert(output.size == (size_t)pos && output.size < 1000);
	} else {
		assert(!"unknown CSV case");
	}
}

#ifndef ORIGINAL
static void dump_case(const char *name)
{
	if (!strcmp(name, "dump")) {
		max_write = 3;
		assert(nvt_read_ram_and_save_file(0x100, 100, "ILM") == 0);
		assert(output.size == 100 && file_offset == 100);
		for (size_t i = 0; i < 100; i++)
			assert(output.data[i] == (uint8_t)i);
		assert(nvt_read_ram_and_save_file(0x164, 10, "ILM") == 0);
		assert(output.size == 110 && file_offset == 110);
	} else if (!strcmp(name, "dump-errors")) {
		page_error = -ETIMEDOUT;
		assert(nvt_read_ram_and_save_file(0, 10, "ILM") == -ETIMEDOUT);
		assert(spi_reads == 0 && opens == 0);
		page_error = 0;
		spi_error = -EIO;
		assert(nvt_read_ram_and_save_file(0, 10, "ILM") == -EIO);
		assert(opens == 0);
		spi_error = 0;
		open_error = -EROFS;
		assert(nvt_read_ram_and_save_file(0, 10, "ILM") == -EROFS);
		open_error = 0;
		fail_after = 0;
		write_error = 0;
		assert(nvt_read_ram_and_save_file(0, 10, "ILM") == -EIO);
		assert(file_offset == 0 && allocations == 0 && closes == 1);
	} else if (!strcmp(name, "dump-bounds")) {
		assert(nvt_read_ram_and_save_file(0, 0, "ILM") == -EINVAL);
		assert(nvt_read_ram_and_save_file(0, NVT_READ_LEN - 1, "ILM") == -EINVAL);
		assert(nvt_read_ram_and_save_file(0, 10, NULL) == -EINVAL);
		char long_name[300];
		memset(long_name, 'x', sizeof(long_name) - 1);
		long_name[sizeof(long_name) - 1] = 0;
		assert(nvt_read_ram_and_save_file(0, 10, long_name) == -ENAMETOOLONG);
		assert(opens == 0 && spi_reads == 0 && allocations == 0);
		assert(nvt_read_ram_and_save_file(0, NVT_READ_LEN - 2, "ILM") == 0);
	} else {
		assert(!"unknown dump case");
	}
}
#endif

int main(int argc, char **argv)
{
	assert(argc == 2);
#ifndef ORIGINAL
	if (!strncmp(argv[1], "dump", 4))
		dump_case(argv[1]);
	else
#endif
		csv_case(argv[1]);
	assert(allocations == 0);
	printf("PASS %s\n", argv[1]);
	return 0;
}
