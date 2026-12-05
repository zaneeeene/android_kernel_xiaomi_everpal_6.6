#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define EPROBE_DEFER 517
#define NVT_LOG(...) do {} while (0)
#define NVT_ERR(...) do {} while (0)
#define GPIOF_OUT_INIT_LOW 1
#define GPIOF_IN 2
struct device_node { int unused; } node;
struct device { struct device_node *of_node; } device = { &node };
struct nvt_ts_data { int reset_gpio, irq_gpio; bool pen_support, wgp_stylus; } state;
static struct nvt_ts_data *ts = &state;
static uint32_t SWRST_N8_ADDR, SPI_RD_FAST_ADDR;
static int irq_gpio = 0, reset_gpio = 1, reset_error, irq_error, address_error;
static bool owned[2];

static int of_get_named_gpio(struct device_node *np, const char *name, int index)
{
    assert(np == &node && index == 0);
    if (!strcmp(name, "novatek,irq-gpio")) return irq_gpio;
    assert(!strcmp(name, "novatek,reset-gpio")); return reset_gpio;
}
static bool of_property_read_bool(struct device_node *np, const char *name)
{
    assert(np == &node);
    return !strcmp(name, "novatek,pen-support");
}
static int of_property_read_u32(struct device_node *np, const char *name, uint32_t *value)
{
    assert(np == &node);
    if (!strcmp(name, "novatek,swrst-n8-addr")) {
        if (address_error) return address_error;
        *value = 0x12345; return 0;
    }
    assert(!strcmp(name, "novatek,spi-rd-fast-addr")); return -EINVAL;
}
static bool gpio_is_valid(int gpio) { return gpio >= 0 && gpio < 2; }
static int gpio_request_one(int gpio, unsigned long flags, const char *name)
{
    (void)name;
    assert(gpio_is_valid(gpio) && !owned[gpio]);
    assert(flags == (gpio ? GPIOF_OUT_INIT_LOW : GPIOF_IN));
    int error = gpio ? reset_error : irq_error;
    if (error) return error;
    owned[gpio] = true; return 0;
}
static void gpio_free(int gpio)
{
    assert(gpio_is_valid(gpio) && owned[gpio]); owned[gpio] = false;
}

/* DRIVER_FUNCTIONS */

int main(void)
{
    for (unsigned int i = 0; i < 3; i++) {
        int error = (int[]){-EPROBE_DEFER, -ENOENT, -EINVAL}[i];
        irq_gpio = error; assert(nvt_parse_dt(&device) == error); irq_gpio = 0;
#if NVT_TOUCH_SUPPORT_HW_RST
        reset_gpio = error; assert(nvt_parse_dt(&device) == error); reset_gpio = 1;
#endif
    }
    address_error = -EINVAL; assert(nvt_parse_dt(&device) == -EINVAL);
    address_error = 0; SPI_RD_FAST_ADDR = 42;
    assert(!nvt_parse_dt(&device));
    assert(state.irq_gpio == 0 && state.pen_support && !state.wgp_stylus);
    assert(SWRST_N8_ADDR == 0x12345 && SPI_RD_FAST_ADDR == 0);
#if NVT_TOUCH_SUPPORT_HW_RST
    reset_error = -EBUSY;
    assert(nvt_gpio_config(ts) == -EBUSY && !owned[0] && !owned[1]);
    reset_error = 0;
#endif
    irq_error = -EBUSY;
    assert(nvt_gpio_config(ts) == -EBUSY && !owned[0] && !owned[1]);
    irq_error = 0;
    assert(!nvt_gpio_config(ts) && owned[0]);
    assert(owned[1] == (bool)NVT_TOUCH_SUPPORT_HW_RST);
    nvt_gpio_deconfig(ts); assert(!owned[0] && !owned[1]);
    puts("PASS GPIO errors, GPIO zero, optional address and request ownership");
    return 0;
}
