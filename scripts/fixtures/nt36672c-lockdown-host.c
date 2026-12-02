#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define __init
#define __setup(key, fn) static int (*setup_entry)(char *) = fn
#define NVT_LOG(...) do {} while (0)
struct device_node { int unused; };
struct seq_file { char data[256]; size_t length; };
static struct device_node chosen;
static bool node_present = true;
static int references, property_error;
static char *bootargs;
static size_t bootargs_length;

static struct device_node *of_find_node_by_path(const char *path)
{
    assert(!strcmp(path, "/chosen"));
    if (!node_present) return NULL;
    references++; return &chosen;
}
static int of_property_read_string(struct device_node *node, const char *name,
                                   const char **value)
{
    assert(node == &chosen && !strcmp(name, "bootargs"));
    if (property_error) return property_error;
    if (!bootargs) return -EINVAL;
    if (!memchr(bootargs, 0, bootargs_length)) return -EILSEQ;
    *value = bootargs; return 0;
}
static void of_node_put(struct device_node *node)
{
    assert(node == &chosen && references > 0); references--;
}
static const char *skip_spaces(const char *p)
{
    while (isspace((unsigned char)*p)) p++;
    return p;
}
static void seq_printf(struct seq_file *m, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(m->data + m->length, sizeof(m->data) - m->length, fmt, args);
    va_end(args);
    assert(n >= 0 && (size_t)n < sizeof(m->data) - m->length);
    m->length += n;
}

/* DRIVER_DECLARATIONS */
/* DRIVER_FUNCTIONS */

static const char value[] = "00112233AabbCCdd";
static const char expected[] = "0x00,0x11,0x22,0x33,0xAa,0xbb,0xCC,0xdd\n";
static void set_bootargs(const char *text)
{
    free(bootargs); bootargs = strdup(text); assert(bootargs);
    bootargs_length = strlen(text) + 1;
}
static void ingest(const char *text)
{
#ifdef MODULE
    char line[256];
    int n = snprintf(line, sizeof(line), "quiet androidboot.lcm_tp_lockdowninfo=%s other=1", text);
    assert(n > 0 && (size_t)n < sizeof(line));
    set_bootargs(line);
    nvt_lockdown_info_init();
#else
    char *copy = strdup(text); assert(copy);
    assert(setup_entry(copy) == 1);
#ifndef ORIGINAL
    free(copy);
#endif
#endif
}
static void check_output(const char *text)
{
    struct seq_file m = {0};
    assert(c_show_lockdown_info(&m, NULL) == 0);
    assert(!strcmp(m.data, text));
    assert(references == 0);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    if (!strcmp(test, "valid")) {
        ingest(value); check_output(expected);
    } else if (!strcmp(test, "short")) {
        ingest("0011"); check_output("wrong_value_of_lockdown\n");
    } else if (!strcmp(test, "long")) {
        char text[100]; memset(text, 'a', sizeof(text) - 1); text[99] = 0;
        ingest(text); check_output("wrong_value_of_lockdown\n");
    } else if (!strcmp(test, "hex")) {
        ingest("zz112233AabbCCdd"); check_output("wrong_value_of_lockdown\n");
    } else if (!strcmp(test, "missing")) {
        check_output("can not access lockdown\n");
#ifndef MODULE
    } else if (!strcmp(test, "lifetime")) {
        char *copy = strdup(value); assert(copy);
        assert(setup_entry(copy) == 1); free(copy);
        check_output(expected);
#endif
#ifndef ORIGINAL
    } else if (!strcmp(test, "of-missing")) {
        node_present = false; nvt_lockdown_info_init();
        check_output("can not access lockdown\n");
        node_present = true; nvt_lockdown_info_init();
        check_output("can not access lockdown\n");
    } else if (!strcmp(test, "of-error")) {
        property_error = -EINVAL; nvt_lockdown_info_init();
        check_output("can not access lockdown\n");
    } else if (!strcmp(test, "of-malformed")) {
        set_bootargs("androidboot.lcm_tp_lockdowninfo=00112233AabbCCdd");
        bootargs_length--; nvt_lockdown_info_init();
        check_output("can not access lockdown\n");
    } else if (!strcmp(test, "prefix")) {
        set_bootargs("xandroidboot.lcm_tp_lockdowninfo=00112233AabbCCdd quiet=1");
        nvt_lockdown_info_init(); check_output("can not access lockdown\n");
    } else if (!strcmp(test, "duplicate")) {
        set_bootargs("androidboot.lcm_tp_lockdowninfo=bad\tandroidboot.lcm_tp_lockdowninfo=00112233AabbCCdd\n");
        nvt_lockdown_info_init(); check_output(expected);
#endif
    } else {
        assert(!"Unknown test");
    }
    free(bootargs);
#ifdef ORIGINAL
    if (strcmp(test, "lifetime")) free(lockdown_infor);
#endif
    printf("PASS %s\n", test);
    return 0;
}
