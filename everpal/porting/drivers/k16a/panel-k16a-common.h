/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Copyright (c) 2015 MediaTek Inc.
 * Original author: samir.liu <samir.liu@mediatek.com>
 *
 * Adapted from both K16A panel drivers in Xiaomi-MT6833/kernel_xiaomi_evergo,
 * b11b1d0b968ed95f2495e568b6c098bf92dcb18d. Original files and identities are
 * retained under evidence/stock/k16a-panels/. Keep variant DCS tables distinct.
 * Shared implementation is private to each separately selectable panel module.
 */
#include <linux/backlight.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of_graph.h>
#include <linux/regulator/consumer.h>
#include <drm/drm_connector.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>

#include "../mediatek/mediatek_v2/mtk_drm_graphics_base.h"
#include "../mediatek/mediatek_v2/mtk_panel_ext.h"
#include "../mediatek/mediatek_v2/mtk_dsi.h"
#include "lcm_cust_common.h"
#include "panel_api.h"
#include "hardware_info.h"

int mtk_disp_panel_recovery_state(struct drm_panel *panel);

struct k16a {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct mutex lock;
	struct gpio_desc *reset, *pm, *bl, *positive, *negative;
	struct regulator *dvdd;
	bool prepared, enabled, dvdd_enabled, bias_on, removing;
	unsigned int last_level;
};

struct k16a_command {
	u8 length;
	u8 bytes[20];
};
#define K16A_CMD(...) { .length = sizeof((u8[]){ __VA_ARGS__ }), .bytes = { __VA_ARGS__ } }

/* Stock HFP_SUPPORT=0 paths. Recovery-only commands are sent separately. */
static const struct k16a_command k16a_initialization[] = {
	K16A_CMD(0xFF, 0x10),
	K16A_CMD(0xFB, 0x01),
#if K16A_TIANMA
	K16A_CMD(0x3B, 0x03, 0x14, 0x36, 0x04, 0x04),
	K16A_CMD(0xB0, 0x00),
	K16A_CMD(0xC0, 0x00),
	K16A_CMD(0xC1, 0x89, 0x28, 0x00, 0x14, 0x00, 0xAA, 0x02, 0x0E,
		  0x00, 0x71, 0x00, 0x07, 0x05, 0x0E, 0x05, 0x16),
	K16A_CMD(0xC2, 0x1B, 0xA0),
#else
	K16A_CMD(0xC0, 0x00),
#endif
	K16A_CMD(0xFF, 0xE0),
	K16A_CMD(0xFB, 0x01),
	K16A_CMD(0x35, 0x82),
	K16A_CMD(0xFF, 0xF0),
	K16A_CMD(0xFB, 0x01),
	K16A_CMD(0x1C, 0x01),
	K16A_CMD(0x33, 0x01),
	K16A_CMD(0x5A, 0x00),
	K16A_CMD(0xFF, 0xD0),
	K16A_CMD(0xFB, 0x01),
	K16A_CMD(0x53, 0x22),
	K16A_CMD(0x54, 0x02),
	K16A_CMD(0xFF, 0xC0),
	K16A_CMD(0xFB, 0x01),
	K16A_CMD(0x9C, 0x11),
	K16A_CMD(0x9D, 0x11),
	K16A_CMD(0xFF, 0x10),
#if K16A_TIANMA
	K16A_CMD(0xFB, 0x01),
	K16A_CMD(0xC0, 0x00),
#endif
	K16A_CMD(0x35, 0x00),
};

static inline struct k16a *to_k16a(struct drm_panel *panel)
{
	return container_of(panel, struct k16a, panel);
}

static int k16a_write(struct k16a *ctx, const u8 *bytes, size_t length)
{
	ssize_t ret;

	if (!length)
		return -EINVAL;
	if (bytes[0] < 0xb0)
		ret = mipi_dsi_dcs_write_buffer(ctx->dsi, bytes, length);
	else
		ret = mipi_dsi_generic_write(ctx->dsi, bytes, length);
	return ret < 0 ? ret : ret == (ssize_t)length ? 0 : -EIO;
}

