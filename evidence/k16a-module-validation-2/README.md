# K16A ARM64 build and passed ownership audit

Run `46959278150` (artifact `15652626433`, `xiaomi-touch-module-link-15`) at
porting revision `d28215e8cecb06baa1286c5a0c76bb1a147987f8` passed the Image/core
build, all 669 selected BSP device-module links, touchscreen/provider validation
and the strict nine-module K16A audit. The MDP duplicate export is resolved by
renaming the dummy adapter's API to `mdp_dummy_set_resource_callback`; the
display's `mdp_set_resource_callback` import now has the single owner
`cmdq_helper_inf`.

`panel-independent-verification.json` records independent native ELF inspection:
all nine module hashes and AArch64 identities match, all 947 import modversions
have unique matching owners, and both panels' 28 direct provider bindings match.
The dummy export has CRC `0x7d2078f8`; the public callback export remains at
`0x2811d5f8`. The modules have no appended signature trailers.

The required-everpal configuration phase still fails on seven entries:
SC8551, LN8000, DS28E16, the exact touchscreen and camera lists, SIA8109 and
AW87XXX. The complete module load set, signature trust, board DT, boot and
hardware are not validated. The ARM64 result is a source/module-link checkpoint,
not a flashable or hardware-ready kernel.

The seven-entry count is the result recorded by this run's then-current required
configuration contract. A subsequent pinned-stock audit established that
`CONFIG_BATT_VERIFY_BY_DS28E16` must be paired with the separately selected
`CONFIG_ONEWIRE_GPIO`; the current contract now has eight unresolved entries.

The fix and checkpoint metadata are published on the kernel fork's
`everpal-k16a-integration` branch at
`d93791710b74490e67fc9eeef000a800e0ad09d6`, parent
`39187b35cecbb468771b82b4f14c7b9b0d615e5a`. The three changed paths were read
back against the prepared content. `kernel-publication.json` records the source
blob identities and read-back result; the full native artifact remains in the
GitHub Actions run.
