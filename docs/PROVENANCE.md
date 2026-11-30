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
