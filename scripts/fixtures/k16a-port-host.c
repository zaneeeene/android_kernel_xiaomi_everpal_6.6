#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t u8;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, member) ((t *)((char *)(p) - offsetof(t, member)))
#define min_t(type, a, b) ((type)(a) < (type)(b) ? (type)(a) : (type)(b))
#define BL_LEVEL_MAX 2047
#define K16A_PANEL_VARIANT (K16A_TIANMA ? 1 : 2)
#define K16A_VSA (K16A_TIANMA ? 4 : 8)
#define K16A_VBP (K16A_TIANMA ? 16 : 12)
#define DRM_MODE_TYPE_DRIVER 1
#define DRM_MODE_TYPE_PREFERRED 2
struct device { int unused; } device;
struct mipi_dsi_device { int unused; } dsi;
struct gpio_desc { int value; } reset_pin, pm_pin, bl_pin, positive_pin, negative_pin;
struct regulator { int refs; } regulator;
struct mutex { pthread_mutex_t value; };
struct drm_panel { int unused; } panel;
struct list_head { struct list_head *next, *prev; };
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *it = (head)->next; it != (head) && ((pos) = container_of(it, __typeof__(*(pos)), member), 1); it = it->next)
struct drm_display_mode {
    int clock, hdisplay, hsync_start, hsync_end, htotal, vdisplay, vsync_start, vsync_end, vtotal, type;
    struct list_head head;
};
struct drm_connector { struct device *dev; struct list_head modes; struct { int width_mm, height_mm; } display_info; } connector;
struct mtk_panel_params {
    int physical_width_um, physical_height_um, pll_clk, vfp_low_power, cust_esd_check, esd_check_enable, is_cphy, data_rate;
    struct { int cmd, count; u8 para_list[1]; } lcm_esd_check_table[1];
    struct { int switch_en, vact_timing_fps; } dyn_fps;
    struct { int hs_zero, hs_trail, hs_prpr; } phy_timcon;
    struct { int switch_en, pll_clk, hbp, hfp, vfp, data_rate, vfp_lp_dyn; } dyn;
};
struct mtk_panel_ext { struct mtk_panel_params *params; } extension;
struct mtk_dsi { struct drm_panel *panel; } mtk_dsi;
typedef void (*dcs_write_gce)(struct mtk_dsi *, void *, const void *, size_t);
static int fault_stage, stage, fault_code = -EREMOTEIO;
static int gesture, recovery, variant, brightness, reset_calls, recovery_calls, dcs_reads, read_result = 1;
static u8 read_value = 0x9c;
static int enable_calls, disable_calls, bias_enable_calls, bias_disable_calls, callback_calls;
static size_t commands, allocation_count, allocation_failure, live_modes;
static struct { size_t length; u8 bytes[20]; bool generic; } dcs_commands[300];
static int transfer_override;
static void mutex_lock(struct mutex *p) { assert(!pthread_mutex_lock(&p->value)); }
static void mutex_unlock(struct mutex *p) { assert(!pthread_mutex_unlock(&p->value)); }
static int service(void) { return ++stage == fault_stage ? fault_code : 0; }
static int regulator_set_voltage(struct regulator *r, int low, int high)
{
    assert(r == &regulator && low == 1300000 && high == 1300000); return service();
}
static int regulator_enable(struct regulator *r)
{
    assert(r == &regulator); int ret = service(); if (!ret) { r->refs++; enable_calls++; } return ret;
}
static int regulator_disable(struct regulator *r)
{
    assert(r == &regulator && r->refs > 0); int ret = service(); if (!ret) { r->refs--; disable_calls++; } return ret;
}
static void gpiod_set_value_cansleep(struct gpio_desc *g, int value) { assert(value == 0 || value == 1); g->value = value; }
static void usleep_range(unsigned long low, unsigned long high) { assert(high >= low && low <= 100000); }
static void msleep(unsigned int ms) { assert(ms == 5 || ms == 10 || ms == 30 || ms == 50 || ms == 1000); }
static int mtk_disp_panel_recovery_state(struct drm_panel *p) { assert(p); return recovery; }
static int nvt_panel_gesture_enabled(struct drm_panel *p) { assert(p); return gesture; }
static int lm36273_set_panel_variant(int value) { variant = value; return service(); }
static int lm36273_bl_bias_conf(void) { return service(); }
static int lm36273_bias_enable(int enable, int delay)
{
    assert((enable == 1 && delay == 1) || (enable == 0 && delay == 3));
    if (enable) bias_enable_calls++; else bias_disable_calls++;
    return service();
}
static int lm36273_brightness_set(int level) { int ret = service(); if (!ret) brightness = level; return ret; }
static int nvt_panel_bootloader_reset(struct drm_panel *p) { assert(p); reset_calls++; return service(); }
static int nvt_panel_vdd_recover(struct drm_panel *p) { assert(p); recovery_calls++; return service(); }
static ssize_t send(const void *bytes, size_t length, bool generic)
{
    assert(commands < ARRAY_SIZE(dcs_commands) && length <= 20 && length > 0);
    dcs_commands[commands].length = length; dcs_commands[commands].generic = generic;
    memcpy(dcs_commands[commands++].bytes, bytes, length);
    int ret = service(); if (ret) return ret;
    return transfer_override ? transfer_override - 1 : (ssize_t)length;
}
static ssize_t mipi_dsi_dcs_write_buffer(struct mipi_dsi_device *d, const void *bytes, size_t length)
{
    assert(d == &dsi); return send(bytes, length, false);
}
static ssize_t mipi_dsi_generic_write(struct mipi_dsi_device *d, const void *bytes, size_t length)
{
    assert(d == &dsi); return send(bytes, length, true);
}
static ssize_t mipi_dsi_dcs_read(struct mipi_dsi_device *d, u8 command, void *buf, size_t length)
{
    assert(d == &dsi && command == 0x0a && length == 1); dcs_reads++; *(u8 *)buf = read_value; return read_result;
}
static struct drm_display_mode *drm_mode_duplicate(struct device *dev, const struct drm_display_mode *mode)
{
    assert(dev == &device); if (++allocation_count == allocation_failure) return NULL;
    struct drm_display_mode *next = malloc(sizeof(*next)); assert(next); *next = *mode; live_modes++; return next;
}
static void drm_mode_destroy(struct device *dev, struct drm_display_mode *mode)
{
    assert(dev == &device && live_modes); live_modes--; free(mode);
}
static void drm_mode_set_name(struct drm_display_mode *mode) { assert(mode); }
static void drm_mode_probed_add(struct drm_connector *con, struct drm_display_mode *mode)
{
    struct list_head *h = &con->modes, *p = &mode->head;
    p->next = h; p->prev = h->prev; h->prev->next = p; h->prev = p;
}
static bool drm_mode_equal(const struct drm_display_mode *a, const struct drm_display_mode *b)
{
    return a->clock == b->clock && a->hdisplay == b->hdisplay && a->hsync_start == b->hsync_start &&
        a->hsync_end == b->hsync_end && a->htotal == b->htotal && a->vdisplay == b->vdisplay &&
        a->vsync_start == b->vsync_start && a->vsync_end == b->vsync_end && a->vtotal == b->vtotal;
}
static struct mtk_panel_ext *find_panel_ext(struct drm_panel *p) { assert(p); return &extension; }

