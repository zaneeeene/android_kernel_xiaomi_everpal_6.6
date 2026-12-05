# Display safety and CCU/LPM source review

These corrections apply to disposable checkouts of the attributed BSP import
`4d671a384c087dd68f83b20ea251570c43b4ef27`. They preserve driver selections,
export names, structure layouts and userspace interfaces. Host checks pass;
full ARM64 compilation of these additional corrections remains pending.

## Display error guard and malformed logging

`patches/bsp-display-safety.patch` changes two implementation files:

- In `vendor/oplus/kernel_device_modules-6.6/drivers/gpu/drm/oplus/oplus_adfr.c`,
  `oplus_adfr_send_auto_mode_dcs()` has an unbraced callback-validity check.
  Its following `return -1` runs unconditionally, so valid requests cannot
  reach command creation or `SET_AUTO_MODE`. Braces confine that return to
  invalid output-component/callback cases. Existing power/doze checks,
  command sequencing, allocation failure and return behavior are retained.
- In that file's TE-status log, seven `%u` fields receive six arguments. The
  obsolete `fakeframe` label consumes the idle-mode argument and the final
  conversion reads an absent argument. Remove the obsolete field: all six
  remaining labels match the six existing arguments. The retained parameter
  structure has no fakeframe member.
- Four auto-mode/multite log calls include `ctrl:%d` without an argument or
  local `ctrl` value. Remove that unsupported prefix and preserve their
  explicit on/off message.
- In `mtk_disp_aal.c`, two error calls contain an extra `%s` without an
  argument. Remove it; the actual `AALERR` macro already adds `__func__`.

All seven missing-format-argument warning sites from run 9 are covered. No
warning option is changed. Other type-format, stack-frame and compiler warnings
remain unresolved. No claim that the next complete build is warning-free follows.

`scripts/test-bsp-display-safety.py` passes five host checks:

1. Verify the three retained source/header Git blobs and the exact patch scope.
2. Compile the seven actual patched log statements through the retained AAL
   and ADFR macros with `-Werror -Wformat=2`, then verify output values/labels.
3. Confirm the original seven calls fail the same compiler format check.
4. Compile and execute the actual patched auto-mode function with observation
   services: disabled/dozing output, absent component/function/callback,
   both enable values and frame paths, allocation failure and video-mode return.
5. Confirm the original function fails the valid-command-path control.

The guard fixture suppresses logging only inside its temporary host translation
unit so it can isolate control flow; a separate test compiles actual log macros
and statements. Its negative-control compile permits the original misleading
indentation warning. These test-only choices do not reach any kernel source or
build flags. Kernel services are simulated only inside the test. Panel support,
callback lifetime, command-queue error handling and real display behavior remain
unverified; K16A panel integration and Xiaomi touchfeature are still missing.

Exact sources, blob identities, host output and hashes are retained in
`evidence/display-format-audit/`. The symlinked OPPO source is patched at its
tracked vendor path, not through the relocated `drivers/gpu/drm/oplus` link.

## CCU phandle reference lifetime

The normal and MSSV implementations of `mtk_ccu_get_pdev()` both acquire a node
reference with `of_parse_phandle()`. They release it when device lookup fails
but leak it on success. The pinned ACK header explicitly requires a node put;
`of_find_device_by_node()` separately acquires a platform-device reference.

`patches/bsp-ccu-node-lifetime.patch` moves the existing node put immediately
after device lookup in both implementations. Each parsed node is released once
on success or lookup failure. The returned device reference is preserved for
the caller; putting it before return would invalidate the ownership handoff.
All callers still need review for corresponding device-reference release and
provider/remove synchronization. This patch does not resolve those contracts.

`scripts/test-bsp-ccu-lifetime.py` passes three host checks: verify all retained
BSP/ACK Git blobs and exact two-file patch scope; execute both actual corrected
CCU functions through the actual ACK `of_parse_phandle()` and
`of_find_device_by_node()` wrappers; and demonstrate that both original CCU
functions leak the successful phandle reference. Underlying parser/bus services
are test observations. Scenarios include absent phandles, failed device lookup
and 100 successful calls per implementation, preserving the caller's returned
device reference. This is not OF overlay, concurrency or hardware validation.

## CCU export/provider blockers

Both `mtk_ccu` and `mtk_ccu_mssv` are selected by the same `MTK_CCU_RPROC` Kbuild
gate. Run 9 records five shared exports, including two differing-CRC names.
Both implementations match `mediatek,ccu_rproc`, `mediatek,ccucammain` and
`mediatek,ccu_rproc1`; both use `ccu_rproc` as a device-name constant. A symbol
rename alone would leave driver/probe and firmware ownership unresolved.

The imported MSSV `mtk_ccu_rproc_ipc_send()` body simply returns success without
sending a message. This is an existing upstream/BSP body, not an introduced
fallback. It is not accepted as everpal functionality. The normal implementation
contains the real IPC transport; shared CRCs for this export do not make the
implementations equivalent. Do not let link order silently select that body.
The stock required configuration selects legacy `MTK_CCU`; matching that path,
camera consumers and firmware to 6.6 still requires investigation. Neither CCU
implementation is declared safe to package or load by this review.

## LPM callback and configuration blockers

The normal debug v1 callback structure has four members; v2 has an additional
`lpm_log_common_status` callback. Both export `lpm_dbg_plat_ops_register` and
its CRC differs. The MT6833 legacy logger provides the four-member callbacks
and calls the shared registration name. Review the complete ELF imports and
source consumers before assigning ownership or changing any module ABI.

The imported `MTK_LPM_MT6833` Kconfig entry resides in `lpm_legacy` but depends
on `MTK_LOW_POWER_MODULE`; the platform debug Kbuild actually gates its module
with `MTK_LPM_LEGACY`. Several neighboring legacy-platform entries have the
same inconsistent dependency. The diagnostic currently selects both top-level
families and links `mtk-lpm`, both newer debug v1/v2 modules, `mtk-lpm-legacy`,
the MT6833 legacy debug module, and the legacy common-v1 debug module. This is
a source-level mismatch to investigate against actual device Kconfig
resolution and all power-management consumers before changing selections.
No LPM feature or alternative was disabled by these safety patches.

The 36 retained BSP source/build/header files, two ACK reference files and
their Git blob manifests are in `evidence/platform-export-audit/`. This is a
targeted source subset, not the complete caller graph. Complete runner source
and ELF scans remain necessary. Run-9 duplicate-export counts stay historical;
these lifetime/logging repairs do not claim any collision reduction.
