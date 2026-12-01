# Xiaomi everpal / evergreen / evergo — ACK 6.6

This is a fresh fork of Android Common Kernel for the MT6833P forward port.
It is experimental: no everpal build or boot has passed verification yet.

The `everpal-6.6` branch currently contains the pinned ACK baseline and project
orchestration. `mt6833-bsp` contains the attributed vendor-source import and,
on the next import run, the audited AW8697 6.6 source integration. Device
drivers are integrated with explicit validation and no placeholder
implementations used to hide missing functionality.

Hardware inventory, source pins, build scripts and unresolved work:
https://github.com/zaneeeene/everpal-6.6-porting

The GitHub `Import MT6833 BSP` workflow imports source and publishes a staging
branch on a runner. The companion repository's `ACK baseline` workflow compiles
generic GKI only. Neither operation establishes everpal hardware support.

BSP diagnostics have compiled the kernel Image and core modules, then failed
required-everpal coverage and separate MediaTek device-module compilation.
Audited build corrections, exact runner evidence and outstanding camera/sensor
ABI work are recorded in the companion repository's docs/BSP-BUILD.md. The
everpal-aw8697 branch separately stages the same attributed haptic module with
passing compile/link evidence and unresolved runtime blockers. The BSP import
wires it under `CONFIG_EVERPAL_AW8697_HAPTIC`; the diagnostic configuration
turns off the vendor AW8697 implementation so both drivers cannot claim the
same DT compatible.

No ready-to-flash everpal 6.6 release is available.
