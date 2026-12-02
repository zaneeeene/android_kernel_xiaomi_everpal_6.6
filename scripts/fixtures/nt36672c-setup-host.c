/* Synthetic clocks and host-only services; actual driver bodies are inserted. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define U16_MAX UINT16_MAX
#define U32_MAX UINT32_MAX
#define NSEC_PER_SEC 1000000000UL
#define SPI_DELAY_UNIT_NSECS 0
#define SPI_MODE_0 0
#define SPI_CONTROLLER_HALF_DUPLEX 1
#define EPROBE_DEFER 517
#define DIV_ROUND_UP_ULL(n, d) (((u64)(n) + (d) - 1) / (d))
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
struct device { struct device *parent; };
struct spi_delay { uint16_t value; uint8_t unit; };
struct compat { bool enhance_timing; };
struct mtk_spi { unsigned char *base; u32 spi_clk_hz; struct compat *dev_comp; };
struct spi_master { unsigned int flags; struct device dev; struct mtk_spi *data; };
struct spi_device {
    union { struct spi_master *master; struct spi_master *controller; };
    void *controller_data;
    u32 mode;
    u8 bits_per_word;
    struct spi_delay cs_setup, cs_hold, cs_inactive;
};
struct spi_transfer { u32 speed_hz; };
struct mtk_chip_config { u32 cs_setuptime, cs_holdtime, cs_idletime, tick_delay; };
struct clk { unsigned long rate; };
static struct clk clock_data;
static int clock_error, setup_error, clock_gets, clock_puts, setup_calls;
static struct device parent;
static unsigned char registers[256];
static struct compat compatibility;
static struct mtk_spi controller_data = { registers, 0, &compatibility };
static struct spi_master master = { .dev = { &parent }, .data = &controller_data };
static struct mtk_chip_config chip_data = { .tick_delay = 3 };
static struct spi_device spi = { .controller = &master, .controller_data = &chip_data };
static int (*set_timing)(struct spi_device *);

/* DRIVER_CONSTANTS */

static u64 div_u64(u64 n, u32 d) { return n / d; }
static struct mtk_spi *spi_master_get_devdata(struct spi_master *m) { return m->data; }
static u32 readl(const void *address) { u32 v; memcpy(&v, address, sizeof(v)); return v; }
static void writel(u32 value, void *address) { memcpy(address, &value, sizeof(value)); }
static int spi_delay_to_ns(struct spi_delay *delay, void *transfer)
{
    (void)transfer;
    assert(delay->unit == SPI_DELAY_UNIT_NSECS); return delay->value;
}
static struct clk *clk_get(struct device *device, const char *name)
{
    assert(device == &parent && !strcmp(name, "spi-clk")); clock_gets++;
    return clock_error ? ERR_PTR(clock_error) : &clock_data;
}
static unsigned long clk_get_rate(struct clk *c) { assert(c == &clock_data); return c->rate; }
static void clk_put(struct clk *c) { assert(c == &clock_data); clock_puts++; }
static int spi_setup(struct spi_device *s)
{
    setup_calls++;
    assert(s->controller_data == &chip_data && chip_data.tick_delay == 3);
    assert(!chip_data.cs_setuptime && !chip_data.cs_holdtime && !chip_data.cs_idletime);
    assert(s->mode == SPI_MODE_0 && s->bits_per_word == 8);
    return setup_error ? setup_error : set_timing(s);
}

/* DRIVER_FUNCTIONS */

