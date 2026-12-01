# Xiaomi everpal / evergreen / evergo — ACK 6.6

This is a fresh fork of Android Common Kernel for the MT6833P forward port.
It is experimental: no everpal build or boot has passed verification yet.

The `everpal-6.6` branch currently contains the pinned ACK baseline and project
orchestration. `mt6833-bsp` contains the attributed vendor-source import and
audited AW8697 source. The next overlay also integrates the stock Xiaomi
touch-feature bridge with passing standalone ARM64 module evidence. Device
drivers are integrated with explicit validation and no placeholder
implementations used to hide missing functionality.

Hardware inventory, source pins, build scripts and unresolved work:
https://github.com/zaneeeene/everpal-6.6-porting

The GitHub `Import MT6833 BSP` workflow imports source and publishes a staging
branch on a runner. The companion repository's `ACK baseline` workflow compiles
generic GKI only. Neither operation establishes everpal hardware support.

BSP run 46671115926 compiled the kernel Image/core modules and all 664 selected
MediaTek device modules, then failed the unchanged ten-entry target coverage
gate. Its 784-module ELF capture passes the collector's export/CRC and Goodix
contracts, but still exposes conflicting export owners and ambiguous imports.
Audited build corrections, exact runner evidence and outstanding camera/sensor
ABI work are recorded in the companion repository's docs/BSP-BUILD.md. The
everpal-aw8697 branch separately stages the same attributed haptic module with
passing compile/link evidence and unresolved runtime blockers. The BSP import
wires it under `CONFIG_EVERPAL_AW8697_HAPTIC`; the diagnostic configuration
turns off the vendor AW8697 implementation so both drivers cannot claim the
same DT compatible.

The stock Xiaomi touch-feature bridge passes compilation, fatal modpost and
ARM64 linking in run 46691437141. Its staging integration and full BSP diagnostic
are separate checks. The stock NT36672C controller is SPI; the BSP's similarly
named I2C driver is not a replacement. Complete stock SPI/firmware/panel/DT and
hardware validation remain open in docs/TOUCH-TRANSPORT.md of the companion repo.

No ready-to-flash everpal 6.6 release is available.
