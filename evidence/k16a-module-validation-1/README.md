# K16A ARM64 build checkpoint and failed ownership audit

Run `46937960465` (artifact `15642921445`, `xiaomi-touch-module-link-14`)
at orchestration `bd99644bb6b3bcf30e63276d0bac3a64b83803e5` completed the
Image/core build, all 669 selected BSP device-module links, both K16A panels,
and the five-module touchscreen/provider verification. All 116 CI host tests
passed. The overall workflow **failed** the strict nine-module panel audit.

`artifact-inspection.json` records independent inspection of the downloaded
native ELF and symbol tables. All nine retained SHA-256 values, AArch64 module
identities, exports, namespace declarations, and both panels' 28 provider bindings
match. Of 947 retained import modversions, the display driver's
`mdp_set_resource_callback` has two owners, `cmdq_helper_inf` and `mdp_drv_dummy`,
both with CRC `0x2811d5f8`. Equal CRCs do not resolve duplicate runtime ownership.
This compact report remains `passed: false`; it does not replace the failing
strict verifier with a weaker pass criterion. Full logs and binaries remain in
the Actions artifact rather than this repository.

The real ELF also stores hyphenated dependency names, whereas the verifier
previously normalized only the expected names. Dependency comparison now
normalizes both sides; unknown/missing dependencies and the MDP ambiguity remain
fatal. Eleven synthetic AArch64 verifier tests include both real-data shapes.

Seven required-everpal configuration mismatches remain. No retained module has
an appended signature trailer; no cryptographic trust, loading, board DT, boot,
or hardware validation is claimed.

`kernel-publication.json` records the persistent experimental kernel branch,
`everpal-k16a-integration` at `39187b35cecbb468771b82b4f14c7b9b0d615e5a`.
It was constructed on the unchanged BSP parent from the CI repair patch and
the exact pinned selected overlay sources. Native patch old/new blob identities
were checked before publication; all 101 resulting changed paths were checked
against GitHub's returned commit comparison. No full kernel checkout or kernel
compilation occurred on the phone. The branch retains its source-file manifest,
configuration and explicit unresolved-validation note under `everpal/`.
The original baseline/development branches were not moved. The runner's
unselected core-tree duplicate Novatek copy used only by the separate object
diagnostic is omitted; the selected external-module copy is retained.
