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

The following corrections are recorded in `patches/bsp-build-paths.patch` and
`scripts/build-bsp.sh`. They retain all selected drivers and implementation
logic. Run 46527242016 cleared these compiler errors; the full device-module
build still failed at the separate camera-selector and Nanohub issues.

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

Subsequent runs also record phase exit codes and Image presence in
phase-results.json. Coverage remains a failing phase until all required target
symbols and exact hardware lists are satisfied.

## Follow-up validation

[Run 46527242016](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46527242016)
tested the header/build-path patch and phase-result recording at orchestration
`db9978d82984b26ce1633220dab3e8b22609e9e5`. Its overall result is **failure**.
It predates the camera-selector and Nanohub guard changes below; do not count it
as validation of those changes.

`evidence/bsp-diagnostics-4/phase-results.json` records coverage exit 1,
kernel/core-module exit 0, device-module exit 2 and Image present. Its device
module log no longer reports the repaired charger, DMA boost-pool, SLC or
cross-scheduler missing headers, nor the malformed clang arguments. It contains
seven remaining compiler/make error lines: two missing camera fallback objects,
three undefined Nanohub IDs and two duplicate-case follow-on diagnostics. The
coverage check still reports the same ten target configuration mismatches.
Logs, resolved configuration and exact repair patches are preserved under that
evidence directory, with the Actions step log alongside it.

[Run 46531919152](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46531919152)
now tests orchestration `ae8768df0243e104e0c9735a4472016b16223c6b`, including
the camera selector, Nanohub guards and host regression checks below. Its
completion watcher is active; the full compilation result remains pending.

Further investigation preserved pinned source excerpts and blob IDs under
`evidence/bsp-platform-audit/`, with a source manifest in sources.json.

- The camera Kconfig declares MACH_CAMERA_MT6833, but the published overlay does
  not set it. Both camera Makefiles test for y, then select mt6853 with derived
  platform mt6833 and project k6833v1_64. The existing camera_hw_mt6833 and
  seninf_mt6833 directories contain their implementation files. The additional
  `configs/mt6833-diagnostic.config` enables that selector explicitly. Host GNU
  make checks confirm selection of both real implementation objects and removal
  of the invalid fallback seninf object paths. The OPPO diagnostic sensor list
  remains diagnostic; the required everpal list remains unchanged.
- The Nanohub IDs are present in hf_sensor_type.h **only inside**
  CONFIG_OPLUS_FEATURE_SENSOR_ALGORITHM. The switch cases lacked that guard,
  while the diagnostic config leaves the feature disabled. The additional
  `patches/bsp-nanohub-feature-guards.patch` matches those cases to their existing
  header condition. No enum values or Kconfig feature selections change. When
  the feature is enabled all three cases remain available. The standard gesture
  cases remain available in both configurations.

`TMPDIR=<temporary-directory> python3 scripts/test-bsp-platform.py` applies both
patches to pinned excerpts, reproduces the original disabled-feature compiler
failure, verifies event payloads with the feature enabled/disabled, and exercises
actual camera Makefile selection. All three host tests passed. A subsequent
runner build must still compile the full affected source with Android clang.

## Open integration blockers

- Compiled enum comparison finds seven differences among 114 shared constants
  between the BSP header with the OPPO algorithm disabled and the Xiaomi stock
  header. In particular ID_OIS is 72 versus 74, ID_GYRO_SECONDARY is 73 versus
  75, and SENSOR_TYPE_ELLIPTIC_FUSION is 120 versus 77. Stock also defines a
  secondary SAR sensor that this BSP header lacks. The report is
  `evidence/bsp-platform-audit/sensor-enum-comparison.json`, reproducible with
  `TMPDIR=<temporary-directory> python3 scripts/compare-sensor-enums.py`.
  Establish mappings, event layouts and sensor limits against the actual everpal
  SCP firmware and vendor HAL. The compile guard does not resolve that ABI.
- Camera selector checks establish source selection, not everpal sensor, EEPROM,
  power sequence, GPIO, firmware or HAL compatibility. The actual everpal camera
  variants still require implementation and validation.
- The camera-selector and Nanohub changes may expose further API, warning or
  linkage failures. Host checks alone do not validate the complete modules.
- Vendor, GPU and connectivity coverage, full module symbols/signatures and
  actual everpal device trees remain incomplete.

The diagnostics preserve the original attributed BSP import. They are not a
bootable everpal release or evidence of device runtime compatibility.
