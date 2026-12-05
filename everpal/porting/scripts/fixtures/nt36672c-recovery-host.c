#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define NVT_TOUCH_ESD_CHECK_PERIOD 1500
#define NVT_DUMP_PARTITION 0
#define RESET_STATE_INIT 0xa0
#define unlikely(value) (value)
#define NVT_ERR(...) do {} while (0)
struct work_struct { int unused; };
struct drm_panel { int unused; } panel;
static struct drm_panel *active_panel = &panel;
static struct { int lock; } device, *ts = &device;
static struct { char *BOOT_UPDATE_FIRMWARE_NAME; } parnel = { "stock-panel-fw.bin" };
static struct { const uint8_t *data; unsigned int size; } firmware, *fw_entry = &firmware;
static struct work_struct nvt_esd_check_work;
static void *nvt_esd_check_wq = &nvt_esd_check_work;
static unsigned long jiffies = 2000, irq_timer;
static uint8_t esd_check = true, esd_retry;
static unsigned long start, end;
static bool cascade_2nd_header_info, crc_bad = true;
static int request_result, requests, reloads, queued, lock_depth;
static int writes, write_error, reset_error, dma_error, crc_reads;
static struct drm_panel *requested_panel;

static unsigned int jiffies_to_msecs(unsigned long time) { return time; }
static unsigned long msecs_to_jiffies(unsigned int time) { return time; }
static unsigned long ktime_get(void) { return jiffies++; }
static void mutex_lock(int *lock) { (void)lock; assert(!lock_depth++); }
static void mutex_unlock(int *lock) { (void)lock; assert(lock_depth-- == 1); }
static int mtk_disp_request_esd_recovery(struct drm_panel *p)
{
    requests++; requested_panel = p;
    return p ? request_result : -EINVAL;
}
static int nvt_update_firmware(char *name)
{
    assert(lock_depth == 1 && name == parnel.BOOT_UPDATE_FIRMWARE_NAME);
    reloads++; return -EIO;
}
static void queue_delayed_work(void *queue, struct work_struct *work, unsigned long delay)
{
    assert(queue == nvt_esd_check_wq && work == &nvt_esd_check_work);
    assert(delay == NVT_TOUCH_ESD_CHECK_PERIOD && !lock_depth); queued++;
}
static void nvt_bootloader_reset(void) {}
static void nvt_set_bld_hw_crc(void) {}
static void nvt_tx_auto_copy_mode(void) {}
static int nvt_write_firmware(const uint8_t *data, unsigned int size)
{
    assert(data == fw_entry->data && size == fw_entry->size);
    writes++; return write_error;
}
static int nvt_check_spi_dma_tx_info(void) { return dma_error; }
static void nvt_bld_crc_enable(void) {}
static void nvt_fw_crc_enable(void) {}
static void nvt_boot_ready(void) {}
static int nvt_check_fw_reset_state(int state) { assert(state == RESET_STATE_INIT); return reset_error; }
static void nvt_read_bld_hw_crc(void) { crc_reads++; }
static int nvt_check_crc_done_ilm_err(void) { return crc_bad; }

/* DRIVER_FUNCTIONS */

static void tick(void)
{
    jiffies += NVT_TOUCH_ESD_CHECK_PERIOD + 1;
    nvt_esd_check_func(NULL);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    assert(active_panel == &panel);
    if (!strcmp(argv[1], "idle")) {
        esd_check = false; tick();
        esd_check = true; irq_timer = jiffies; nvt_esd_check_func(NULL);
        jiffies += NVT_TOUCH_ESD_CHECK_PERIOD; nvt_esd_check_func(NULL);
        assert(!requests && !reloads && queued == 3);
    } else if (!strcmp(argv[1], "retry")) {
        tick(); assert(reloads == 1 && esd_retry == 1 && esd_check);
        tick(); assert(reloads == 2 && esd_retry == 2 && esd_check);
        tick();
#if NVT_TOUCH_ESD_DISP_RECOVERY
        assert(requests == 1 && requested_panel == active_panel);
        assert(!esd_check && !esd_retry && reloads == 2);
#else
        assert(!requests && esd_check && esd_retry == 3 && reloads == 3);
#endif
        assert(queued == 3);
    } else if (!strcmp(argv[1], "unavailable")) {
        int errors[] = {-ENODEV, -EAGAIN, -EBUSY};
        esd_retry = 2;
        for (unsigned int i = 0; i < sizeof(errors) / sizeof(errors[0]); i++) {
            request_result = errors[i]; tick();
            assert(esd_check);
#if NVT_TOUCH_ESD_DISP_RECOVERY
            assert(esd_retry == 2 && requests == (int)i + 1 && !reloads);
#endif
        }
#if NVT_TOUCH_ESD_DISP_RECOVERY
        active_panel = NULL; tick(); assert(esd_check && esd_retry == 2);
        active_panel = &panel; request_result = 0; tick();
        assert(requests == 5 && !esd_check && !esd_retry && !reloads);
#else
        assert(!requests && reloads == 3);
#endif
    } else if (!strcmp(argv[1], "firmware")) {
        write_error = -ENOSPC; request_result = -EAGAIN;
        assert(nvt_download_firmware_hw_crc() == -ENOSPC);
        assert(writes == 3 && crc_reads == 1);
#if NVT_TOUCH_ESD_DISP_RECOVERY
        assert(requests == 1 && requested_panel == active_panel);
#endif
        requests = writes = 0; write_error = 0; reset_error = -ETIMEDOUT; crc_bad = false;
        assert(nvt_download_firmware_hw_crc() == -ETIMEDOUT);
        assert(writes == 3 && !requests);
        requests = writes = 0; reset_error = 0; cascade_2nd_header_info = true; dma_error = -EIO;
        assert(nvt_download_firmware_hw_crc() == -EIO);
        assert(writes == 3 && !requests);
        writes = 0; dma_error = 0;
        assert(!nvt_download_firmware_hw_crc() && writes == 1 && !requests);
        assert(end >= start);
    } else {
        return 2;
    }
    puts("actual touchscreen recovery checks passed");
    return 0;
}
