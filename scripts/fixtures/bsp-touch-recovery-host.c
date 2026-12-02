#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void host_log(const char *format, ...) { (void)format; }
#define DDPINFO(...) host_log(__VA_ARGS__)
#define DDPMSG(...) host_log(__VA_ARGS__)
#define DDPPR_ERR(...) host_log(__VA_ARGS__)
#define CRTC_MMP_MARK(index, ...) do { (void)(index); } while (0)
#define READ_ONCE(x) __atomic_load_n(&(x), __ATOMIC_RELAXED)
#define EXPORT_SYMBOL_GPL(x)
#define unlikely(x) (x)
#define ESD_CHECK_PERIOD 2000
#define ESD_TRY_CNT 5
#define HZ 1000
#define GFP_KERNEL 0
#define MTK_DSI 1
#define DDP_COMPONENT_DSI0 0
#define REQ_ESD_EINT_COMPAT 0
#define IRQF_TRIGGER_RISING 1
#define MTK_DRM_OPT_ESD_CHECK_RECOVERY 1
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define container_of(p, t, member) ((t *)((char *)(p) - offsetof(t, member)))
typedef uint32_t u32;
typedef atomic_int atomic_t;
#define atomic_set(p, v) atomic_store((p), (v))
#define atomic_read(p) atomic_load(p)
#define atomic_xchg(p, v) atomic_exchange((p), (v))
typedef struct { int wakes; } wait_queue_head_t;
static void init_waitqueue_head(wait_queue_head_t *q) { q->wakes = 0; }
static void wake_up_interruptible(wait_queue_head_t *q) { q->wakes++; }
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(n) struct list_head n = { &(n), &(n) }
static void INIT_LIST_HEAD(struct list_head *p) { p->next = p; p->prev = p; }
static void list_add_tail(struct list_head *p, struct list_head *head)
{
    p->prev = head->prev; p->next = head; head->prev->next = p; head->prev = p;
}
static void list_del_init(struct list_head *p)
{
    p->next->prev = p->prev; p->prev->next = p->next; INIT_LIST_HEAD(p);
}
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *it = (head)->next; \
         it != (head) && ((pos) = container_of(it, __typeof__(*(pos)), member), 1); it = it->next)
