#include "mdp-resource-owner-host.h"

extern struct cmdqMDPFuncStruct mdp_funcs;
extern fixture_resource_setter cmdqMdpSetResourceCallback;
void mdp_set_resource_callback(enum cmdq_event, fixture_resource_cb, fixture_resource_cb);
void mdp_dummy_set_resource_callback(enum cmdq_event, fixture_resource_cb, fixture_resource_cb);
void mtk_drm_register_share_sram_callback(struct drm_crtc *);
void mtk_drm_unregister_share_sram_callback(struct drm_crtc *);
s32 _acquire_wrot_resource(enum cmdq_event);
s32 _release_wrot_resource(enum cmdq_event);

static int real_calls, dummy_calls;
static enum cmdq_event last_event;
static fixture_resource_cb last_available, last_release;

static void real_sink(enum cmdq_event event, fixture_resource_cb available,
		      fixture_resource_cb release)
{
	real_calls++;
	last_event = event;
	last_available = available;
	last_release = release;
}

static void dummy_sink(enum cmdq_event event, fixture_resource_cb available,
		       fixture_resource_cb release)
{
	dummy_calls++;
	last_event = event;
	last_available = available;
	last_release = release;
}

s32 _acquire_wrot_resource(enum cmdq_event event) { return (s32)event; }
s32 _release_wrot_resource(enum cmdq_event event) { return -(s32)event; }

int main(int argc, char **argv)
{
	assert(argc == 2);
	mdp_funcs.cmdqMdpSetResourceCallback = real_sink;
	cmdqMdpSetResourceCallback = dummy_sink;
	if (!strcmp(argv[1], "forward")) {
		mdp_set_resource_callback(FIXTURE_OTHER_RESOURCE,
			_acquire_wrot_resource, _release_wrot_resource);
		assert(real_calls == 1 && dummy_calls == 0);
		assert(last_event == FIXTURE_OTHER_RESOURCE);
		assert(last_available == _acquire_wrot_resource && last_release == _release_wrot_resource);
		mdp_dummy_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0,
			_release_wrot_resource, _acquire_wrot_resource);
		assert(real_calls == 1 && dummy_calls == 1);
		assert(last_event == CMDQ_SYNC_RESOURCE_WROT0);
		assert(last_available == _release_wrot_resource && last_release == _acquire_wrot_resource);
	} else if (!strcmp(argv[1], "unregister")) {
		mdp_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0, NULL, NULL);
		mdp_dummy_set_resource_callback(FIXTURE_OTHER_RESOURCE, NULL, NULL);
		assert(real_calls == 1 && dummy_calls == 1);
		assert(last_event == FIXTURE_OTHER_RESOURCE && !last_available && !last_release);
	} else if (!strcmp(argv[1], "display")) {
		struct drm_crtc crtc = { 0 };
		mtk_drm_register_share_sram_callback(&crtc);
		assert(real_calls == 1 && dummy_calls == 0);
		assert(last_event == CMDQ_SYNC_RESOURCE_WROT0);
		assert(last_available == _acquire_wrot_resource && last_release == _release_wrot_resource);
		mtk_drm_register_share_sram_callback(&crtc);
		assert(real_calls == 1 && dummy_calls == 0);
		mtk_drm_unregister_share_sram_callback(&crtc);
		assert(real_calls == 2 && dummy_calls == 0 && !last_available && !last_release);
		mtk_drm_unregister_share_sram_callback(&crtc);
		assert(real_calls == 2 && dummy_calls == 0);
	} else if (!strcmp(argv[1], "no-real-callback")) {
		mdp_funcs.cmdqMdpSetResourceCallback = NULL;
		mdp_set_resource_callback(CMDQ_SYNC_RESOURCE_WROT0,
			_acquire_wrot_resource, _release_wrot_resource);
		assert(!real_calls && !dummy_calls);
	} else {
		return 2;
	}
	return 0;
}
