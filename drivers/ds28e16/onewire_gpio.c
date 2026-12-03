/*
 * Copyright (c) 2016  xiaomi Inc.
 */
#define pr_fmt(fmt)	"[Onewire] %s: " fmt, __func__

#include <linux/slab.h>
#include <linux/module.h>
#include <linux/err.h>
#include <linux/gpio.h>
#include <linux/kernel.h>
#include <linux/platform_device.h>
#include <linux/of_gpio.h>
#include <linux/kdev_t.h>
#include <linux/fs.h>
#include <linux/delay.h>
#include <linux/of.h>
#include <linux/property.h>
#include <linux/io.h>
#include <linux/init.h>
#include <linux/gpio/driver.h>
#include <linux/gpio/consumer.h>
#include <linux/list.h>
#include <linux/device.h>
#include <linux/pinctrl/consumer.h>
#include <linux/spinlock.h>
#include <linux/mutex.h>

#define ow_info	pr_info
#define ow_dbg	pr_debug
#define ow_err	pr_err
#define ow_log	pr_err
/*
#define DRV_STRENGTH_16MA		(0x7 << 6)
#define DRV_STRENGTH_4MA		(0x1 << 6)
#define GPIO_OUTPUT				(0x1 << 9)
#define GPIO_INPUT				(0x0 << 9)
#define GPIO_PULL_UP			0x3
#define OUTPUT_HIGH				(0x1 << 1)
#define OUTPUT_LOW				0x1
*/

#define ONE_WIRE_GPIO_ADDR		0x200000
#define ONE_WIRE_GPIO_OFFSET		21
#define ONE_WIRE_CONFIG_OUT(data)	writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dir_set_addr)
#define ONE_WIRE_CONFIG_IN(data)	writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dir_clr_addr)
#define ONE_WIRE_OUT_HIGH(data)	writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dout_set_addr)
#define ONE_WIRE_OUT_LOW(data)	writel_relaxed(ONE_WIRE_GPIO_ADDR, (data)->gpio_dout_clr_addr)

struct onewire_gpio_data {
	struct platform_device *pdev;
	struct device *dev;

	int ow_gpio;

	struct gpio_desc *ow_gpio_desc;

	void __iomem *gpio_dir_addr;
	void __iomem *gpio_dir_set_addr;
	void __iomem *gpio_dir_clr_addr;
	void __iomem *gpio_dout_addr;
	void __iomem *gpio_dout_set_addr;
	void __iomem *gpio_dout_clr_addr;
	void __iomem *gpio_din_addr;

	raw_spinlock_t lock;

	struct pinctrl *ow_gpio_pinctrl;
	struct pinctrl_state *pinctrl_state_active;
	struct pinctrl_state *pinctrl_state_sleep;

	int version;

	int gpio_num;

	unsigned int onewire_gpio_dir_addr;
	unsigned int onewire_gpio_dir_set_addr;
	unsigned int onewire_gpio_dir_clr_addr;
	unsigned int onewire_gpio_dout_addr;
	unsigned int onewire_gpio_dout_set_addr;
	unsigned int onewire_gpio_dout_clr_addr;
	unsigned int onewire_gpio_din_addr;
};

static struct class *onewire_class;
static int onewire_major;

static int onewire_gpio_detected;
static struct onewire_gpio_data *g_onewire_data;
static DEFINE_MUTEX(onewire_api_lock);
static bool onewire_probe_claimed;

void Delay_us(unsigned int T)
{
	udelay(T);
}
EXPORT_SYMBOL(Delay_us);

void Delay_ns(unsigned int T)
{
	ndelay(T);
}
EXPORT_SYMBOL(Delay_ns);

static unsigned char onewire_reset_locked(struct onewire_gpio_data *data)
{
	unsigned char presence = 0xFF;
	unsigned long flags;

	raw_spin_lock_irqsave(&data->lock, flags);

	ONE_WIRE_CONFIG_OUT(data);
	ONE_WIRE_OUT_LOW(data);
	Delay_us(50);// 48
	ONE_WIRE_OUT_HIGH(data);
	ONE_WIRE_CONFIG_IN(data);
	Delay_us(7);
	presence = (unsigned char)((readl_relaxed(data->gpio_din_addr) \
			 & ONE_WIRE_GPIO_ADDR) >> ONE_WIRE_GPIO_OFFSET); // Read
	Delay_us(50);

	raw_spin_unlock_irqrestore(&data->lock, flags);
	return presence;
}

