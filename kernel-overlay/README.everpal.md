# Xiaomi everpal / evergreen / evergo — ACK 6.6

This is a fresh fork of Android Common Kernel for the MT6833P forward port.
It is experimental: no everpal build or boot has passed verification yet.

The `everpal-6.6` branch currently contains the pinned ACK baseline and project
orchestration. `mt6833-bsp` is reserved for the attributed vendor-source import.
Device drivers will be integrated with explicit validation and no placeholder
implementations used to hide missing functionality.

Hardware inventory, source pins, build scripts and unresolved work:
https://github.com/zaneeeene/everpal-6.6-porting

The GitHub `Import MT6833 BSP` workflow imports source and publishes a staging
branch on a runner. The companion repository's `ACK baseline` workflow compiles
generic GKI only. Neither operation establishes everpal hardware support.

No ready-to-flash everpal 6.6 release is available.
