# Everpal 6.6 K16A integration checkpoint

This is an experimental source branch, not a flashable or hardware-validated release.

The selected K16A Tianma/CSOT panel, LM36273, hardware-info and Novatek SPI sources,
MTK recovery changes, build corrections and audited symlink repairs are retained
from porting revision bd99644bb6b3bcf30e63276d0bac3a64b83803e5, CI run 46937960465.
Original driver copyright and license headers are preserved. The kernel parent is
90d36c202436b76a981af879832a8bf0f5e51291. The pinned Android compiler is clang r510928.

The Image/core build, all selected BSP device-module links, both panel modules and
the touchscreen/provider verification completed. The overall CI run FAILED its
strict nine-module ownership audit: mediatek-drm imports mdp_set_resource_callback,
which is exported by both cmdq_helper_inf and mdp_drv_dummy with CRC 0x2811d5f8.
This ambiguity remains unresolved; no verifier or Kconfig requirement was relaxed.

The separate Everpal configuration check still reports seven mismatches, covering
charging, battery authentication, the legacy touch-list contract, camera and audio.
Complete load-set ownership, signature trust, board DT conversion, firmware/boot
packaging and device boot/stability remain unverified. No flashable image is offered.

everpal/diagnostics/ retains the exact resolved diagnostic configuration and the
three porting fragments. The original build invocation and compiler/test logs are
in zaneeeene/everpal-6.6-porting Actions run 46937960465. That historical workflow
reproduces the old parent plus overlays; do not reapply those overlays to this
already-integrated branch. Only the selected external Novatek copy is retained;
the runner's unselected core-tree copy used for its separate object check is omitted.

The adjacent JSON records source identities and hashes. Build/link success is
not a statement of a working device, loadable module set, or corrected MDP ownership.