unsigned char ow_reset(void)
{
	struct onewire_gpio_data *data;
	unsigned char presence = 0xff;

	mutex_lock(&onewire_api_lock);
	data = g_onewire_data;
	if (data)
		presence = onewire_reset_locked(data);
	mutex_unlock(&onewire_api_lock);
	return presence;
}
EXPORT_SYMBOL(ow_reset);

static unsigned char onewire_read_bit_locked(struct onewire_gpio_data *data)
{
	unsigned int vamm;

	ONE_WIRE_CONFIG_OUT(data);
	ONE_WIRE_OUT_LOW(data);
	Delay_us(1);////
	ONE_WIRE_CONFIG_IN(data);
	Delay_ns(500);//
	vamm = readl_relaxed(data->gpio_din_addr); // Read
	Delay_us(5);
	ONE_WIRE_OUT_HIGH(data);
	ONE_WIRE_CONFIG_OUT(data);
	Delay_us(6);
	return((unsigned char)((vamm & ONE_WIRE_GPIO_ADDR) >> ONE_WIRE_GPIO_OFFSET));
}

unsigned char read_bit(void)
{
	struct onewire_gpio_data *data;
	unsigned long flags;
	unsigned char bit = 0xff;

	mutex_lock(&onewire_api_lock);
	data = g_onewire_data;
	if (data) {
		raw_spin_lock_irqsave(&data->lock, flags);
		bit = onewire_read_bit_locked(data);
		raw_spin_unlock_irqrestore(&data->lock, flags);
	}
	mutex_unlock(&onewire_api_lock);
	return bit;
}

static void onewire_write_bit_locked(struct onewire_gpio_data *data, char bitval)
{
	ONE_WIRE_OUT_LOW(data);
	Delay_us(1);//
	if (bitval != 0)
		ONE_WIRE_OUT_HIGH(data);
	Delay_us(10);
	ONE_WIRE_OUT_HIGH(data);
	Delay_us(6);
}

void write_bit(char bitval)
{
	struct onewire_gpio_data *data;
	unsigned long flags;

	mutex_lock(&onewire_api_lock);
	data = g_onewire_data;
	if (data) {
		raw_spin_lock_irqsave(&data->lock, flags);
		onewire_write_bit_locked(data, bitval);
		raw_spin_unlock_irqrestore(&data->lock, flags);
	}
	mutex_unlock(&onewire_api_lock);
}

unsigned char read_byte(void)
{
	struct onewire_gpio_data *data;
	unsigned char i;
	unsigned char value = 0xff;
	unsigned long flags;

	mutex_lock(&onewire_api_lock);
	data = g_onewire_data;
	if (data) {
		value = 0;
		raw_spin_lock_irqsave(&data->lock, flags);
		for (i = 0; i < 8; i++) {
			if (onewire_read_bit_locked(data))
				value |= 0x01 << i;
		}
		raw_spin_unlock_irqrestore(&data->lock, flags);
	}
	mutex_unlock(&onewire_api_lock);
	return value;
}
EXPORT_SYMBOL(read_byte);

void write_byte(char val)
{
	struct onewire_gpio_data *data;
	unsigned char i;
	unsigned char temp;
	unsigned long flags;

	mutex_lock(&onewire_api_lock);
	data = g_onewire_data;
	if (data) {
		raw_spin_lock_irqsave(&data->lock, flags);
		ONE_WIRE_CONFIG_OUT(data);
		for (i = 0; i < 8; i++) {
			temp = val >> i;
			temp &= 0x01;
			onewire_write_bit_locked(data, temp);
		}
		raw_spin_unlock_irqrestore(&data->lock, flags);
	}
	mutex_unlock(&onewire_api_lock);
}
EXPORT_SYMBOL(write_byte);

int onewire_gpio_get_status(void)
{
	int detected;

	mutex_lock(&onewire_api_lock);
	detected = onewire_gpio_detected;
	mutex_unlock(&onewire_api_lock);
	return detected;
}
EXPORT_SYMBOL(onewire_gpio_get_status);

static int onewire_read_reg_addr(struct device *dev, const char *property,
				 u32 *address)
{
	int ret;

	ret = device_property_read_u32(dev, property, address);
	if (ret)
		return dev_err_probe(dev, ret, "missing or invalid %s\n", property);
	if (!*address || !IS_ALIGNED(*address, sizeof(u32)))
		return dev_err_probe(dev, -EINVAL, "invalid MMIO address in %s\n",
				     property);
	return 0;
}