#define DEFINE_MUTEX(n) pthread_mutex_t n = PTHREAD_MUTEX_INITIALIZER
static void mutex_lock(pthread_mutex_t *p) { assert(!pthread_mutex_lock(p)); }
static void mutex_unlock(pthread_mutex_t *p) { assert(!pthread_mutex_unlock(p)); }
static DEFINE_MUTEX(touch_recovery_lock);
static DEFINE_MUTEX(pinctrl_lock);
static LIST_HEAD(touch_recovery_contexts);
struct drm_panel { int index; } panel, other_panel;
struct drm_crtc_state { bool active; } crtc_state = { true };
struct mtk_drm_private { void *helper_opt, *pctrl; struct { pthread_mutex_t lock; } commit; } private;
struct device { struct mtk_drm_private *dev_private; } device = { &private };
struct mtk_drm_crtc;
struct drm_crtc { struct drm_crtc_state *state; struct device *dev; struct mtk_drm_crtc *owner; };
struct timer_list { bool initialized, active; void (*callback)(struct timer_list *); };
struct task_struct { int (*entry)(void *); void *ctx; };
/* DRIVER_CONTEXT */
struct mtk_panel_params { int cust_esd_check, esd_check_enable; } params = { 1, 1 };
struct mtk_panel_ext { struct mtk_panel_params *params; } panel_ext = { &params };
struct mtk_ddp_comp { int id; };
struct mtk_dsi { struct mtk_ddp_comp ddp_comp; struct drm_panel *panel; struct mtk_drm_esd_ctx *esd_ctx; };
struct mtk_drm_crtc {
    struct drm_crtc base;
    struct mtk_drm_esd_ctx *esd_ctx;
    struct mtk_panel_ext *panel_ext;
    struct mtk_dsi *dsi;
    bool enabled, recovery_flg;
    pthread_mutex_t lock;
    wait_queue_head_t esd_notice_wq;
    atomic_t esd_notice_status;
    void *mutex[1];
};
#define to_mtk_crtc(c) ((c)->owner)
#define DDP_COMMIT_LOCK(p, ...) mutex_lock(p)
#define DDP_COMMIT_UNLOCK(p, ...) mutex_unlock(p)
#define DDP_MUTEX_LOCK(p, ...) mutex_lock(p)
#define DDP_MUTEX_UNLOCK(p, ...) mutex_unlock(p)
#define mtk_drm_trace_begin(...) do {} while (0)
#define mtk_drm_trace_end(...) do {} while (0)
struct device_node { int unused; } node;
struct pinctrl_state { int unused; } pinstate;
#define current NULL
static unsigned long jiffies;
static bool stop, stop_in_sleep, stop_in_wait, stop_after_recovery;
static bool allocation_error, output_missing, node_missing;
static int mapped_irq = 9, irq_error, pin_lookup_error, pin_select_error, thread_error;
static int node_refs, irq_owned, mapping_owned, allocations, stops, timer_deletes, recoveries, checks;
static int waits, debug_force_esd, cleanups, timer_setups;
static int check_result;
static bool irq_requested;
static atomic_bool race_done;
#define sched_setscheduler host_sched_setscheduler
static int sched_setscheduler(void *task, int policy, const struct sched_param *param) { return 0; }
static bool kthread_should_stop(void) { return stop; }
static void msleep(int period) { assert(period == ESD_CHECK_PERIOD); if (stop_in_sleep) stop = true; }
static void host_wait(wait_queue_head_t *q) { (void)q; if (stop_in_wait || ++waits > 3) stop = true; }
#define wait_event_interruptible(q, condition) (host_wait(&(q)), (condition) ? 0 : -EINTR)
static void timer_setup(struct timer_list *t, void (*cb)(struct timer_list *), int flags)
{
    (void)flags; assert(!t->initialized); t->initialized = true; t->callback = cb; timer_setups++;
}
static void mod_timer(struct timer_list *t, unsigned long at) { (void)at; assert(t->initialized); t->active = true; }
static void del_timer_sync(struct timer_list *t) { assert(t->initialized); t->active = false; timer_deletes++; }
static struct mtk_ddp_comp *mtk_ddp_comp_request_output(struct mtk_drm_crtc *c)
{
    return output_missing ? NULL : &c->dsi->ddp_comp;
}
static int mtk_ddp_comp_get_type(int id) { (void)id; return MTK_DSI; }
static int drm_crtc_index(struct drm_crtc *c) { (void)c; return 0; }
static int mtk_drm_helper_get_opt(void *opts, int opt) { (void)opts; (void)opt; return 1; }
static void mtk_ddp_comp_io_cmd(struct mtk_ddp_comp *comp, void *cmdq, int command, char **compat)
{
    (void)comp; (void)cmdq; assert(command == REQ_ESD_EINT_COMPAT); *compat = "test-panel-te";
}
static struct device_node *of_find_compatible_node(void *from, void *type, const char *compatible)
{
    (void)from; (void)type; assert(!strcmp(compatible, "test-panel-te"));
    if (node_missing) return NULL;
    node_refs++; return &node;
}
static void of_property_read_u32_array(struct device_node *np, const char *name, u32 *ints, size_t count)
{
    assert(np == &node && !strcmp(name, "debounce") && count == 2); memset(ints, 0, count * sizeof(*ints));
}
static int irq_of_parse_and_map(struct device_node *np, int index)
{
    assert(np == &node && index == 0); if (mapped_irq > 0) mapping_owned++; return mapped_irq;
}
static void of_node_put(struct device_node *np) { assert(np == &node && node_refs == 1); node_refs--; }
static void irq_dispose_mapping(int irq) { assert(irq == mapped_irq && mapping_owned == 1); mapping_owned--; }
static int _esd_check_ext_te_irq_handler(int irq, void *data) { return 1; }
static int request_irq(int irq, int (*handler)(int, void *), int flags, const char *name, void *ctx)
{
    (void)name; (void)ctx; assert(irq > 0 && handler && flags == IRQF_TRIGGER_RISING && !irq_owned);
    irq_requested = true;
    if (irq_error) return irq_error;
    irq_owned++; return 0;
}
static void free_irq(int irq, void *ctx) { (void)ctx; assert(irq == mapped_irq && irq_owned == 1); irq_owned--; }
static void disable_irq(int irq) { assert(irq == mapped_irq && irq_owned); }
static struct pinctrl_state *pinctrl_lookup_state(void *pctrl, const char *name)
{
    assert(pctrl && !strcmp(name, "mode_te_te")); return pin_lookup_error ? ERR_PTR(pin_lookup_error) : &pinstate;
}
static int pinctrl_select_state(void *pctrl, struct pinctrl_state *s)
{
    assert(pctrl && s == &pinstate); return pin_select_error;
}
static void *kzalloc(size_t bytes, int flags)
{
    (void)flags; if (allocation_error) return NULL; allocations++; return calloc(1, bytes);
}
static void kfree(void *p) { assert(p && allocations > 0); allocations--; free(p); }
static struct task_struct *kthread_create(int (*entry)(void *), void *ctx, const char *name)
{
    assert(entry && ctx && !strcmp(name, "disp_echk"));
    if (thread_error) return ERR_PTR(thread_error);
    struct task_struct *task = calloc(1, sizeof(*task)); assert(task);
    task->entry = entry; task->ctx = ctx; return task;
}
static void wake_up_process(struct task_struct *task) { assert(task && task->entry); }
static int kthread_stop(struct task_struct *task)
{
    struct mtk_drm_esd_ctx *ctx;
    assert(task && !IS_ERR(task));
    list_for_each_entry(ctx, &touch_recovery_contexts, touch_recovery_node) assert(ctx != task->ctx);
    stops++; free(task); return 0;
}
static int mtk_drm_esd_check(struct drm_crtc *c) { assert(c); checks++; return check_result; }
int mtk_disp_panel_recovery_state(struct drm_panel *p);
static int mtk_drm_esd_recover(struct drm_crtc *c)
{
    assert(mtk_disp_panel_recovery_state(&panel) == 1);
    assert(c); recoveries++; if (stop_after_recovery) stop = true; return 0;
}
static void mtk_disp_mutex_put(void *lock) { (void)lock; assert(!allocations); }
static void drm_crtc_cleanup(struct drm_crtc *c) { assert(!c->owner->esd_ctx); cleanups++; }

