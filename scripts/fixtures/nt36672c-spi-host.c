/* Host-only SPI service mocks. No part of this fixture is a kernel driver. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* DRIVER_CONSTANTS */

#define unlikely(value) (value)
#define NVT_ERR(...) ((void)0)
struct spi_device { int unused; };
struct mutex { int locked; };
struct spi_transfer { unsigned int len; const void *tx_buf; void *rx_buf; };
struct spi_message { struct spi_transfer *transfer; unsigned int actual_length; };
struct nvt_ts_data { uint8_t *xbuf, *rbuf; struct mutex xbuf_lock; };
static uint8_t transmit[NVT_XBUF_LEN + 32], receive[NVT_READ_LEN + 32];
static struct nvt_ts_data device = { .xbuf = transmit + 16, .rbuf = receive + 16 };
static struct nvt_ts_data *ts = &device;
static struct spi_device client;
static int calls, fail_count;
static bool short_transfer;

static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = 1; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = 0; }
static void spi_message_init(struct spi_message *m) { memset(m, 0, sizeof(*m)); }
static void spi_message_add_tail(struct spi_transfer *t, struct spi_message *m)
{
	m->transfer = t;
}
static int spi_sync(struct spi_device *c, struct spi_message *m)
{
	struct spi_transfer *t = m->transfer;
	assert(c == &client && t && t->tx_buf == ts->xbuf && t->len > 0);
	assert(t->len <= NVT_XBUF_LEN);
	if (t->rx_buf) {
		assert(t->rx_buf == ts->rbuf && t->len <= NVT_READ_LEN);
		assert(ts->xbuf[t->len - 1] == 0);
	} else {
		assert(t->len <= NVT_XBUF_LEN - DUMMY_BYTES);
	}
	calls++;
	if (calls <= fail_count)
		return -EAGAIN;
	m->actual_length = t->len - (short_transfer ? 1 : 0);
	if (t->rx_buf)
		for (unsigned int i = 0; i < m->actual_length; i++)
			ts->rbuf[i] = (uint8_t)(i ^ 0x5a);
	return 0;
}

/* DRIVER_FUNCTIONS */

static void check_guards(void)
{
	for (int i = 0; i < 16; i++) {
		assert(transmit[i] == 0xa5 && transmit[NVT_XBUF_LEN + 16 + i] == 0xa5);
		assert(receive[i] == 0xa5 && receive[NVT_READ_LEN + 16 + i] == 0xa5);
	}
	assert(!ts->xbuf_lock.locked);
}
static void reset(void)
{
	memset(transmit, 0xa5, sizeof(transmit));
	memset(receive, 0xa5, sizeof(receive));
	calls = 0;
	fail_count = 0;
	short_transfer = false;
}
static void test_valid_sizes(void)
{
	uint8_t *data = malloc(NVT_XBUF_LEN + 16);
	assert(data);
	for (int read = 0; read < 2; read++) {
		for (int maximum = 0; maximum < 2; maximum++) {
			unsigned int len = maximum ?
				(read ? NVT_READ_LEN - DUMMY_BYTES : NVT_XBUF_LEN - DUMMY_BYTES) : 1;
			reset();
			memset(data, 0x3c, NVT_XBUF_LEN + 16);
			data[0] = 0xbc;
			assert((read ? CTP_SPI_READ(&client, data, len) :
				CTP_SPI_WRITE(&client, data, len)) == 0);
			assert(calls == 1 && data[0] == (read ? 0x3c : 0xbc));
			for (unsigned int i = 1; i < len; i++)
				assert(data[i] == (read ? (uint8_t)((i + 1) ^ 0x5a) : 0x3c));
			for (int i = 0; i < 16; i++)
				assert(data[len + i] == 0x3c);
			check_guards();
		}
	}
	free(data);
}
static void test_rejection(const char *name)
{
	uint8_t *data = malloc(NVT_XBUF_LEN + 16);
	assert(data);
	memset(data, 0xbc, NVT_XBUF_LEN + 16);
	int ret = 0, expected = -EINVAL;
	if (!strcmp(name, "zero")) {
		assert(CTP_SPI_WRITE(&client, data, 0) == -EINVAL);
		ret = CTP_SPI_READ(&client, data, 0);
	} else if (!strcmp(name, "read-overflow")) {
		ret = CTP_SPI_READ(&client, data, NVT_READ_LEN);
		expected = -EMSGSIZE;
	} else if (!strcmp(name, "write-overflow")) {
		ret = CTP_SPI_WRITE(&client, data, NVT_XBUF_LEN);
		expected = -EMSGSIZE;
	} else if (!strcmp(name, "null-input")) {
		assert(CTP_SPI_WRITE(&client, NULL, 1) == -EINVAL);
		assert(CTP_SPI_READ(NULL, data, 1) == -EINVAL);
		assert(CTP_SPI_WRITE(NULL, data, 1) == -EINVAL);
		ret = CTP_SPI_READ(&client, NULL, 1);
	} else abort();
	assert(ret == expected && !calls && data[0] == 0xbc);
	check_guards();
	free(data);
}
static void test_retry_and_failure(void)
{
	uint8_t data[16];
	for (int read = 0; read < 2; read++) {
		for (int failure = 0; failure < 2; failure++) {
			reset();
			memset(data, 0xbc, sizeof(data));
			fail_count = failure ? 5 : 2;
			int ret = read ? CTP_SPI_READ(&client, data, sizeof(data)) :
				CTP_SPI_WRITE(&client, data, sizeof(data));
			assert(ret == (failure ? -EIO : 0));
			assert(calls == (failure ? 5 : 3));
			if (failure)
				for (int i = 1; i < 16; i++) assert(data[i] == 0xbc);
			check_guards();
		}
	}
}
static void test_short_transfer(bool read)
{
	uint8_t data[16];
	memset(data, 0xbc, sizeof(data));
	short_transfer = true;
	int ret = read ? CTP_SPI_READ(&client, data, sizeof(data)) :
		CTP_SPI_WRITE(&client, data, sizeof(data));
	assert(ret == -EIO && calls == 5);
	for (int i = 1; i < 16; i++) assert(data[i] == 0xbc);
	check_guards();
}
int main(int argc, char **argv)
{
	assert(argc == 2);
	reset();
	if (!strcmp(argv[1], "valid-sizes")) test_valid_sizes();
	else if (!strcmp(argv[1], "retry-and-failure")) test_retry_and_failure();
	else if (!strcmp(argv[1], "short-read")) test_short_transfer(true);
	else if (!strcmp(argv[1], "short-write")) test_short_transfer(false);
	else test_rejection(argv[1]);
	printf("PASS %s\n", argv[1]);
	return 0;
}
