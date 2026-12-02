/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef _NVT_EVERPAL_IO_H
#define _NVT_EVERPAL_IO_H

#include <linux/fs.h>

/* kernel_write() can complete only part of a diagnostic record. */
static inline int nvt_write_all(struct file *file, const char *data,
			      size_t count, loff_t *pos)
{
	while (count) {
		ssize_t written = kernel_write(file, data, count, pos);

		if (written < 0)
			return written;
		if (!written)
			return -EIO;
		data += written;
		count -= written;
	}
	return 0;
}

#endif
