// SPDX-License-Identifier: GPL-2.0
/*
* Copyright (c) 2021 MediaTek Inc.
*/

/* mtk_drm_lowpower.c, original lines 30-32. */
#ifdef SHARE_WROT_SRAM
#include "cmdq_helper_ext.h"
#endif

/* mtk_drm_lowpower.c, original lines 173-193. */
void mtk_drm_register_share_sram_callback(struct drm_crtc *crtc)
{
	if (!register_share_sram) {
		/* 1. register call back first */
		DDPINFO("%s mdp_set_resource_callback\n", __func__);
		mdp_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0,
				_acquire_wrot_resource, _release_wrot_resource);
		register_share_sram = 1;
		is_wrot_sram_available = 1;
	}
}

void mtk_drm_unregister_share_sram_callback(struct drm_crtc *crtc)
{
	if (register_share_sram) {
		/* 1. register call back first */
		DDPINFO("%s mdp_set_resource_callback\n", __func__);
		mdp_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0, NULL, NULL);
		register_share_sram = 0;
	}
}
