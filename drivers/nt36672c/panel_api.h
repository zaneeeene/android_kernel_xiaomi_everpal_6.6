/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef EVERPAL_NVT_PANEL_API_H
#define EVERPAL_NVT_PANEL_API_H

struct drm_panel;

/* Sleepable, panel-matched APIs; -ENODEV before publication/after removal. */
int nvt_panel_gesture_enabled(struct drm_panel *panel);
int nvt_panel_bootloader_reset(struct drm_panel *panel);
int nvt_panel_vdd_recover(struct drm_panel *panel);

#endif
