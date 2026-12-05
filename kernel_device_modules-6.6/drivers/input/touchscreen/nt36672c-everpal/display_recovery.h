/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _EVERPAL_DISPLAY_RECOVERY_H
#define _EVERPAL_DISPLAY_RECOVERY_H
struct drm_panel;
/* Implemented by the genuine patched MTK display-recovery worker. */
int mtk_disp_request_esd_recovery(struct drm_panel *panel);
#endif
