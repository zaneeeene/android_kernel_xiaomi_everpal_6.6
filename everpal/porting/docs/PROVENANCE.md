# Camellia BSP provenance audit

The authoritative Camellia repository is
https://github.com/SantiPT007/kernel_xiaomi_mt6833, branch `camellia-6.6`,
pinned at `24cc801b33e079197e4014aa82d426a53499e505`.
GitHub reports its BSP import `7c0fc6f3b7e43c5672aa615edd4467b452a9f0d6`
as an ancestor, 140 commits behind that tip. Its direct parent is ALPS commit
`1011832d18b5cd44a9d76449f1b61637bbec42ce`.

## Kernel source

Compared against OPPO kernel commit
`90ec041f3559aa0900f08d54e01d871392bb2f18`, all 76 root entries other than
`tools` have identical Git object IDs and modes. All original entries under
`tools` also match; Santi's import adds `tools/bazel` from the modules layout.
This verifies the original kernel content and file modes using Git tree hashes,
without downloading the full tree locally.

## MediaTek modules

Compared against OPPO modules commit
`fd665efc22338844f8331b71eb3c775f563029f9`:

- `kernel/kernel_device_modules-6.6` matches imported
  `kernel_device_modules-6.6` exactly, including all descendants and modes.
- `kernel/build` matches imported `build` exactly.
- All 23 symlink entries under `kernel/vendor/mediatek/kernel_modules` are
  materialized as directories in the import. Each directory's tree hash matches
  its resolved OPPO source target exactly, including GPU, camera, connectivity,
  FM, GPS and WLAN variant trees. This is a layout change with preserved source.
- The four historical kernel directories at the modules repository root match
  the corresponding imported directories.
- The Bazel symlink from `kernel/tools/bazel` matches imported `tools/bazel`.

The import is not a byte-for-byte copy of OPPO's entire repository layout.
Its flattened root omits `kernel/kernel-6.6` (a link in the original layout).
Within the OPPO build-support directory, `kernel/oplus/dts_check`,
`kernel/oplus/prebuild` and `kernel/oplus/bazel/oplus_platform.bzl` are absent
at the analogous imported locations. These are differences already present in
Santi's pinned BSP import, not removals introduced by this port. Other OPPO
vendor layout/content outside the MediaTek paths above is not fully audited.

The staging workflow preserves Santi's BSP import content unchanged and retains
its attribution. Later Camellia hardware commits remain a reference for API
adaptation; they do not establish everpal support.

Machine-readable tree IDs and path mappings are preserved in
`evidence/bsp-root-tree-audit.json` and
`evidence/bsp-module-subtree-differences.json`. Equal tree IDs verify source
identity; they do not establish that the source compiles or works on hardware.

## Disposable build layout repairs

BSP diagnostic run 46513511566 repaired 41 vendor links that still assumed the
unflattened layout, then stopped at `drivers/input/fingerprint/Kconfig` before
compilation. The exact changes are preserved in
`evidence/bsp-diagnostics-2/layout-repairs.patch`. Its original unresolved-link
list was collected before applying repairs; the trace_sched_assist link may
resolve through its repaired parent link without any direct edit. Subsequent
audits collect unresolved links after all repairs.

Two additional defects exist in both pinned Santi and OPPO sources:

- `kernel_device_modules-6.6/drivers/input/fingerprint` names an absent
  `vendor/oplus/secure/biometrics/fingerprints/bsp/non_uff_drivers`. The available
  `bsp/drivers` tree supplies the OPLUS_FINGERPRINT Kconfig and real implementations
  for capacitive and optical sensors. Its tree ID is identical in both sources:
  `5e3a643c27a9834a2ece6c69145deabd36010cdc`. The build repair redirects this link
  to `bsp/drivers`, retaining its entire Kconfig and source. This restores vendor
  configuration parsing; it does not establish everpal fingerprint compatibility.
- `vendor/oplus/kernel/dfr/soc/oplus/dfr/include` points to `../../include/`,
  which resolves to the absent `dfr/soc/include`. It needs `../../../include`
  to reach the real DFR header tree
  `e62d22cd104e0fcc5cba109875cb41958e7b6ad9`.

`prepare-bsp-layout.py` allows those two corrections only with their exact old
link targets and expected destination tree IDs. Source listings, Kconfig and
Makefile hashes are recorded in `evidence/bsp-link-target-audit.json`. It does not
create missing device-tree sources or supply build-tool prebuilts. The staging
branch remains unchanged; all layout repairs happen in disposable build trees
and are preserved with the build evidence.