#define k16a_write_seq(ctx, ...) \
	k16a_write(ctx, (const u8[]){ __VA_ARGS__ }, sizeof((const u8[]){ __VA_ARGS__ }))

static int k16a_recovery_state(struct k16a *ctx)
{
	int ret = mtk_disp_panel_recovery_state(&ctx->panel);

	/* MTK creates its ESD context after initial panel discovery/enable. */
	return ret == -ENODEV ? 0 : ret;
}

static int k16a_init_commands(struct k16a *ctx, bool recovery)
{
	size_t i;
	int ret;

	gpiod_set_value_cansleep(ctx->reset, 1);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctx->reset, 0);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctx->reset, 1);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctx->reset, 0);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctx->reset, 1);
	usleep_range(10000, 15000);
	if (recovery) {
		ret = nvt_panel_bootloader_reset(&ctx->panel);
		if (ret)
			return ret;
		ret = k16a_write_seq(ctx, 0xFF, 0xC0);
		if (ret)
			return ret;
		ret = k16a_write_seq(ctx, 0x4B, 0x00);
		if (ret)
			return ret;
		msleep(1000);
		ret = nvt_panel_vdd_recover(&ctx->panel);
		if (ret)
			return ret;
		msleep(1000);
		ret = k16a_write_seq(ctx, 0xFF, 0xC0);
		if (ret)
			return ret;
		ret = k16a_write_seq(ctx, 0x4B, 0x0E);
		if (ret)
			return ret;
		msleep(50);
	}
	for (i = 0; i < ARRAY_SIZE(k16a_initialization); i++) {
		ret = k16a_write(ctx, k16a_initialization[i].bytes,
				  k16a_initialization[i].length);
		if (ret)
			return ret;
	}
	ret = k16a_write_seq(ctx, 0x11);
	if (ret)
		return ret;
	usleep_range(70000, 70001);
	return k16a_write_seq(ctx, 0x29);
}

static int k16a_bias_off(struct k16a *ctx)
{
	int ret;

	gpiod_set_value_cansleep(ctx->positive, 0);
	usleep_range(2000, 2001);
	ret = lm36273_bias_enable(0, 3);
	usleep_range(2000, 2001);
	gpiod_set_value_cansleep(ctx->negative, 0);
	usleep_range(2000, 2001);
	ctx->bias_on = false;
	return ret;
}

static int k16a_power_off(struct k16a *ctx, bool retain_bias)
{
	int ret = 0, next;

	if (!retain_bias)
		ret = k16a_bias_off(ctx);
	if (ctx->dvdd_enabled) {
		next = regulator_disable(ctx->dvdd);
		if (!next)
			ctx->dvdd_enabled = false;
		if (!ret)
			ret = next;
	}
	usleep_range(2000, 2001);
	gpiod_set_value_cansleep(ctx->pm, 0);
	return ret;
}

static int k16a_prepare(struct drm_panel *panel)
{
	struct k16a *ctx = to_k16a(panel);
	int ret, gesture, recovery;

	mutex_lock(&ctx->lock);
	if (ctx->removing) {
		ret = -ENODEV;
		goto out;
	}
	if (ctx->prepared) {
		ret = 0;
		goto out;
	}
	recovery = k16a_recovery_state(ctx);
	if (recovery < 0) {
		ret = recovery;
		goto out;
	}
	gesture = nvt_panel_gesture_enabled(panel);
	if (gesture < 0 && gesture != -ENODEV) {
		ret = gesture;
		goto out;
	}
	ret = lm36273_set_panel_variant(K16A_PANEL_VARIANT);
	if (ret)
		goto out;
	gpiod_set_value_cansleep(ctx->pm, 1);
	ret = regulator_set_voltage(ctx->dvdd, 1300000, 1300000);
	if (ret)
		goto fail;
	if (!ctx->dvdd_enabled) {
		ret = regulator_enable(ctx->dvdd);
		if (ret)
			goto fail;
		ctx->dvdd_enabled = true;
	}
	usleep_range(2000, 2001);
	gpiod_set_value_cansleep(ctx->bl, 1);
	usleep_range(2000, 2001);
	ret = lm36273_bl_bias_conf();
	if (ret)
		goto fail;
	if (gesture <= 0 || !ctx->bias_on || recovery) {
		ret = lm36273_bias_enable(1, 1);
		if (ret)
			goto fail;
		msleep(10);
		gpiod_set_value_cansleep(ctx->positive, 1);
		usleep_range(2000, 2001);
		gpiod_set_value_cansleep(ctx->negative, 1);
		ctx->bias_on = true;
	}
	ret = k16a_init_commands(ctx, recovery);
	if (ret)
		goto fail;
	ctx->prepared = true;
	goto out;
fail:
	/* Unwind partial prepare even though prepared has never been published. */
	lm36273_brightness_set(0);
	k16a_power_off(ctx, false);
	gpiod_set_value_cansleep(ctx->reset, 0);
	gpiod_set_value_cansleep(ctx->bl, 0);
out:
	mutex_unlock(&ctx->lock);
	return ret;
}

