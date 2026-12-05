/*
 * Single-producer/single-consumer ring. The reader never waits for data.
 * Payload publication and slot reuse require release/acquire index ordering.
 * Callers must serialize writers and quiesce both sides before reset/free.
 * Empty: wr_index == rd_index; capacity: BUFFER_SIZE - 1.
 */
#define DEBUG
#include <linux/errno.h>
#include "ringbuffer.h"

#define MIN(x, y) ((x) < (y) ? (x) : (y))

#define BUFFER_SIZE (1024 * 8 + 1)

struct rb {
	char *gbuffer;
	atomic_t wr_index;
	atomic_t rd_index;
	atomic_t eof;
	atomic_t exit;
	wait_queue_head_t wait_q;
};

struct rb *grb;

static int32_t get_free_size(int32_t tail, int32_t head)
{
	if (head == tail)
		return BUFFER_SIZE - 1;
	else if (head < tail)
		return (head + BUFFER_SIZE - 1 - tail);
	else
		return(head - tail - 1);
}

int write_rb(const char *data, int32_t size)
{
	int32_t tail;
	int32_t part;
	int32_t ret;

	if (size < 0)
		return -EINVAL;
	if (size > BUFFER_SIZE - 1)
		return -EMSGSIZE;
	if (!size)
		return 0;

	tail = atomic_read(&grb->wr_index);
	/* Acquire pairs with the consumer's release before reusing its slots. */
	ret = wait_event_interruptible(grb->wait_q,
		atomic_read(&grb->exit) ||
		get_free_size(tail, atomic_read_acquire(&grb->rd_index)) >= size);
	if (ret)
		return ret;
	if (atomic_read(&grb->exit) == 1) {
		pr_debug("exit write_rb");
		return -EPERM;
	}

	part =  BUFFER_SIZE - tail;
	if (part < size) {
		memcpy(grb->gbuffer + tail, data, part);
		memcpy(grb->gbuffer, data + part, size - part);
		tail = size - part;
	} else {
		memcpy(grb->gbuffer + tail, data, size);
		tail += size;
		if (tail >= BUFFER_SIZE)
		tail = tail % BUFFER_SIZE;
	}
	/* Make the copied payload visible before publishing the new tail. */
	atomic_set_release(&grb->wr_index, tail);
	return size;
}

int read_rb(char *data, int32_t size)
{
	int32_t tail;
	int32_t head;
	int32_t filled_size;
	void *buf;
	int32_t read_bytes, part;

	if (size <= 0)
		return 0;
	buf = data;

	pr_debug("read_rb data:%p, size %d", data, (int)size);

	/* Acquire the producer's payload publication before copying any bytes. */
	tail = atomic_read_acquire(&grb->wr_index);
	head = atomic_read(&grb->rd_index);
	filled_size = BUFFER_SIZE - 1 - get_free_size(tail, head);

	pr_debug("write index %d, read index %d, filled size %d", tail, head, filled_size);
	read_bytes = MIN (size, filled_size);
	if (size > filled_size)
		pr_debug("buffer underrun , req size %d, filled size %d", size, filled_size);
	part = BUFFER_SIZE - head;
	if (part < read_bytes) {
		memcpy(buf, grb->gbuffer + head, part);
		memcpy((char *)buf + part, grb->gbuffer, read_bytes - part);
		head = read_bytes - part;
	} else {
		memcpy(buf, grb->gbuffer + head, read_bytes);
		head += read_bytes;
		if (head >= BUFFER_SIZE)
			head = head % BUFFER_SIZE;
	}
	/* The producer may reuse these slots only after this copy completes. */
	atomic_set_release(&grb->rd_index, head);

	wake_up_interruptible(&grb->wait_q);

	return read_bytes;
}

int get_rb_free_size(void)
{
	int32_t tail = atomic_read_acquire(&grb->wr_index);
	int32_t head = atomic_read_acquire(&grb->rd_index);

	/* This snapshot is advisory when called outside the producer/consumer. */
	return get_free_size(tail, head);
}

int get_rb_avalible_size(void)
{
	return BUFFER_SIZE - 1 -  get_rb_free_size();
}

int get_rb_max_size(void)
{
	return BUFFER_SIZE - 1;
}

void rb_force_exit(void)
{
	pr_debug("rb force exit");
	atomic_set(&grb->exit, 1);
	wake_up_interruptible(&grb->wait_q);
}

void rb_end(void)
{
	atomic_set_release(&grb->eof, 1);
}

int rb_shoule_exit(void)
{
	return atomic_read_acquire(&grb->eof) || atomic_read(&grb->exit);
}

int create_rb(void)
{
	grb = kzalloc(sizeof(struct rb), GFP_KERNEL);
	if (!grb)
		return -ENOMEM;
	grb->gbuffer = kzalloc(BUFFER_SIZE, GFP_KERNEL);
	if (!grb->gbuffer) {
		kfree(grb);
		grb = NULL;
		return -ENOMEM;
	}

	rb_init();

	init_waitqueue_head(&grb->wait_q);

	return 0;
}

void rb_init(void)
{
	pr_debug("rb init");
	atomic_set(&grb->wr_index, 0);
	atomic_set(&grb->rd_index, 0);
	atomic_set(&grb->exit, 0);
	atomic_set(&grb->eof, 0);
}

int release_rb(void)
{
	if (grb  != NULL) {
		if (grb->gbuffer) {
			 kfree(grb->gbuffer);
			 grb->gbuffer = NULL;
		}
		kfree(grb);
		grb  = NULL;
	}
	return 0;
}
