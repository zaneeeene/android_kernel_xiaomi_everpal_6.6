#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define NVT_ERR(...) do {} while (0)
#define DDPFUNC(...) do {} while (0)
#define NOTIFY_DONE 0
#define NOTIFY_OK 1
#define NOTIFY_STOP_MASK 0x8000
#define container_of(p, t, field) ((t *)((char *)(p) - offsetof(t, field)))
struct device { int unused; };
struct spi_device { struct device dev; };
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
struct nvt_ts_data {
    struct spi_device *client;
    struct notifier_block disp_notifier;
    pthread_mutex_t display_lock;
    bool disp_registered;
    unsigned int tp_to_lcd;
};
static struct spi_device spi;
static struct nvt_ts_data state = { .client = &spi, .display_lock = PTHREAD_MUTEX_INITIALIZER };
static bool bTouchIsAwake = true;
static struct chain {
    pthread_rwlock_t lock;
    struct notifier_block *head;
} disp_notifier_list = { PTHREAD_RWLOCK_INITIALIZER, NULL };
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t condition = PTHREAD_COND_INITIALIZER;
static bool hold_callback, in_callback, unregister_entered, unregister_done, release_callback;
static int register_error, transition_error, suspend_calls, resume_calls, unregister_calls;

static void mutex_lock(pthread_mutex_t *lock) { assert(!pthread_mutex_lock(lock)); }
static void mutex_unlock(pthread_mutex_t *lock) { assert(!pthread_mutex_unlock(lock)); }
static void reinit_completion(unsigned int *completion) { (*completion)++; }
static int notifier_from_errno(int error) { return error ? NOTIFY_STOP_MASK | (NOTIFY_OK - error) : NOTIFY_OK; }
static int nvt_ts_suspend(struct device *dev)
{
    assert(dev == &spi.dev); suspend_calls++;
    mutex_lock(&gate);
    in_callback = true; pthread_cond_broadcast(&condition);
    while (hold_callback && !release_callback) pthread_cond_wait(&condition, &gate);
    mutex_unlock(&gate);
    if (!transition_error) bTouchIsAwake = false;
    return transition_error;
}
static int nvt_ts_resume(struct device *dev)
{
    assert(dev == &spi.dev); resume_calls++;
    if (!transition_error) bTouchIsAwake = true;
    return transition_error;
}
static int blocking_notifier_chain_register(struct chain *chain, struct notifier_block *nb)
{
    if (register_error) return register_error;
    assert(!pthread_rwlock_wrlock(&chain->lock)); assert(!chain->head);
    chain->head = nb; assert(!pthread_rwlock_unlock(&chain->lock)); return 0;
}
static int blocking_notifier_chain_unregister(struct chain *chain, struct notifier_block *nb)
{
    mutex_lock(&gate); unregister_entered = true; pthread_cond_broadcast(&condition); mutex_unlock(&gate);
    assert(!pthread_rwlock_wrlock(&chain->lock)); assert(chain->head == nb);
    chain->head = NULL; unregister_calls++;
    assert(!pthread_rwlock_unlock(&chain->lock));
    mutex_lock(&gate); unregister_done = true; pthread_cond_broadcast(&condition); mutex_unlock(&gate);
    return 0;
}
static int blocking_notifier_call_chain(struct chain *chain, unsigned long event, void *data)
{
    assert(!pthread_rwlock_rdlock(&chain->lock));
    int ret = chain->head ? chain->head->notifier_call(chain->head, event, data) : NOTIFY_DONE;
    assert(!pthread_rwlock_unlock(&chain->lock)); return ret;
}
static int nvt_mtk_display_callback(struct notifier_block *, unsigned long, void *);

/* DRIVER_CONSTANTS */
/* DRIVER_FUNCTIONS */

static void *notify_thread(void *unused)
{
    (void)unused; int blank = MTK_DISP_BLANK_POWERDOWN;
    assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &blank) == NOTIFY_OK); return NULL;
}
static void *remove_thread(void *unused)
{
    (void)unused; nvt_mtk_display_unregister(&state); return NULL;
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    int off = MTK_DISP_BLANK_POWERDOWN, on = MTK_DISP_BLANK_UNBLANK;
    if (!strcmp(argv[1], "events")) {
        assert(nvt_mtk_display_register(&state) == 0 && state.disp_registered);
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EVENT_FOR_TOUCH, (void *)1) == NOTIFY_DONE);
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EVENT_BLANK, NULL) == NOTIFY_DONE);
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &on) == NOTIFY_DONE);
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EVENT_BLANK, &off) == NOTIFY_DONE);
        for (int i = 0; i < 3; i++) {
            assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &off) == NOTIFY_OK);
            assert(!bTouchIsAwake && suspend_calls == i + 1);
            assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &off) == NOTIFY_OK);
            assert(suspend_calls == i + 1);
            assert(mtk_disp_notifier_call_chain(MTK_DISP_EVENT_BLANK, &on) == NOTIFY_OK);
            assert(bTouchIsAwake && resume_calls == i + 1 && state.tp_to_lcd == (unsigned int)i + 1);
            assert(mtk_disp_notifier_call_chain(MTK_DISP_EVENT_BLANK, &on) == NOTIFY_OK);
            assert(resume_calls == i + 1);
        }
        nvt_mtk_display_unregister(&state); nvt_mtk_display_unregister(&state);
        assert(!state.disp_registered && unregister_calls == 1);
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &off) == NOTIFY_DONE);
    } else if (!strcmp(argv[1], "errors")) {
        register_error = -ENOMEM;
        assert(nvt_mtk_display_register(&state) == -ENOMEM && !state.disp_registered);
        nvt_mtk_display_unregister(&state); assert(!unregister_calls);
        register_error = 0; assert(!nvt_mtk_display_register(&state));
        transition_error = -EIO;
        assert(mtk_disp_notifier_call_chain(MTK_DISP_EARLY_EVENT_BLANK, &off) == notifier_from_errno(-EIO));
        assert(bTouchIsAwake);
        nvt_mtk_display_unregister(&state); assert(unregister_calls == 1);
    } else {
        assert(!strcmp(argv[1], "drain"));
        assert(!nvt_mtk_display_register(&state)); hold_callback = true;
        pthread_t notify, remove;
        assert(!pthread_create(&notify, NULL, notify_thread, NULL));
        mutex_lock(&gate);
        while (!in_callback) pthread_cond_wait(&condition, &gate);
        mutex_unlock(&gate);
        assert(!pthread_create(&remove, NULL, remove_thread, NULL));
        mutex_lock(&gate);
        while (!unregister_entered) pthread_cond_wait(&condition, &gate);
        assert(!unregister_done);
        release_callback = true; pthread_cond_broadcast(&condition); mutex_unlock(&gate);
        assert(!pthread_join(notify, NULL)); assert(!pthread_join(remove, NULL));
        assert(unregister_done && unregister_calls == 1 && !state.disp_registered);
    }
    puts("PASS display dispatch/ownership"); return 0;
}