static int k16a_unprepare(struct drm_panel *panel)
{
	struct k16a *ctx = to_k16a(panel);
	int ret = 0, next, gesture, recovery;

	mutex_lock(&ctx->lock);
	if (!ctx->prepared)
		goto out;
	gesture = nvt_panel_gesture_enabled(panel);
	recovery = k16a_recovery_state(ctx);
	/* The blocking MTK notifier has drained touch suspend before this call. */
	msleep(30);
	ret = k16a_write_seq(ctx, 0x28);
	usleep_range(20000, 20001);
	next = k16a_write_seq(ctx, 0x10);
	if (!ret)
		ret = next;
	usleep_range(100000, 100001);
	next = k16a_power_off(ctx, gesture == 1 && recovery == 0);
	if (!ret)
		ret = next;
	if (gesture < 0 && gesture != -ENODEV && !ret)
		ret = gesture;
	if (recovery < 0 && !ret)
		ret = recovery;
	ctx->prepared = false;
out:
	mutex_unlock(&ctx->lock);
	return ret;
}

static int k16a_disable(struct drm_panel *panel)
{
	struct k16a *ctx = to_k16a(panel);
	int ret = 0;

	mutex_lock(&ctx->lock);
	if (ctx->enabled) {
		ret = lm36273_brightness_set(0);
		if (!ret) {
			ctx->enabled = false;
			ctx->last_level = 0;
		}
	}
	mutex_unlock(&ctx->lock);
	return ret;
}

static int k16a_enable(struct drm_panel *panel)
{
	struct k16a *ctx = to_k16a(panel);
	int ret = 0;

	mutex_lock(&ctx->lock);
	if (ctx->removing || !ctx->prepared)
		ret = -ENODEV;
	else
		ctx->enabled = true;
	mutex_unlock(&ctx->lock);
	return ret;
}

#define K16A_MODE(clock_khz, front_porch) { \
	.clock = clock_khz, .hdisplay = 1080, .hsync_start = 1080 + 228, \
	.hsync_end = 1080 + 228 + 20, .htotal = 1080 + 228 + 20 + 36, \
	.vdisplay = 2400, .vsync_start = 2400 + front_porch, \
	.vsync_end = 2400 + front_porch + K16A_VSA, \
	.vtotal = 2400 + front_porch + K16A_VSA + K16A_VBP }
static const struct drm_display_mode k16a_modes[] = {
	K16A_MODE(303626, 1290), /* 60 Hz */
	K16A_MODE(303708, 54),   /* 90 Hz */
	K16A_MODE(306218, 2070), /* 50 Hz */
};

#define K16A_PARAMS(front_porch) { \
	.physical_width_um = 68785, .physical_height_um = 152856, \
	.pll_clk = 535, .vfp_low_power = 2070, .cust_esd_check = 1, \
	.esd_check_enable = 1, \
	.lcm_esd_check_table[0] = { .cmd = 0x0a, .count = 1, .para_list[0] = 0x9c }, \
	.is_cphy = 1, .data_rate = 1070, \
	.dyn_fps = { .switch_en = 1, .vact_timing_fps = 90 }, \
	.phy_timcon = { .hs_zero = 35, .hs_trail = 26, .hs_prpr = 11 }, \
	.dyn = { .switch_en = 1, .pll_clk = 532, .hbp = 28, .hfp = 228, \
		 .vfp = front_porch, .data_rate = 1064, .vfp_lp_dyn = 2070 } }
