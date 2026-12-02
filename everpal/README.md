# Everpal 6.6 K16A integration checkpoint

This is an experimental source branch, not a flashable or hardware-validated release.

The selected K16A Tianma/CSOT panel, LM36273, hardware-info and Novatek SPI sources,
MTK recovery changes, build corrections and audited symlink repairs originated from
the pinned BSP parent `90d36c202436b76a981af879832a8bf0f5e51291`. Follow-up porting
revision `d28215e8cecb06baa1286c5a0c76bb1a147987f8` was validated by CI run `46959278150` using Android clang
r510928.

The Image/core build and all 669 selected BSP device-module links passed. The strict
nine-module K16A/provider audit also passed: all nine AArch64 module identities and
hashes matched, 947 import modversions resolved to unique owners, and both panels'
28 provider bindings matched. The duplicate MDP export is resolved: `mediatek-drm`
imports `mdp_set_resource_callback` from the sole public owner `cmdq_helper_inf`;
`mdp_drv_dummy` now exports the distinct adapter symbol
`mdp_dummy_set_resource_callback`.

Seven required Everpal configuration mismatches remain, covering charging, battery
authentication, the legacy touch-list contract, camera and audio. The complete module
load set, signature trust, board DT conversion, firmware/boot packaging and device
boot/stability remain unverified. No flashable image is offered.

`everpal/diagnostics/` retains the diagnostic configuration and porting fragments.
The full compiler logs and native module artifacts are in
`zaneeeene/everpal-6.6-porting` Actions run `46959278150`, artifact `15652626433`
(`xiaomi-touch-module-link-15`). The historical failed audit remains in porting evidence
`evidence/k16a-module-validation-1/`; the corrected result and publication record
are in `evidence/k16a-module-validation-2/`.

The adjacent `k16a-checkpoint.json` records source identities, hashes, phase results
and the retained native-artifact summary. Build/link success is not a statement of a
loadable complete module set, corrected Everpal configuration, or working device.