// Parse the pinned stock DT contract; the seven scalar MMIO properties remain
// temporary compatibility inputs until the 6.6 board DTS declares resources.
static int onewire_gpio_parse_dt(struct device *dev,
				struct onewire_gpio_data *pdata)
{
	static const char * const address_properties[] = {
		"mi,onewire-gpio-dir-addr",
		"mi,onewire-gpio-dir-set-addr",
		"mi,onewire-gpio-dir-clr-addr",
		"mi,onewire-gpio-dout-addr",
		"mi,onewire-gpio-dout-set-addr",
		"mi,onewire-gpio-dout-clr-addr",
		"mi,onewire-gpio-din-addr",
	};
	static const u32 stock_mt6833_addresses[] = {
		0x10005010, 0x10005014, 0x10005018, 0x10005110,
		0x10005114, 0x10005118, 0x10005210,
	};
	u32 *addresses[] = {
		&pdata->onewire_gpio_dir_addr,
		&pdata->onewire_gpio_dir_set_addr,
		&pdata->onewire_gpio_dir_clr_addr,
		&pdata->onewire_gpio_dout_addr,
		&pdata->onewire_gpio_dout_set_addr,
		&pdata->onewire_gpio_dout_clr_addr,
		&pdata->onewire_gpio_din_addr,
	};
	int ret;
	size_t i;

	ret = device_property_read_u32(dev, "xiaomi,version", &pdata->version);
	if (ret && ret != -EINVAL)
		return dev_err_probe(dev, ret, "failed to read version\n");
	if (ret == -EINVAL)
		pdata->version = 0;

	pdata->ow_gpio = of_get_named_gpio_flags(dev->of_node,
						 "xiaomi,ow_gpio", 0, NULL);
	if (pdata->ow_gpio < 0)
		return dev_err_probe(dev, pdata->ow_gpio,
				     "failed to get one-wire GPIO\n");
	if (!gpio_is_valid(pdata->ow_gpio))
		return dev_err_probe(dev, -EINVAL, "invalid one-wire GPIO\n");

	ret = device_property_read_u32(dev, "xiaomi,gpio_number", &pdata->gpio_num);
	if (ret)
		return dev_err_probe(dev, ret, "failed to read GPIO number\n");
	if (pdata->gpio_num != 53)
		return dev_err_probe(dev, -EINVAL, "unsupported one-wire GPIO %u\n",
				     pdata->gpio_num);

	for (i = 0; i < ARRAY_SIZE(address_properties); i++) {
		ret = onewire_read_reg_addr(dev, address_properties[i], addresses[i]);
		if (ret)
			return ret;
		if (*addresses[i] != stock_mt6833_addresses[i])
			return dev_err_probe(dev, -EINVAL,
					     "unexpected address for %s\n",
					     address_properties[i]);
	}

	return 0;
}

// pinctrl init
static int onewire_gpio_pinctrl_init(struct onewire_gpio_data *onewire_data)
{
	onewire_data->ow_gpio_pinctrl = devm_pinctrl_get(&onewire_data->pdev->dev);
	if (IS_ERR(onewire_data->ow_gpio_pinctrl))
		return dev_err_probe(&onewire_data->pdev->dev,
				     PTR_ERR(onewire_data->ow_gpio_pinctrl),
				     "failed to acquire pinctrl\n");

	onewire_data->pinctrl_state_active
		= pinctrl_lookup_state(onewire_data->ow_gpio_pinctrl,
					"onewire_active");
	if (IS_ERR(onewire_data->pinctrl_state_active))
		return dev_err_probe(&onewire_data->pdev->dev,
				     PTR_ERR(onewire_data->pinctrl_state_active),
				     "failed to find onewire_active pin state\n");

	onewire_data->pinctrl_state_sleep
		= pinctrl_lookup_state(onewire_data->ow_gpio_pinctrl,
					"onewire_sleep");
	if (IS_ERR(onewire_data->pinctrl_state_sleep))
		return dev_err_probe(&onewire_data->pdev->dev,
				     PTR_ERR(onewire_data->pinctrl_state_sleep),
				     "failed to find onewire_sleep pin state\n");

	return 0;
}