static struct mtk_panel_params k16a_params[] = {
	K16A_PARAMS(1290), K16A_PARAMS(54), K16A_PARAMS(2070),
};

static int k16a_get_modes(struct drm_panel *panel, struct drm_connector *connector)
{
	struct drm_display_mode *modes[ARRAY_SIZE(k16a_modes)];
	size_t i;

	for (i = 0; i < ARRAY_SIZE(modes); i++) {
		modes[i] = drm_mode_duplicate(connector->dev, &k16a_modes[i]);
		if (!modes[i]) {
			while (i)
				drm_mode_destroy(connector->dev, modes[--i]);
			return -ENOMEM;
		}
		drm_mode_set_name(modes[i]);
		modes[i]->type = DRM_MODE_TYPE_DRIVER | (i == 0 ? DRM_MODE_TYPE_PREFERRED : 0);
	}
	for (i = 0; i < ARRAY_SIZE(modes); i++)
		drm_mode_probed_add(connector, modes[i]);
	connector->display_info.width_mm = 68;
	connector->display_info.height_mm = 152;
	return ARRAY_SIZE(modes);
}

static int k16a_mode_index(struct drm_connector *connector, unsigned int id)
{
	struct drm_display_mode *mode;
	unsigned int index = 0;
	size_t i;

	if (!connector)
		return -EINVAL;
	list_for_each_entry(mode, &connector->modes, head) {
		if (index++ != id)
			continue;
		for (i = 0; i < ARRAY_SIZE(k16a_modes); i++)
			if (drm_mode_equal(mode, &k16a_modes[i]))
				return i;
		return -EINVAL;
	}
	return -EINVAL;
}

static int k16a_ext_param_set(struct drm_panel *panel,
			       struct drm_connector *connector, unsigned int id)
{
	struct mtk_panel_ext *ext = find_panel_ext(panel);
	int index = k16a_mode_index(connector, id);

	if (!ext)
		return -ENODEV;
	if (index < 0)
		return index;
	ext->params = &k16a_params[index];
	return 0;
}

static int k16a_ext_param_get(struct drm_panel *panel,
			       struct drm_connector *connector,
			       struct mtk_panel_params **params, unsigned int id)
{
	int index = k16a_mode_index(connector, id);

	if (!panel || !params || index < 0)
		return -EINVAL;
	*params = &k16a_params[index];
	return 0;
}

static int k16a_reset(struct drm_panel *panel, int on)
{
	struct k16a *ctx = to_k16a(panel);
	int ret = 0;

	mutex_lock(&ctx->lock);
	if (ctx->removing)
		ret = -ENODEV;
	else
		gpiod_set_value_cansleep(ctx->reset, !!on);
	mutex_unlock(&ctx->lock);
	return ret;
}

static int k16a_ata_check(struct drm_panel *panel)
{
	struct k16a *ctx = to_k16a(panel);
	u8 status = 0;
	ssize_t ret;

	mutex_lock(&ctx->lock);
	ret = ctx->prepared && !ctx->removing ?
		mipi_dsi_dcs_read(ctx->dsi, 0x0a, &status, sizeof(status)) : -ENODEV;
	mutex_unlock(&ctx->lock);
	return ret == (ssize_t)sizeof(status) && status == 0x9c;
}

static int k16a_set_backlight(void *dsi_driver, dcs_write_gce callback,
			       void *handle, unsigned int level)
{
	struct mtk_dsi *dsi = dsi_driver;
	struct k16a *ctx;
	const u8 page[] = { 0xff, 0x10 }, dim[] = { 0x22, 0 }, normal[] = { 0x13, 0 };
	int ret;

	if (!dsi || !dsi->panel || !callback)
		return -EINVAL;
	ctx = to_k16a(dsi->panel);
	mutex_lock(&ctx->lock);
	if (ctx->removing || !ctx->prepared) {
		ret = -ENODEV;
		goto out;
	}
	if (!level) {
		callback(dsi, handle, page, sizeof(page));
		callback(dsi, handle, dim, sizeof(dim));
		usleep_range(30000, 30010);
	}
	if (!ctx->last_level) {
		callback(dsi, handle, page, sizeof(page));
		callback(dsi, handle, normal, sizeof(normal));
	}
	level = min_t(unsigned int, level, BL_LEVEL_MAX);
	ret = lm36273_brightness_set(level);
	if (!ret)
		ctx->last_level = level;
out:
	mutex_unlock(&ctx->lock);
	return ret;
}

