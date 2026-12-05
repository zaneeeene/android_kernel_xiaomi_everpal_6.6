// SPDX-License-Identifier: GPL-2.0-only
/*
 * Filename: lcm_cust_common.c
 * date:20201209
 * Description: cust common source file
 * Author:samir.liu
 *
 * Everpal 6.6 adaptation of Xiaomi-MT6833/kernel_xiaomi_evergo,
 * b11b1d0b968ed95f2495e568b6c098bf92dcb18d, drivers/gpu/drm/panel/
 * lcm_cust_common.c (Git blob 654eed993aed8707f8a06a8c15269d883a3e70af).
 * Preserve the stock electrical values; serialize provider lifetime and I/O.
 */
#include <linux/delay.h>
#include <linux/i2c.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/string.h>

#include "lcm_cust_common.h"

#define LCM_I2C_ID_NAME "I2C_LCD_BIAS"

struct lm36273_reg {
	u8 reg;
	u8 value;
};

static const struct lm36273_reg lm36273_regs_conf[] = {
	{ LP36273_DISP_BC1, 0x38 }, /* disable PWM */
	{ LP36273_DISP_BC2, 0x85 },
	{ LP36273_DISP_BIAS_VPOS, 0x1e }, /* +5.5 V */
	{ LP36273_DISP_BIAS_VNEG, 0x1e }, /* -5.5 V */
};

/* A permanent lock is valid before probe and drains API calls before remove. */
static DEFINE_MUTEX(lm36273_lock);
static struct i2c_client *lm36273_client;
static enum lm36273_panel_variant lm36273_panel;
static int lm36273_level;
static int lm36273_hbm;
static struct lm36273_white_point lm36273_calibration;

static int lm36273_write_locked(u8 reg, u8 value)
{
	u8 data[] = { reg, value };
	int ret;

	if (!lm36273_client)
		return -ENODEV;
	ret = i2c_master_send(lm36273_client, (const char *)data, sizeof(data));
	return ret < 0 ? ret : ret == (int)sizeof(data) ? 0 : -EIO;
}

/* Every retry restores the entire brightness/enable transaction after a fault. */
static int lm36273_output_locked(int brightness, bool enabled)
{
	int ret;

	ret = lm36273_write_locked(LP36273_DISP_BB_LSB, brightness & 0x7);
	if (ret)
		return ret;
	ret = lm36273_write_locked(LP36273_DISP_BB_MSB, brightness >> 3);
	if (ret)
		return ret;
	ret = lm36273_write_locked(LP36273_DISP_BL_ENABLE, enabled ? 0x17 : 0);
	if (ret || !enabled)
		return ret;
	return lm36273_write_locked(LP36273_DISP_BC2, 0xcd);
}

static int lm36273_hbm_level(int hbm, enum lm36273_panel_variant panel)
{
	switch (hbm) {
	case DISPPARAM_LCD_HBM_L1_ON:
		return BL_HBM_L1;
	case DISPPARAM_LCD_HBM_L2_ON:
		return BL_HBM_L2;
	case DISPPARAM_LCD_HBM_L3_ON:
		if (panel == LM36273_PANEL_UNKNOWN)
			return -ENODATA;
		return panel == LM36273_PANEL_K16A_TIANMA ? BL_HBM_L3_2 : BL_HBM_L3;
	default:
		return -EINVAL;
	}
}