static int onewire_gpio_map_registers(struct onewire_gpio_data *data)
{
	static const char * const names[] = {
		"direction", "direction-set", "direction-clear", "output",
		"output-set", "output-clear", "input",
	};
	phys_addr_t addresses[] = {
		data->onewire_gpio_dir_addr,
		data->onewire_gpio_dir_set_addr,
		data->onewire_gpio_dir_clr_addr,
		data->onewire_gpio_dout_addr,
		data->onewire_gpio_dout_set_addr,
		data->onewire_gpio_dout_clr_addr,
		data->onewire_gpio_din_addr,
	};
	void __iomem **registers[] = {
		&data->gpio_dir_addr,
		&data->gpio_dir_set_addr,
		&data->gpio_dir_clr_addr,
		&data->gpio_dout_addr,
		&data->gpio_dout_set_addr,
		&data->gpio_dout_clr_addr,
		&data->gpio_din_addr,
	};
	struct device *dev = &data->pdev->dev;
	size_t i;

	for (i = 0; i < ARRAY_SIZE(registers); i++) {
		*registers[i] = devm_ioremap(dev, addresses[i], sizeof(u32));
		if (!*registers[i])
			return dev_err_probe(dev, -ENOMEM,
					     "failed to map one-wire %s register\n",
					     names[i]);
	}
	return 0;
}

// read data from file
static ssize_t onewire_gpio_ow_gpio_status_read(struct device *dev,
struct device_attribute *attr, char *buf)
{
	int status;
	struct onewire_gpio_data *onewire_data = dev_get_drvdata(dev);

	if (!onewire_data)
		return -ENODEV;
	status = gpio_get_value(onewire_data->ow_gpio);

	return scnprintf(buf, PAGE_SIZE, "%d", status);
}

// write data to file
static ssize_t onewire_gpio_ow_gpio_store(struct device *dev,
struct device_attribute *attr,
const char *buf, size_t count)
{
	unsigned char result = 0x01;
	int buf_int;
	unsigned char i;
	unsigned char RomID[8] = {0};
	unsigned long flags;
	struct onewire_gpio_data *onewire_data = dev_get_drvdata(dev);

	if (sscanf(buf, "%1u", &buf_int) != 1)
		return -EINVAL;
	if (buf_int > 8 || !onewire_data)
		return -EINVAL;

	if (buf_int == 0) {
		mutex_lock(&onewire_api_lock);
		if (g_onewire_data != onewire_data) {
			mutex_unlock(&onewire_api_lock);
			return -ENODEV;
		}
		raw_spin_lock_irqsave(&onewire_data->lock, flags);
		ONE_WIRE_OUT_LOW(onewire_data);
		raw_spin_unlock_irqrestore(&onewire_data->lock, flags);
		mutex_unlock(&onewire_api_lock);
		ow_log("gpio : OUT 0");
	} else if (buf_int == 1) {
		mutex_lock(&onewire_api_lock);
		if (g_onewire_data != onewire_data) {
			mutex_unlock(&onewire_api_lock);
			return -ENODEV;
		}
		raw_spin_lock_irqsave(&onewire_data->lock, flags);
		ONE_WIRE_OUT_HIGH(onewire_data);
		raw_spin_unlock_irqrestore(&onewire_data->lock, flags);
		mutex_unlock(&onewire_api_lock);
		ow_log("gpio : OUT 1");
	} else if (buf_int == 2) {
		mutex_lock(&onewire_api_lock);
		if (g_onewire_data != onewire_data) {
			mutex_unlock(&onewire_api_lock);
			return -ENODEV;
		}
		raw_spin_lock_irqsave(&onewire_data->lock, flags);
		ONE_WIRE_CONFIG_OUT(onewire_data);
		raw_spin_unlock_irqrestore(&onewire_data->lock, flags);
		mutex_unlock(&onewire_api_lock);
		ow_log("gpio : OUT");
	} else if (buf_int == 3) {
		mutex_lock(&onewire_api_lock);
		if (g_onewire_data != onewire_data) {
			mutex_unlock(&onewire_api_lock);
			return -ENODEV;
		}
		raw_spin_lock_irqsave(&onewire_data->lock, flags);
		ONE_WIRE_CONFIG_IN(onewire_data);
		raw_spin_unlock_irqrestore(&onewire_data->lock, flags);
		mutex_unlock(&onewire_api_lock);
		ow_log("gpio : IN");
	} else if (buf_int == 4) {
		result = ow_reset();
		if (result)
			ow_log("ow_reset: no device.result = %02x", result);
		else
			ow_log("ow_reset: device exist.result = %02x", result);
	} else if (buf_int == 5) {
		result = read_bit();
		ow_log("read_bit: %02x", result);
	} else if (buf_int == 6) {
		write_bit(0x01);
		ow_log("write_bit 0");
	} else if (buf_int == 7) {
		result = ow_reset();
		if (result)
			ow_log("ow_reset: no device.result = %02x", result);
		else
			ow_log("ow_reset: device exist.result = %02x", result);

		ow_dbg("Ready to write 0x33 to maxim IC!\n");
		write_byte(0x33);

		for (i = 0; i < 8; i++)
			RomID[i] = read_byte();

		ow_log("RomID = %02x%02x%02x%02x%02x%02x%02x%02x\n", RomID[0], RomID[1], RomID[2], RomID[3], RomID[4], RomID[5], RomID[6], RomID[7]);
	} else if (buf_int == 8) {
		mutex_lock(&onewire_api_lock);
		if (g_onewire_data != onewire_data) {
			mutex_unlock(&onewire_api_lock);
			return -ENODEV;
		}
		ONE_WIRE_CONFIG_OUT(onewire_data);
		ONE_WIRE_OUT_HIGH(onewire_data);
		ONE_WIRE_OUT_LOW(onewire_data);
		ONE_WIRE_OUT_HIGH(onewire_data);
		ONE_WIRE_OUT_LOW(onewire_data);
		ONE_WIRE_OUT_HIGH(onewire_data);
		ONE_WIRE_OUT_LOW(onewire_data);
		ONE_WIRE_OUT_HIGH(onewire_data);
		ONE_WIRE_OUT_LOW(onewire_data);
		ONE_WIRE_OUT_HIGH(onewire_data);
		ONE_WIRE_OUT_LOW(onewire_data);

		Delay_us(1000);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(1);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(1);

		Delay_us(1000);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_HIGH(onewire_data);
		Delay_us(5);
		ONE_WIRE_OUT_LOW(onewire_data);
		Delay_us(5);
		mutex_unlock(&onewire_api_lock);
	}

	return count;
}