static struct mtk_panel_funcs k16a_ext_funcs = {
	.reset = k16a_reset, .ata_check = k16a_ata_check,
	.set_backlight_cmdq = k16a_set_backlight,
	.ext_param_set = k16a_ext_param_set, .ext_param_get = k16a_ext_param_get,
};
static const struct drm_panel_funcs k16a_panel_funcs = {
	.prepare = k16a_prepare, .unprepare = k16a_unprepare,
	.enable = k16a_enable, .disable = k16a_disable, .get_modes = k16a_get_modes,
};

static int k16a_active_graph(struct device_node *panel_node)
{
	struct device_node *host, *endpoint, *remote;
	int ret = -ENODEV;

	host = of_get_parent(panel_node);
	if (!host)
		return -EINVAL;
	for_each_endpoint_of_node(host, endpoint) {
		remote = of_graph_get_remote_port_parent(endpoint);
		if (remote == panel_node)
			ret = 0;
		of_node_put(remote);
	}
	of_node_put(host);
	return ret;
}

static struct gpio_desc *k16a_get_gpio(struct device *dev, const char *name, unsigned int index)
{
	struct gpio_desc *gpio;
	int value, ret;

	gpio = devm_gpiod_get_index(dev, name, index, GPIOD_ASIS);
	if (IS_ERR(gpio))
		return gpio;
	/* Preserve bootloader output levels while claiming the pins exactly once. */
	value = gpiod_get_value_cansleep(gpio);
	if (value < 0)
		return ERR_PTR(value);
	ret = gpiod_direction_output(gpio, value);
	return ret ? ERR_PTR(ret) : gpio;
}

static void k16a_ext_remove(struct k16a *ctx)
{
	struct mtk_panel_ctx *extension = find_panel_ctx(&ctx->panel);

	if (extension) {
		mtk_panel_remove(extension);
		mtk_panel_detach(extension);
	}
}

