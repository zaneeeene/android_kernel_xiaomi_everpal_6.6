# Xiaomi everpal: Android Common Kernel 6.6 port

Target: evergo / evergreen (everpal), MediaTek MT6833P. Development is experimental.
No complete, hardware-ready everpal 6.6 build or device boot has been validated.

The full kernel lives in the GitHub fork:
https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6

The current experimental source checkpoint is branch `everpal-k16a-integration`
at `d93791710b74490e67fc9eeef000a800e0ad09d6`. The K16A ARM64 run passed the
Image/core build, all 669 selected BSP module links, and the strict nine-module
panel ownership audit. The duplicate MDP export is resolved with a distinct
dummy-adapter symbol. The last ARM64 run reported seven required-configuration
mismatches. A stock-source audit added the separately required `CONFIG_ONEWIRE_GPIO`
entry, so eight configuration entries now remain until the power/authentication
path is ported. Module-loading, board-DT, boot and hardware validation remain open. See
`evidence/k16a-module-validation-2/` for the native artifact and source publication
read-back, and `evidence/ds28e16-source-audit/` for the active battery-authentication
continuation.

This small repository contains pinned source references, hardware evidence,
patches, CI orchestration, and the unresolved-work ledger. Full checkouts and
compilation belong on GitHub Actions runners, not on the phone.

## Rules

- Fix required drivers; do not substitute no-op implementations or hide failures
  by disabling required Kconfig symbols.
- Record missing implementations and failed verification in
  [UNRESOLVED.md](docs/UNRESOLVED.md).
- Preserve upstream authorship and license headers, and pin every imported source.
- Existing kernel repositories and local projects are outside this work's scope.
- A successful ACK baseline build is not an everpal kernel. A BSP build is not
  device validation. Only hardware testing can establish that a feature works.
- Do not publish a flashable release until board configuration, early module
  loading, storage, charging protections, and boot packaging have been verified.

## Repository structure

`sources.lock.json` records exact source revisions. `evidence/stock/` contains
small source excerpts with original paths and licenses. `docs/DRIVERS.md` maps
hardware to source and validation needs. `scripts/` and `.github/workflows/`
provide runner builds and remote source integration.

The kernel fork's `everpal-6.6` branch starts at ACK android15-6.6-2024-08_r4,
the ACK revision present in the reference MT6833 BSP history. The old 6.6.30
base is a bring-up reference, not a claim of current security maintenance.
Rebase onto a maintained 6.6 release after the BSP delta is understood.

The authoritative Camellia reference is
[SantiPT007/kernel_xiaomi_mt6833](https://github.com/SantiPT007/kernel_xiaomi_mt6833),
branch `camellia-6.6`, pinned at
`24cc801b33e079197e4014aa82d426a53499e505`. The BSP import and ALPS parent in
`sources.lock.json` come from that history. Its hardware claims apply to
Camellia; everpal still needs its own board and driver integration.

## Build and validation

The `ACK baseline` workflow compiles the pinned generic arm64 GKI with Image
and modules and saves the configuration and compiler log. It does not include
everpal hardware support. `Import MT6833 BSP` assembles the attributed source
drop and audited driver overlays remotely on a separate branch and records
provenance. No source downloads or full-tree compilation are needed on the
phone.

See [UNRESOLVED.md](docs/UNRESOLVED.md) for the remaining work. The Camellia
release's working-device claims apply to Camellia only.

[STATUS.md](docs/STATUS.md) records verified milestones, CI links and the next
actions. [PROVENANCE.md](docs/PROVENANCE.md) records the checked Santi/OPPO source
relationship and known layout differences.
