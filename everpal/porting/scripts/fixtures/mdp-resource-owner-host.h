/* Synthetic types and observability for the actual MDP forwarding functions. */
#ifndef EVERPAL_MDP_RESOURCE_HOST_H
#define EVERPAL_MDP_RESOURCE_HOST_H
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef int32_t s32;
enum cmdq_event { CMDQ_SYNC_RESOURCE_WROT0 = 123, FIXTURE_OTHER_RESOURCE = 456 };
typedef s32 (*fixture_resource_cb)(enum cmdq_event);
typedef void (*fixture_resource_setter)(enum cmdq_event, fixture_resource_cb,
				       fixture_resource_cb);
struct cmdqMDPFuncStruct {
	fixture_resource_setter cmdqMdpSetResourceCallback;
};
struct dpc_funcs {
	void (*dpc_dc_force_enable)(bool);
	void (*dpc_vidle_power_keep)(void);
	void (*dpc_vidle_power_release)(void);
};
enum mtk_dpc_version { FIXTURE_DPC_VERSION };
struct drm_crtc { int unused; };

#define FIXTURE_EXPORT(symbol) const char __ksymtab_##symbol[] = #symbol
#define EXPORT_SYMBOL(symbol) FIXTURE_EXPORT(symbol)
#define EXPORT_SYMBOL_GPL(symbol) EXPORT_SYMBOL(symbol)
#define MODULE_DESCRIPTION(text)
#define MODULE_AUTHOR(text)
#define MODULE_LICENSE(text)
#define DDPINFO(...) do { } while (0)
#endif