static int k16a_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct k16a *ctx;
	int ret, supply;

	ret = k16a_active_graph(dev->of_node);
	if (ret)
		return ret;
	ret = lm36273_set_panel_variant(K16A_PANEL_VARIANT);
	if (ret)
		return ret == -ENODEV ? -EPROBE_DEFER : ret;
	ctx = devm_kzalloc(dev, sizeof(*ctx), GFP_KERNEL);
	if (!ctx)
		return -ENOMEM;
	ctx->dsi = dsi;
	mutex_init(&ctx->lock);
	ctx->reset = k16a_get_gpio(dev, "reset", 0);
	if (IS_ERR(ctx->reset))
		return PTR_ERR(ctx->reset);
	ctx->pm = k16a_get_gpio(dev, "pm-enable", 0);
	if (IS_ERR(ctx->pm))
		return PTR_ERR(ctx->pm);
	ctx->bl = k16a_get_gpio(dev, "lcm-bl-enable", 0);
	if (IS_ERR(ctx->bl))
		return PTR_ERR(ctx->bl);
	ctx->positive = k16a_get_gpio(dev, "bias", 0);
	if (IS_ERR(ctx->positive))
		return PTR_ERR(ctx->positive);
	ctx->negative = k16a_get_gpio(dev, "bias", 1);
	if (IS_ERR(ctx->negative))
		return PTR_ERR(ctx->negative);
	ctx->dvdd = devm_regulator_get(dev, "lcd_dvdd");
	if (IS_ERR(ctx->dvdd))
		return PTR_ERR(ctx->dvdd);
	supply = regulator_is_enabled(ctx->dvdd);
	if (supply < 0)
		return supply;
	/* Stock assumes an initialized bootloader panel. Adopt only an observed
	 * powered handoff; otherwise the first prepare performs full initialization.
	 */
	ctx->bias_on = gpiod_get_value_cansleep(ctx->positive) == 1 &&
		gpiod_get_value_cansleep(ctx->negative) == 1;
	ctx->prepared = supply && ctx->bias_on &&
		gpiod_get_value_cansleep(ctx->reset) == 1 &&
		gpiod_get_value_cansleep(ctx->pm) == 1 &&
		gpiod_get_value_cansleep(ctx->bl) == 1;
	ctx->enabled = ctx->prepared;
	if (ctx->prepared) {
		ret = regulator_set_voltage(ctx->dvdd, 1300000, 1300000);
		if (ret)
			return ret;
		ret = regulator_enable(ctx->dvdd);
		if (ret)
			return ret;
		ctx->dvdd_enabled = true;
	}
	mipi_dsi_set_drvdata(dsi, ctx);
	dsi->lanes = 3;
	dsi->format = MIPI_DSI_FMT_RGB888;
	/* Sending EOT is the 6.6 default; the old EOT_PACKET flag was removed. */
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_SYNC_PULSE |
		MIPI_DSI_MODE_LPM | MIPI_DSI_CLOCK_NON_CONTINUOUS;
	drm_panel_init(&ctx->panel, dev, &k16a_panel_funcs, DRM_MODE_CONNECTOR_DSI);
	drm_panel_add(&ctx->panel);
	ret = mtk_panel_ext_create(dev, &k16a_params[0], &k16a_ext_funcs, &ctx->panel);
	if (ret)
		goto remove_panel;
	ret = mipi_dsi_attach(dsi);
	if (ret)
		goto remove_extension;
	ret = hardwareinfo_set_prop(HARDWARE_LCD, K16A_NAME);
	if (ret) {
		mipi_dsi_detach(dsi);
		goto remove_extension;
	}
	return 0;
remove_extension:
	k16a_ext_remove(ctx);
remove_panel:
	drm_panel_remove(&ctx->panel);
	if (ctx->dvdd_enabled)
		regulator_disable(ctx->dvdd);
	return ret;
}

static void k16a_shutdown(struct mipi_dsi_device *dsi)
{
	struct k16a *ctx = mipi_dsi_get_drvdata(dsi);
	int ret;

	mutex_lock(&ctx->lock);
	ctx->removing = true;
	mutex_unlock(&ctx->lock);
	ret = k16a_disable(&ctx->panel);
	if (ret)
		dev_err(&dsi->dev, "backlight shutdown failed: %d\n", ret);
	ret = k16a_unprepare(&ctx->panel);
	if (ret)
		dev_err(&dsi->dev, "panel shutdown failed: %d\n", ret);
	mutex_lock(&ctx->lock);
	ret = k16a_power_off(ctx, false);
	if (ret)
		dev_err(&dsi->dev, "panel power-off failed: %d\n", ret);
	gpiod_set_value_cansleep(ctx->reset, 0);
	gpiod_set_value_cansleep(ctx->bl, 0);
	mutex_unlock(&ctx->lock);
}

static void k16a_remove(struct mipi_dsi_device *dsi)
{
	struct k16a *ctx = mipi_dsi_get_drvdata(dsi);

	k16a_shutdown(dsi);
	mipi_dsi_detach(dsi);
	k16a_ext_remove(ctx);
	drm_panel_remove(&ctx->panel);
}

static const struct of_device_id k16a_of_match[] = {
	{ .compatible = K16A_COMPATIBLE }, { }
};
MODULE_DEVICE_TABLE(of, k16a_of_match);
static struct mipi_dsi_driver k16a_driver = {
	.probe = k16a_probe, .remove = k16a_remove, .shutdown = k16a_shutdown,
	.driver = { .name = K16A_NAME, .of_match_table = k16a_of_match },
};
module_mipi_dsi_driver(k16a_driver);
MODULE_AUTHOR("samir.liu <samir.liu@mediatek.com>");
MODULE_DESCRIPTION("Everpal K16A NT36672C C-PHY video panel " K16A_NAME);
MODULE_LICENSE("GPL v2");
