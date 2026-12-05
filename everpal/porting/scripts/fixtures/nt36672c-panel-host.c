#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#define EPROBE_DEFER 517
#define NVT_LOG(...) do {} while (0)
#define NVT_ERR(...) do {} while (0)
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
typedef uint64_t u64;
typedef uint32_t u32;
struct device_node { const char *full_name; };
struct drm_panel { int index; };
static struct device_node chosen = { "/chosen" }, nodes[2] = { {"panel0"}, {"panel1"} };
static struct drm_panel panels[2] = { {0}, {1} }, *active_panel;
static bool chosen_present = true, node_present[2] = {true, true};
static int references, property_size, panel_count = 1, panel_errors[2];
static char *property;

/* DRIVER_DEFINITIONS */

static int publication_calls, publication_error_call;
int hardwareinfo_set_prop(int item, const char *name)
{
    assert(item == HARDWARE_TP);
    if (++publication_calls == publication_error_call) return -EAGAIN;
    assert(strlen(name) < sizeof(Tp_name));
    strcpy(Tp_name, name); return 0;
}

static struct device_node *of_find_node_by_path(const char *path)
{
    assert(!strcmp(path, "/chosen"));
    if (!chosen_present) return NULL;
    references++; return &chosen;
}
static const void *of_get_property(struct device_node *node, const char *name, int *size)
{
    assert(node == &chosen && !strcmp(name, "atag,videolfb"));
    *size = property_size; return property;
}
static void of_node_put(struct device_node *node)
{
    assert(node && references > 0); references--;
}
static int of_count_phandle_with_args(struct device_node *node, const char *name,
                                      const char *cells)
{
    (void)node; (void)cells;
    assert(!strcmp(name, parnel.panel)); return panel_count;
}
static struct device_node *of_parse_phandle(struct device_node *node,
                                           const char *name, int index)
{
    (void)node; assert(!strcmp(name, parnel.panel) && index < 2);
    if (!node_present[index]) return NULL;
    references++; return &nodes[index];
}
static struct drm_panel *of_drm_find_panel(struct device_node *node)
{
    int i = node == &nodes[0] ? 0 : 1;
    return panel_errors[i] ? ERR_PTR(panel_errors[i]) : &panels[i];
}
static ssize_t strscpy(char *to, const char *from, size_t size)
{
    size_t n = strnlen(from, size);
    if (n >= size) return -E2BIG;
    memcpy(to, from, n + 1); return n;
}

/* DRIVER_FUNCTIONS */

static void make_property(const char *name)
{
    free(property);
    property_size = offsetof(struct tag_videolfb_nova, lcmname) + strlen(name) + 1;
    property = calloc(1, property_size); assert(property);
    memcpy(property + offsetof(struct tag_videolfb_nova, lcmname), name, strlen(name) + 1);
}
static int parse(void)
{
#ifdef ORIGINAL
    mtk_drm_lcm_info_get();
    return parnel.lcm_index == 9 ? -ENODEV : 0;
#else
    return mtk_drm_lcm_info_get();
#endif
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    make_property("k16a_36_02_0a_vdo");
    if (!strcmp(test, "valid")) {
        assert(parse() == 0 && parnel.lcm_index == 0);
        assert(!strcmp(parnel.panel, "panel1"));
        assert(!strcmp(parnel.BOOT_UPDATE_FIRMWARE_NAME, "novatek_ts_fw.bin"));
        assert(!strcmp(parnel.MP_UPDATE_FIRMWARE_NAME, "novatek_ts_mp.bin"));
        make_property("k16a_42_02_0b_vdo");
        assert(parse() == 0 && parnel.lcm_index == 1);
        assert(!strcmp(parnel.panel, "panel2"));
        assert(!strcmp(parnel.BOOT_UPDATE_FIRMWARE_NAME, "novatek_ts_ct_fw.bin"));
        assert(!strcmp(parnel.MP_UPDATE_FIRMWARE_NAME, "novatek_ts_ct_mp.bin"));
        assert(!strcmp(Tp_name, "k16a_42_02_0b_vdo") && references == 0);
    } else if (!strcmp(test, "missing")) {
        chosen_present = false;
        assert(parse() == -ENODEV && parnel.lcm_index == 9 && !Tp_name[0]);
        chosen_present = true;
        free(property); property = NULL;
        assert(parse() < 0 && parnel.lcm_index == 9 && references == 0);
    } else if (!strcmp(test, "truncated")) {
        free(property);
        property_size = offsetof(struct tag_videolfb_nova, lcmname) - 1;
        property = calloc(1, property_size); assert(property);
        assert(parse() < 0 && parnel.lcm_index == 9 && references == 0);
    } else if (!strcmp(test, "negative-size")) {
        property_size = -1;
        assert(parse() < 0 && parnel.lcm_index == 9 && references == 0);
    } else if (!strcmp(test, "no-terminator")) {
        property[property_size - 1] = 'x';
        assert(parse() < 0 && parnel.lcm_index == 9 && references == 0);
    } else if (!strcmp(test, "oversize")) {
        char name[128]; memset(name, 'x', sizeof(name) - 1); name[127] = 0;
        make_property(name);
        assert(parse() == -E2BIG && parnel.lcm_index == 9 && references == 0);
    } else if (!strcmp(test, "unknown-after-valid")) {
        assert(parse() == 0 && parnel.lcm_index == 0);
        make_property("unknown_panel");
        assert(parse() == -ENODEV && parnel.lcm_index == 9 && !Tp_name[0]);
    } else if (!strcmp(test, "node-balance")) {
        assert(parse() == 0 && references == 0);
    } else if (!strcmp(test, "publication-clear-error")) {
        publication_error_call = 1;
        assert(parse() == -EAGAIN && references == 0 && parnel.lcm_index == 9);
    } else if (!strcmp(test, "publication-value-error")) {
        publication_error_call = 2;
        assert(parse() == -EAGAIN && references == 0 && parnel.lcm_index == 9);
    } else if (!strcmp(test, "dt-absent")) {
        parnel = parnel1; active_panel = &panels[0]; panel_count = 0;
        assert(nvt_ts_check_dt(&chosen) == -ENODEV && !active_panel);
        panel_count = -ENOENT;
        assert(nvt_ts_check_dt(&chosen) == -ENOENT && !active_panel);
    } else if (!strcmp(test, "dt-missing-node")) {
        parnel = parnel1; node_present[0] = false;
        assert(nvt_ts_check_dt(&chosen) == -EINVAL && !active_panel && !references);
    } else if (!strcmp(test, "dt-defer")) {
        parnel = parnel1; panel_count = 2;
        panel_errors[0] = -EPROBE_DEFER; panel_errors[1] = -ENODEV;
        assert(nvt_ts_check_dt(&chosen) == -EPROBE_DEFER && !active_panel && !references);
    } else if (!strcmp(test, "dt-valid")) {
        parnel = parnel2; panel_count = 2; panel_errors[0] = -EPROBE_DEFER;
        assert(nvt_ts_check_dt(&chosen) == 0 && active_panel == &panels[1] && !references);
    } else {
        assert(!"Unknown test");
    }
    free(property);
    printf("PASS %s\n", test);
    return 0;
}