static DEVICE_ATTR(ow_gpio, S_IRUGO | S_IWUSR | S_IWGRP,
		onewire_gpio_ow_gpio_status_read,
		onewire_gpio_ow_gpio_store);

static int onewire_gpio_probe(struct platform_device *pdev)
{
	int retval;
	struct onewire_gpio_data *onewire_data;

	if (!pdev->dev.of_node || !of_device_is_available(pdev->dev.of_node))
		return -ENODEV;

	mutex_lock(&onewire_api_lock);
	if (onewire_probe_claimed) {
		mutex_unlock(&onewire_api_lock);
		return dev_err_probe(&pdev->dev, -EBUSY,
				     "only one GPIO one-wire controller is supported\n");
	}
	onewire_probe_claimed = true;
	mutex_unlock(&onewire_api_lock);

	onewire_data = devm_kzalloc(&pdev->dev, sizeof(*onewire_data), GFP_KERNEL);
	if (!onewire_data) {
		retval = -ENOMEM;
		goto release_claim;
	}
	onewire_data->pdev = pdev;
	platform_set_drvdata(pdev, onewire_data);

	retval = onewire_gpio_parse_dt(&pdev->dev, onewire_data);
	if (retval)
		goto release_claim;

	raw_spin_lock_init(&onewire_data->lock);
	retval = onewire_gpio_pinctrl_init(onewire_data);
	if (retval)
		goto release_claim;

	retval = pinctrl_select_state(onewire_data->ow_gpio_pinctrl,
				      onewire_data->pinctrl_state_active);
	if (retval)
		goto select_sleep;

	retval = devm_gpio_request_one(&pdev->dev, onewire_data->ow_gpio,
				       GPIOF_OUT_INIT_HIGH, "onewire gpio");
	if (retval)
		goto select_sleep;

	onewire_data->ow_gpio_desc = gpio_to_desc(onewire_data->ow_gpio);
	if (!onewire_data->ow_gpio_desc) {
		retval = -EINVAL;
		goto select_sleep;
	}

	retval = onewire_gpio_map_registers(onewire_data);
	if (retval)
		goto select_sleep;

	onewire_data->dev = device_create(onewire_class, &pdev->dev,
					 MKDEV(onewire_major, 0), onewire_data,
					 "onewirectrl");
	if (IS_ERR(onewire_data->dev)) {
		retval = PTR_ERR(onewire_data->dev);
		onewire_data->dev = NULL;
		goto select_sleep;
	}

	retval = sysfs_create_file(&onewire_data->dev->kobj, &dev_attr_ow_gpio.attr);
	if (retval)
		goto destroy_device;

	retval = sysfs_create_link(&onewire_data->dev->kobj, &pdev->dev.kobj,
				   "pltdev");
	if (retval)
		goto remove_attribute;

	mutex_lock(&onewire_api_lock);
	g_onewire_data = onewire_data;
	onewire_gpio_detected = true;
	mutex_unlock(&onewire_api_lock);
	return 0;

remove_attribute:
	sysfs_remove_file(&onewire_data->dev->kobj, &dev_attr_ow_gpio.attr);
destroy_device:
	device_destroy(onewire_class, MKDEV(onewire_major, 0));
	onewire_data->dev = NULL;
select_sleep:
	if (onewire_data->ow_gpio_pinctrl && onewire_data->pinctrl_state_sleep)
		pinctrl_select_state(onewire_data->ow_gpio_pinctrl,
				    onewire_data->pinctrl_state_sleep);
release_claim:
	platform_set_drvdata(pdev, NULL);
	mutex_lock(&onewire_api_lock);
	onewire_probe_claimed = false;
	mutex_unlock(&onewire_api_lock);
	return retval;
}