static void check_counts(u32 setup, u32 hold, u32 idle)
{
    u32 value = readl(registers + SPI_CFG0_REG);
    unsigned int mask = compatibility.enhance_timing ? 0xffff : 0xff;
    unsigned int setup_shift = compatibility.enhance_timing ? SPI_ADJUST_CFG0_CS_SETUP_OFFSET : SPI_CFG0_CS_SETUP_OFFSET;
    unsigned int hold_shift = compatibility.enhance_timing ? SPI_ADJUST_CFG0_CS_HOLD_OFFSET : SPI_CFG0_CS_HOLD_OFFSET;
    assert(((value >> setup_shift) & mask) + 1 == setup);
    assert(((value >> hold_shift) & mask) + 1 == hold);
    assert(((readl(registers + SPI_CFG1_REG) >> SPI_CFG1_CS_IDLE_OFFSET) & 0xff) + 1 == idle);
}
static void reset(void)
{
    memset(registers, 0, sizeof(registers));
    clock_error = setup_error = clock_gets = clock_puts = setup_calls = 0;
    master.flags = 0; master.dev.parent = &parent; clock_data.rate = 100000000;
    spi.mode = 3; spi.bits_per_word = 16;
    spi.cs_setup = (struct spi_delay){7, 0}; spi.cs_hold = (struct spi_delay){8, 0};
    spi.cs_inactive = (struct spi_delay){9, 0};
    chip_data.cs_setuptime = chip_data.cs_holdtime = chip_data.cs_idletime = 0;
}
static void check_unchanged(void)
{
    assert(spi.mode == 3 && spi.bits_per_word == 16);
    assert(spi.cs_setup.value == 7 && spi.cs_hold.value == 8 && spi.cs_inactive.value == 9);
    assert(spi.controller_data == &chip_data && chip_data.tick_delay == 3);
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "timing")) {
        const unsigned long rates[] = {26000000, 100000000, 104000000, 109200000};
        for (unsigned int enhanced = 0; enhanced < 2; enhanced++)
            for (size_t i = 0; i < sizeof(rates) / sizeof(rates[0]); i++)
                for (unsigned int implementation = 0; implementation < 2; implementation++) {
                    reset(); compatibility.enhance_timing = enhanced;
                    clock_data.rate = rates[i]; controller_data.spi_clk_hz = rates[i];
                    struct spi_transfer transfer = { .speed_hz = 1000000 };
                    chip_data.cs_setuptime = 30; chip_data.cs_holdtime = 25; chip_data.cs_idletime = 5;
                    stock_mtk_spi_prepare_transfer(&master, &transfer, &spi);
                    check_counts(30, 25, 5);
                    chip_data.cs_setuptime = chip_data.cs_holdtime = chip_data.cs_idletime = 0;
                    memset(registers, 0, sizeof(registers));
                    set_timing = implementation ? bsp_mtk_spi_set_hw_cs_timing : ack_mtk_spi_set_hw_cs_timing;
                    assert(nvt_setup_spi(&spi) == 0);
                    assert(clock_gets == 1 && clock_puts == 1 && setup_calls == 1);
                    check_counts(30, 25, 5);
                    assert((u64)spi.cs_setup.value * rates[i] >= 30ULL * NSEC_PER_SEC);
                    assert((u64)spi.cs_hold.value * rates[i] >= 25ULL * NSEC_PER_SEC);
                    assert((u64)spi.cs_inactive.value * rates[i] >= 5ULL * NSEC_PER_SEC);
                }
        puts("16 actual-source timing/ownership cases passed");
    } else {
        assert(!strcmp(argv[1], "faults"));
        reset(); master.flags = SPI_CONTROLLER_HALF_DUPLEX;
        assert(nvt_setup_spi(&spi) == -EIO && !clock_gets); check_unchanged();
        reset(); master.dev.parent = NULL;
        assert(nvt_setup_spi(&spi) == -ENODEV && !clock_gets); check_unchanged();
        reset(); clock_error = -EPROBE_DEFER;
        assert(nvt_setup_spi(&spi) == -EPROBE_DEFER && clock_gets == 1 && !clock_puts); check_unchanged();
        const unsigned long bad_rates[] = {0, 1, 4000000000UL, 4294967296UL};
        for (size_t i = 0; i < sizeof(bad_rates) / sizeof(bad_rates[0]); i++) {
            reset(); clock_data.rate = bad_rates[i];
            assert(nvt_setup_spi(&spi) < 0 && clock_gets == 1 && clock_puts == 1 && !setup_calls);
            check_unchanged();
        }
        reset(); setup_error = -EIO;
        assert(nvt_setup_spi(&spi) == -EIO && clock_gets == 1 && clock_puts == 1 && setup_calls == 1);
        check_unchanged();
        puts("clock/capability/quantization/setup faults passed");
    }
    return 0;
}