int lm36273_set_panel_variant(enum lm36273_panel_variant panel)
{
	int ret = 0;

	if (panel != LM36273_PANEL_K16A_TIANMA && panel != LM36273_PANEL_K16A_CSOT)
		return -EINVAL;
	mutex_lock(&lm36273_lock);
	if (!lm36273_client)
		ret = -ENODEV;
	else if (lm36273_hbm == DISPPARAM_LCD_HBM_L3_ON && lm36273_level)
		ret = lm36273_output_locked(lm36273_hbm_level(lm36273_hbm, panel), true);
	if (!ret)
		lm36273_panel = panel;
	mutex_unlock(&lm36273_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(lm36273_set_panel_variant);

int lm36273_bl_bias_conf(void)
{
	int ret = -ENODEV;
	size_t i;

	mutex_lock(&lm36273_lock);
	if (lm36273_client) {
		usleep_range(2000, 2100);
		for (i = 0; i < ARRAY_SIZE(lm36273_regs_conf); i++) {
			ret = lm36273_write_locked(lm36273_regs_conf[i].reg,
						   lm36273_regs_conf[i].value);
			if (ret)
				break;
		}
	}
	mutex_unlock(&lm36273_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(lm36273_bl_bias_conf);

int lm36273_bias_enable(int enable, int delay_ms)
{
	int ret, next;

	if ((enable != 0 && enable != 1) || delay_ms < 0)
		return -EINVAL;
	if (delay_ms > 100)
		delay_ms = 100;
	mutex_lock(&lm36273_lock);
	ret = lm36273_write_locked(LP36273_DISP_BIAS_CONF1, 0x9c);
	if (!lm36273_client || (enable && ret))
		goto out;
	if (delay_ms)
		msleep(delay_ms);
	next = lm36273_write_locked(LP36273_DISP_BIAS_CONF1, enable ? 0x9e : 0x98);
	if (!ret)
		ret = next;
	if (!enable) {
		/* Attempt all stock power-off writes, retaining the first error. */
		next = lm36273_write_locked(LP36273_DISP_BIAS_CONF1, 0x18);
		if (!ret)
			ret = next;
		if (delay_ms)
			msleep(delay_ms);
	}
out:
	mutex_unlock(&lm36273_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(lm36273_bias_enable);

int lm36273_brightness_set(int level)
{
	int ret, brightness;

	if (level < 0)
		return -EINVAL;
	if (level > BL_LEVEL_MAX)
		level = BL_LEVEL_MAX;
	mutex_lock(&lm36273_lock);
	brightness = level * 180 / 255;
	if (level && lm36273_hbm)
		brightness = lm36273_hbm_level(lm36273_hbm, lm36273_panel);
	ret = brightness < 0 ? brightness : lm36273_output_locked(brightness, level != 0);
	if (!ret)
		lm36273_level = level;
	mutex_unlock(&lm36273_lock);
	return ret;
}
EXPORT_SYMBOL(lm36273_brightness_set);

int hbm_brightness_set(int level)
{
	int ret = 0, brightness = 0;

	if (level < DISPPARAM_LCD_HBM_OFF || level > DISPPARAM_LCD_HBM_L3_ON)
		return -EINVAL;
	mutex_lock(&lm36273_lock);
	if (!lm36273_client) {
		ret = -ENODEV;
		goto out;
	}
	if (level) {
		brightness = lm36273_hbm_level(level, lm36273_panel);
		if (brightness < 0) {
			ret = brightness;
			goto out;
		}
	} else {
		brightness = lm36273_level * 180 / 255;
	}
	/* HBM selection must not light a backlight whose requested level is zero. */
	ret = lm36273_output_locked(lm36273_level ? brightness : 0, lm36273_level != 0);
	if (!ret)
		lm36273_hbm = level;
out:
	mutex_unlock(&lm36273_lock);
	return ret;
}
EXPORT_SYMBOL(hbm_brightness_set);

int hbm_brightness_get(void)
{
	int level;

	mutex_lock(&lm36273_lock);
	level = lm36273_client ? lm36273_hbm : -ENODEV;
	mutex_unlock(&lm36273_lock);
	return level;
}
EXPORT_SYMBOL(hbm_brightness_get);

int lcm_get_cur_level(void)
{
	int level;

	mutex_lock(&lm36273_lock);
	level = lm36273_client ? lm36273_level : -ENODEV;
	mutex_unlock(&lm36273_lock);
	return level;
}
EXPORT_SYMBOL(lcm_get_cur_level);

int lm36273_get_white_point(struct lm36273_white_point *point)
{
	if (!point)
		return -EINVAL;
	mutex_lock(&lm36273_lock);
	*point = lm36273_calibration;
	mutex_unlock(&lm36273_lock);
	return 0;
}
EXPORT_SYMBOL_GPL(lm36273_get_white_point);

/* Keep the stock misspelling "ponit" in the externally supplied boot keys. */
static int lm36273_boot_value(const char *args, size_t bytes, const char *key,
			     unsigned int base, unsigned int *value)
{
	const char *end, *token;
	char number[16];
	size_t size, key_size = strlen(key);
	unsigned int parsed;
	int ret;

	if (!args || !bytes || strnlen(args, bytes) == bytes)
		return -EINVAL;
	end = args + strlen(args);
	while (args < end) {
		while (args < end && *args == ' ')
			args++;
		token = args;
		while (args < end && *args != ' ')
			args++;
		size = args - token;
		if (size < key_size || memcmp(token, key, key_size))
			continue;
		size -= key_size;
		if (!size || size >= sizeof(number))
			return -EINVAL;
		memcpy(number, token + key_size, size);
		number[size] = '\0';
		ret = kstrtouint(number, 10, &parsed);
		if (ret)
			return ret;
		if (parsed > UINT_MAX - base)
			return -ERANGE;
		*value = parsed + base;
		return 0;
	}
	return -ENODATA;
}

static void lm36273_parse_calibration(const char *args, size_t bytes)
{
	struct lm36273_white_point point = { 0 };

	if (!lm36273_boot_value(args, bytes, "androidboot.lcm_white_ponit_x=", 172, &point.x))
		point.valid |= BIT(0);
	if (!lm36273_boot_value(args, bytes, "androidboot.lcm_white_ponit_y=", 192, &point.y))
		point.valid |= BIT(1);
	if (!lm36273_boot_value(args, bytes, "androidboot.lcm_white_ponit_lv=", 0, &point.luminance))
		point.valid |= BIT(2);
	mutex_lock(&lm36273_lock);
	lm36273_calibration = point;
	mutex_unlock(&lm36273_lock);
}

static void __init lm36273_load_calibration(void)
{
#ifdef MODULE
	struct device_node *chosen;
	const char *args;
	int bytes = 0;

	chosen = of_find_node_by_path("/chosen");
	if (!chosen)
		return;
	args = of_get_property(chosen, "bootargs", &bytes);
	lm36273_parse_calibration(args, bytes > 0 ? bytes : 0);
	of_node_put(chosen);
#else
	lm36273_parse_calibration(saved_command_line, strlen(saved_command_line) + 1);
#endif
}

static int lm36273_probe(struct i2c_client *client)
{
	int ret = 0;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
		return -EOPNOTSUPP;
	mutex_lock(&lm36273_lock);
	if (lm36273_client) {
		ret = -EBUSY;
	} else {
		lm36273_panel = LM36273_PANEL_UNKNOWN;
		lm36273_level = 0;
		lm36273_hbm = DISPPARAM_LCD_HBM_OFF;
		lm36273_client = client;
	}
	mutex_unlock(&lm36273_lock);
	return ret;
}

static void lm36273_remove(struct i2c_client *client)
{
	mutex_lock(&lm36273_lock);
	if (lm36273_client == client) {
		lm36273_client = NULL;
		lm36273_panel = LM36273_PANEL_UNKNOWN;
		lm36273_level = 0;
		lm36273_hbm = DISPPARAM_LCD_HBM_OFF;
	}
	mutex_unlock(&lm36273_lock);
	/* The I2C core owns unregister; panel GPIO/regulator sequencing is separate. */
}

static const struct of_device_id lm36273_of_match[] = {
	{ .compatible = "mediatek,i2c_lcd_bias" },
	{ }
};
MODULE_DEVICE_TABLE(of, lm36273_of_match);

static const struct i2c_device_id lm36273_id[] = {
	{ LCM_I2C_ID_NAME, 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, lm36273_id);

static struct i2c_driver lm36273_driver = {
	.driver = {
		.name = LCM_I2C_ID_NAME,
		.of_match_table = lm36273_of_match,
	},
	.probe = lm36273_probe,
	.remove = lm36273_remove,
	.id_table = lm36273_id,
};

static int __init lm36273_init(void)
{
	lm36273_load_calibration();
	return i2c_add_driver(&lm36273_driver);
}

static void __exit lm36273_exit(void)
{
	i2c_del_driver(&lm36273_driver);
}

module_init(lm36273_init);
module_exit(lm36273_exit);
MODULE_AUTHOR("samir.liu");
MODULE_DESCRIPTION("Everpal stock LM36273 backlight and panel bias provider");
MODULE_LICENSE("GPL v2");