/* DRIVER_SOURCE */

static void command_callback(struct mtk_dsi *d, void *handle, const void *bytes, size_t length)
{
    (void)handle; assert(d == &mtk_dsi && length == 2 && bytes); callback_calls++;
}
static void initialize(struct k16a *ctx)
{
    memset(ctx, 0, sizeof(*ctx)); assert(!pthread_mutex_init(&ctx->lock.value, NULL));
    ctx->dsi = &dsi; ctx->dvdd = &regulator;
    ctx->reset = &reset_pin; ctx->pm = &pm_pin; ctx->bl = &bl_pin;
    ctx->positive = &positive_pin; ctx->negative = &negative_pin;
    regulator.refs = 0; stage = 0; fault_stage = 0; commands = 0;
    mtk_dsi.panel = &ctx->panel;
    connector.dev = &device; connector.modes.next = connector.modes.prev = &connector.modes;
}
int main(int argc, char **argv)
{
    assert(argc == 2); struct k16a ctx; initialize(&ctx);
    if (!strcmp(argv[1], "commands")) {
        assert(!k16a_init_commands(&ctx, false));
        for (size_t i = 0; i < commands; i++) {
            for (size_t j = 0; j < dcs_commands[i].length; j++) printf("%02x", dcs_commands[i].bytes[j]);
            putchar('\n');
        }
    } else if (!strcmp(argv[1], "transport")) {
        const u8 low[] = {0x29}, high[] = {0xff, 0x10};
        assert(k16a_write(&ctx, low, 0) == -EINVAL);
        assert(!k16a_write(&ctx, low, 1) && !dcs_commands[0].generic);
        assert(!k16a_write(&ctx, high, 2) && dcs_commands[1].generic);
        transfer_override = 1; assert(k16a_write(&ctx, high, 2) == -EIO);
        transfer_override = 2; assert(k16a_write(&ctx, high, 2) == -EIO);
        transfer_override = 4; assert(k16a_write(&ctx, high, 2) == -EIO);
        transfer_override = 0; fault_stage = stage + 1;
        assert(k16a_write(&ctx, low, 1) == -EREMOTEIO);
    } else if (!strcmp(argv[1], "prepare-faults")) {
        assert(!k16a_prepare(&ctx.panel)); int stages = stage;
        assert(ctx.prepared && ctx.dvdd_enabled && regulator.refs == 1);
        assert(!k16a_unprepare(&ctx.panel));
        for (int i = 1; i <= stages; i++) {
            int previous_bl = bl_pin.value, previous_reset = reset_pin.value;
            stage = commands = 0; fault_stage = i;
            assert(k16a_prepare(&ctx.panel) == -EREMOTEIO);
            assert(!ctx.prepared && !ctx.dvdd_enabled && !regulator.refs);
            assert(!ctx.bias_on && !pm_pin.value);
            if (i == 1) assert(bl_pin.value == previous_bl && reset_pin.value == previous_reset);
            else assert(!bl_pin.value && !reset_pin.value);
        }
        fault_stage = 0;
    } else if (!strcmp(argv[1], "gesture")) {
        assert(!k16a_prepare(&ctx.panel)); gesture = 1;
        assert(!k16a_unprepare(&ctx.panel));
        assert(ctx.bias_on && positive_pin.value && negative_pin.value && !regulator.refs && !pm_pin.value);
        int enables = bias_enable_calls;
        assert(!k16a_prepare(&ctx.panel) && bias_enable_calls == enables);
        recovery = 1; assert(!k16a_unprepare(&ctx.panel));
        assert(!ctx.bias_on && !positive_pin.value && !negative_pin.value);
        assert(!k16a_prepare(&ctx.panel) && reset_calls == 1 && recovery_calls == 1);
        gesture = 0; recovery = 0; assert(!k16a_unprepare(&ctx.panel));
    } else if (!strcmp(argv[1], "recovery")) {
        recovery = -EBUSY; assert(k16a_prepare(&ctx.panel) == -EBUSY && !stage);
        recovery = 1; assert(!k16a_prepare(&ctx.panel)); int stages = stage;
        assert(reset_calls == 1 && recovery_calls == 1); assert(!k16a_unprepare(&ctx.panel));
        for (int i = 1; i <= stages; i++) {
            stage = commands = 0; fault_stage = i;
            assert(k16a_prepare(&ctx.panel) == -EREMOTEIO && !ctx.prepared && !regulator.refs);
        }
        fault_stage = 0; recovery = -ENODEV; gesture = -ENODEV;
        assert(!k16a_prepare(&ctx.panel)); assert(!k16a_unprepare(&ctx.panel));
    } else if (!strcmp(argv[1], "modes")) {
        for (size_t i = 1; i <= 3; i++) {
            allocation_count = 0; allocation_failure = i;
            assert(k16a_get_modes(&ctx.panel, &connector) == -ENOMEM && !live_modes);
            assert(connector.modes.next == &connector.modes);
        }
        allocation_count = 0; allocation_failure = 0;
        assert(k16a_get_modes(&ctx.panel, &connector) == 3 && live_modes == 3);
        struct mtk_panel_params *params = NULL;
        const int front[] = {1290, 54, 2070}, fps[] = {60, 90, 50};
        for (unsigned int i = 0; i < 3; i++) {
            assert(!k16a_ext_param_set(&ctx.panel, &connector, i));
            assert(!k16a_ext_param_get(&ctx.panel, &connector, &params, i));
            assert(params == extension.params && params->dyn.vfp == front[i]);
            const struct drm_display_mode *m = &k16a_modes[i];
            int measured = (m->clock * 1000 + m->htotal * m->vtotal / 2) / (m->htotal * m->vtotal);
            assert(measured == fps[i] && m->vsync_end - m->vsync_start == K16A_VSA);
        }
        assert(k16a_ext_param_get(&ctx.panel, &connector, NULL, 0) == -EINVAL);
        assert(k16a_ext_param_set(&ctx.panel, &connector, 3) == -EINVAL);
        struct drm_display_mode *m; list_for_each_entry(m, &connector.modes, head) { m->clock = 1; break; }
        assert(k16a_ext_param_set(&ctx.panel, &connector, 0) == -EINVAL);
        while (connector.modes.next != &connector.modes) {
            struct list_head *n = connector.modes.next; n->next->prev = &connector.modes; connector.modes.next = n->next;
            drm_mode_destroy(&device, container_of(n, struct drm_display_mode, head));
        }
    } else if (!strcmp(argv[1], "backlight")) {
        assert(k16a_set_backlight(NULL, command_callback, NULL, 1) == -EINVAL);
        assert(k16a_set_backlight(&mtk_dsi, NULL, NULL, 1) == -EINVAL);
        assert(k16a_enable(&ctx.panel) == -ENODEV);
        assert(!k16a_prepare(&ctx.panel)); assert(!k16a_enable(&ctx.panel));
        assert(!k16a_set_backlight(&mtk_dsi, command_callback, NULL, UINT32_MAX));
        assert(ctx.last_level == 2047 && brightness == 2047 && callback_calls == 2);
        fault_stage = stage + 1;
        assert(k16a_set_backlight(&mtk_dsi, command_callback, NULL, 1) == -EREMOTEIO && ctx.last_level == 2047);
        fault_stage = 0; assert(k16a_ata_check(&ctx.panel) == 1 && dcs_reads == 1);
        read_value = 0; assert(!k16a_ata_check(&ctx.panel));
        read_value = 0x9c; read_result = -EIO; assert(!k16a_ata_check(&ctx.panel));
        assert(!k16a_reset(&ctx.panel, 0) && !reset_pin.value);
        assert(!k16a_disable(&ctx.panel) && !ctx.enabled && !brightness);
        assert(!k16a_unprepare(&ctx.panel));
        ctx.removing = true;
        assert(k16a_prepare(&ctx.panel) == -ENODEV && k16a_reset(&ctx.panel, 1) == -ENODEV);
    } else {
        assert(!strcmp(argv[1], "unprepare"));
        assert(!k16a_prepare(&ctx.panel)); int refs = regulator.refs;
        assert(!k16a_prepare(&ctx.panel) && regulator.refs == refs);
        fault_stage = stage + 1; assert(k16a_unprepare(&ctx.panel) == -EREMOTEIO);
        assert(!ctx.prepared && !ctx.bias_on && !ctx.dvdd_enabled && !regulator.refs);
        assert(enable_calls == disable_calls && !pm_pin.value);
        assert(!k16a_unprepare(&ctx.panel));
    }
    assert(!live_modes && !regulator.refs);
    assert(!pthread_mutex_destroy(&ctx.lock.value));
    return 0;
}