static int onewire_gpio_remove(struct platform_device *pdev)
{
	struct onewire_gpio_data *onewire_data = platform_get_drvdata(pdev);

	if (!onewire_data)
		return 0;

	if (onewire_data->dev) {
		sysfs_remove_link(&onewire_data->dev->kobj, "pltdev");
		sysfs_remove_file(&onewire_data->dev->kobj, &dev_attr_ow_gpio.attr);
	}

	mutex_lock(&onewire_api_lock);
	if (g_onewire_data == onewire_data) {
		g_onewire_data = NULL;
		onewire_gpio_detected = false;
	}
	mutex_unlock(&onewire_api_lock);

	if (onewire_data->ow_gpio_pinctrl && onewire_data->pinctrl_state_sleep)
		pinctrl_select_state(onewire_data->ow_gpio_pinctrl,
				    onewire_data->pinctrl_state_sleep);
	if (onewire_data->dev)
		device_destroy(onewire_class, MKDEV(onewire_major, 0));
	onewire_data->dev = NULL;
	platform_set_drvdata(pdev, NULL);

	mutex_lock(&onewire_api_lock);
	onewire_probe_claimed = false;
	mutex_unlock(&onewire_api_lock);
	return 0;
}

static long onewire_dev_ioctl(struct file *file, unsigned int cmd,
						unsigned long arg)
{
	ow_dbg("%d, cmd: 0x%x\n", __LINE__, cmd);
	return 0;
}
static int onewire_dev_open(struct inode *inode, struct file *file)
{
	return 0;
}

static int onewire_dev_release(struct inode *inode, struct file *file)
{
	return 0;
}

static const struct file_operations onewire_dev_fops = {
	.owner		= THIS_MODULE,
	.open		= onewire_dev_open,
	.unlocked_ioctl = onewire_dev_ioctl,
	.release	= onewire_dev_release,
};

static const struct of_device_id onewire_gpio_dt_match[] = {
	{.compatible = "xiaomi,onewire_gpio"},
	{},
};

static struct platform_driver onewire_gpio_driver = {
	.driver = {
		.owner = THIS_MODULE,
		.name = "onewire_gpio",
		.of_match_table = onewire_gpio_dt_match,
	},
	.probe = onewire_gpio_probe,
	.remove = onewire_gpio_remove,
};

static int __init onewire_gpio_init(void)
{
	int retval;

	onewire_class = class_create("onewire");
	if (IS_ERR(onewire_class)) {
		ow_err("coudn't create class");
		return PTR_ERR(onewire_class);
	}

	onewire_major = register_chrdev(0, "onewirectrl", &onewire_dev_fops);
	if (onewire_major < 0) {
		ow_err("failed to allocate char dev\n");
		retval = onewire_major;
		goto class_unreg;
	}

	retval = platform_driver_register(&onewire_gpio_driver);
	if (!retval)
		return 0;
	unregister_chrdev(onewire_major, "onewirectrl");

	class_destroy(onewire_class);
	return retval;

class_unreg:
	class_destroy(onewire_class);
	return retval;
}

static void __exit onewire_gpio_exit(void)
{
	platform_driver_unregister(&onewire_gpio_driver);

	unregister_chrdev(onewire_major, "onewirectrl");
	class_destroy(onewire_class);
}

module_init(onewire_gpio_init);
module_exit(onewire_gpio_exit);

MODULE_AUTHOR("xiaomi Inc.");
MODULE_DESCRIPTION("onewire driver");
MODULE_LICENSE("GPL");
