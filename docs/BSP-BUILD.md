# MT6833 diagnostic build evidence

## Run 46518787870

[Run 46518787870](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46518787870)
used unmodified staging branch revision
`4d671a384c087dd68f83b20ea251570c43b4ef27`, plus audited disposable-checkout
link repairs from orchestration `2f29d2644f866340cfd77a435f63620bb78b8606`.
Its overall result is **failure**.

The configuration completed after 43 link repairs. Three links remain unresolved:
two refer to external build-tool prebuilts, and one refers to an absent OPPO
device-tree source directory. The trace_sched_assist header resolved through a
repaired parent link. Exact link targets and changes are in
`evidence/bsp-diagnostics-3/layout-repairs.json` and `layout-repairs.patch`.

| Phase | Outcome | Evidence |
| --- | --- | --- |
| Configuration | Completed | config.log, requested.config, resolved.config |
| Everpal coverage | Failed: ten mismatched entries | everpal-coverage.log |
| Kernel Image and core modules | Completed, including vmlinux, BTF, Image and core module links | build-kernel.log |
| MediaTek device modules (`M=kernel_device_modules-6.6`) | Failed during compilation, before complete modpost/link | build-device-modules.log |

All evidence paths in that table are under `evidence/bsp-diagnostics-3/`.
The full Actions step log is `evidence/bsp-diagnostics-46518787870.log`.
The workflow did not retain the Image or vmlinux binaries; the compiler log
establishes completion of this phase. Device modules are built separately by the
vendor Kbuild when DEVICE_MODULES_ALLOW_BUILTIN is disabled. A successful first
phase therefore does not establish a complete BSP build.

Missing everpal coverage includes SC8551, LN8000, DS28E16, both K16A panels,
Xiaomi touchfeature, exact touch and camera lists, SIA8109 and AW87xxx. The
diagnostic configuration has not been changed to hide these mismatches.

## Compiler failures and corrections

The following corrections are staged in `patches/bsp-build-paths.patch` and
`scripts/build-bsp.sh`. They retain all selected drivers and implementation
logic. The full build result after these changes remains unverified.

| Compiler failure | Cause and correction |
| --- | --- |
| Charger cannot find mt-plat/mtk_boot_common.h and tcpci.h | Include directories still refer to kernel_device_modules beside the kernel root. Use DEVICE_MODULES_PATH. |
| DMA boost pool cannot find mtk_page_pool.h | A relative include traverses a symlink to a vendor source location. Include by name through the real device-module heap directory. |
| SLC sources cannot find gpufreq_v2.h and QoS headers | Relative paths assume a different source layout. Use named headers with explicit device-module GPU/QoS include directories. |
| Camera clang invocation contains literal imgsensor_isp6s_mon-objs and += | A dangling continuation absorbs an object-list assignment into ccflags-y. Separate assignments and qualify camera_hw/imgsensor_cfg_table.o. |
| Cross-scheduler cannot find vhost.h | Its Makefile expects KERNEL_SRC, which the diagnostic command had not supplied. Pass the actual kernel root. |

`git apply --check` is required before applying the source patch. The resulting
full Git diff is saved as build-repairs.patch, alongside the link-only patch.
The patch was checked against exact source excerpts, and a GNU make check
verified the corrected camera flags and object list independently.

The next run also records phase exit codes and Image presence in
phase-results.json. Coverage remains a failing phase until all required target
symbols and exact hardware lists are satisfied.

## Open compiler blockers

- Camera CONFIG_MACH_CAMERA_MT6833 is unset in the resolved diagnostic config.
  Its Makefile uses that selector to choose MT6833 platform paths. The fallback
  seninf directory lacks seninf_impl.c, and its object list also names an invalid
  ../../common path. Confirm the intended camera Kconfig and source layout before
  modifying platform selection. Do not replace the target's exact sensor list
  with the OPPO diagnostic sensors.
- Nanohub references ID_PALM_DETECT, ID_BACK_TAP_DETECT and ID_ROTATION_DETECT
  without matching definitions. Establish their ABI against the matching SCP
  firmware/header sources; inventing numeric IDs or accepting clang's suggested
  unrelated enum names would change sensor semantics.
- The source path fixes may expose further API, warning or linkage failures.
  None has been declared fixed by a patch application check alone.
- Vendor, GPU and connectivity coverage, full module symbols/signatures and
  actual everpal device trees remain incomplete.

The diagnostics preserve the original attributed BSP import. They are not a
bootable everpal release or evidence of device runtime compatibility.