/* DRIVER_FUNCTIONS */

static void prepare(struct mtk_drm_crtc *c, struct mtk_dsi *dsi, struct drm_panel *p)
{
    memset(c, 0, sizeof(*c)); memset(dsi, 0, sizeof(*dsi));
    c->base = (struct drm_crtc){ &crtc_state, &device, c };
    c->enabled = true; c->panel_ext = &panel_ext; c->dsi = dsi;
    dsi->panel = p; dsi->ddp_comp.id = DDP_COMPONENT_DSI0;
    assert(!pthread_mutex_init(&c->lock, NULL));
}
static void release(struct mtk_drm_crtc *c)
{
    mtk_disp_chk_recover_deinit(&c->base);
    assert(!c->esd_ctx && !c->dsi->esd_ctx && !node_refs);
    assert(!pthread_mutex_destroy(&c->lock));
}
static void *request_thread(void *unused)
{
    (void)unused;
    while (!atomic_load(&race_done)) {
        int ret = mtk_disp_request_esd_recovery(&panel);
        assert(ret == 0 || ret == -EAGAIN || ret == -ENODEV);
        ret = mtk_disp_panel_recovery_state(&panel);
        assert(ret == 0 || ret == 1 || ret == -ENODEV);
    }
    return NULL;
}
int main(int argc, char **argv)
{
    assert(argc == 2); assert(!pthread_mutex_init(&private.commit.lock, NULL));
    private.pctrl = &private;
    struct mtk_drm_crtc c; struct mtk_dsi dsi; prepare(&c, &dsi, &panel);
    if (!strcmp(argv[1], "faults")) {
        allocation_error = true; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx); allocation_error = false;
        params.cust_esd_check = 0;
        node_missing = true; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx); node_missing = false;
        mapped_irq = 0; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx); mapped_irq = 9;
        irq_error = -EBUSY; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx && !mapping_owned); irq_error = 0;
        pin_lookup_error = -EINVAL; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx && !irq_owned); pin_lookup_error = 0;
        pin_select_error = -EIO; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx && !irq_owned); pin_select_error = 0;
        thread_error = -ENOMEM; mtk_disp_esd_chk_init(&c.base); assert(!c.esd_ctx && !irq_owned); thread_error = 0;
        assert(!allocations && !node_refs && !mapping_owned);
        mtk_disp_esd_chk_init(&c.base); assert(c.esd_ctx && irq_owned && mapping_owned);
        mtk_disp_chk_recover_deinit(&c.base); assert(!irq_owned && !mapping_owned && !allocations);
        params.cust_esd_check = 1; irq_requested = false;
        mtk_disp_esd_chk_init(&c.base); assert(c.esd_ctx && !irq_requested);
    } else if (!strcmp(argv[1], "race")) {
        pthread_t request; assert(!pthread_create(&request, NULL, request_thread, NULL));
        for (int i = 0; i < 100; i++) {
            mtk_disp_esd_chk_init(&c.base); assert(c.esd_ctx);
            mtk_disp_esd_check_switch(&c.base, true);
            mtk_disp_chk_recover_deinit(&c.base);
        }
        atomic_store(&race_done, true); assert(!pthread_join(request, NULL));
    } else {
        assert(mtk_disp_request_esd_recovery(NULL) == -EINVAL);
        assert(mtk_disp_request_esd_recovery(&panel) == -ENODEV);
        mtk_disp_esd_chk_init(&c.base); assert(c.esd_ctx && dsi.esd_ctx == c.esd_ctx);
        assert(mtk_disp_request_esd_recovery(&panel) == -EAGAIN);
        mtk_disp_esd_check_switch(&c.base, true);
        struct mtk_drm_esd_ctx *ctx = c.esd_ctx;
        if (!strcmp(argv[1], "requests")) {
            assert(mtk_disp_request_esd_recovery(&other_panel) == -ENODEV);
            assert(!mtk_disp_request_esd_recovery(&panel));
            assert(!mtk_disp_request_esd_recovery(&panel) && atomic_read(&ctx->touch_recovery_pending) == 1);
            assert(mtk_disp_take_touch_recovery(ctx, &c.base));
            assert(!mtk_disp_take_touch_recovery(ctx, &c.base));
            struct mtk_drm_crtc c2; struct mtk_dsi dsi2; prepare(&c2, &dsi2, &panel);
            mtk_disp_esd_chk_init(&c2.base);
            assert(mtk_disp_request_esd_recovery(&panel) == -EBUSY); release(&c2);
        } else if (!strcmp(argv[1], "dispatch")) {
            assert(!mtk_disp_request_esd_recovery(&panel));
            crtc_state.active = false;
            assert(!mtk_disp_take_touch_recovery(ctx, &c.base) && atomic_read(&ctx->touch_recovery_pending));
            crtc_state.active = true;
            assert(!mtk_drm_esd_testing_process(ctx, true));
            assert(recoveries == 1 && !atomic_read(&ctx->touch_recovery_pending) && checks == 1);
        } else if (!strcmp(argv[1], "panel-state")) {
            assert(mtk_disp_panel_recovery_state(NULL) == -EINVAL);
            assert(mtk_disp_panel_recovery_state(&other_panel) == -ENODEV);
            assert(!mtk_disp_panel_recovery_state(&panel));
            assert(!mtk_disp_request_esd_recovery(&panel));
            /* A queued request is not a failed/recovering panel. */
            assert(!mtk_disp_panel_recovery_state(&panel));
            assert(!mtk_drm_esd_testing_process(ctx, true));
            assert(recoveries == 1 && !mtk_disp_panel_recovery_state(&panel));
            check_result = -EIO;
            assert(!mtk_drm_esd_testing_process(ctx, true));
            assert(recoveries == 1 + ESD_TRY_CNT && mtk_disp_panel_recovery_state(&panel) == 1);
            mtk_disp_esd_check_switch(&c.base, true);
            check_result = 0;
            assert(!mtk_disp_request_esd_recovery(&panel));
            assert(!mtk_drm_esd_testing_process(ctx, true));
            assert(!mtk_disp_panel_recovery_state(&panel));
            struct mtk_drm_crtc c2; struct mtk_dsi dsi2; prepare(&c2, &dsi2, &panel);
            mtk_disp_esd_chk_init(&c2.base);
            assert(mtk_disp_panel_recovery_state(&panel) == -EBUSY); release(&c2);
        } else if (!strcmp(argv[1], "worker")) {
            stop_in_sleep = true; assert(!mtk_drm_esd_check_worker_kthread(ctx));
            assert(!recoveries); stop_in_sleep = false; stop = false;
            stop_in_wait = true; assert(!mtk_drm_esd_check_worker_kthread(ctx));
            assert(!ctx->esd_timer.active && !recoveries); stop_in_wait = false; stop = false;
            ctx->chk_en = 0; stop_in_sleep = true;
            assert(!mtk_drm_esd_check_worker_kthread(ctx));
            ctx->chk_en = 1; stop_in_sleep = false; stop = false;
            assert(!mtk_disp_request_esd_recovery(&panel)); stop_after_recovery = true;
            assert(!mtk_drm_esd_check_worker_kthread(ctx) && recoveries == 1);
            assert(timer_setups == 1);
        } else {
            assert(!strcmp(argv[1], "destroy"));
            mtk_drm_crtc_destroy(&c.base); assert(cleanups == 1 && stops == 1 && !allocations);
            assert(mtk_disp_request_esd_recovery(&panel) == -ENODEV);
        }
    }
    release(&c);
    assert(!allocations && !node_refs && !irq_owned && !mapping_owned);
    assert(touch_recovery_contexts.next == &touch_recovery_contexts);
    assert(!pthread_mutex_destroy(&private.commit.lock));
    puts("PASS actual MTK request/worker/IRQ/CRTC lifetime paths");
    return 0;
}
