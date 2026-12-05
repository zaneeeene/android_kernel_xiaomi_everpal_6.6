# Verified progress and next actions

## Repository consolidation (2026-12-05)

Development is consolidated in `android_kernel_xiaomi_everpal_6.6` on its default
`everpal-6.6` branch. Merge `15a90ad22a46ca866ad8aa2b9e0e7b3d633951a1` retains the
previous default, K16A/BSP integration and independent tooling histories.
The complete 1245-file porting snapshot is imported unchanged at
`everpal/porting/`; all 41 additional merge entries were verified by Git blob or
tree identity. Root workflows use the local tooling. The old import workflows
are archived under `everpal/legacy-ci/` and the nested historical snapshot.

[Host run 47470620176](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/47470620176)
passes all relocated host checks, including 214 unittest cases across 36 suites.
[Integrated BSP run 47470698817](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/47470698817)
is in progress against the actual merged kernel tree. Earlier pinned-source
battery run 47468460048 is also still running. No native result is claimed yet.
Use [REPOSITORY.md](REPOSITORY.md) for the combined build command. Historical
links and checkpoint descriptions below retain their original source scope.


## Source authority

Use SantiPT007/kernel_xiaomi_mt6833, `camellia-6.6` at
`24cc801b33e079197e4014aa82d426a53499e505`, as the Camellia reference.
The independently checked OPPO ancestry and source mappings are documented in
[PROVENANCE.md](PROVENANCE.md). Camellia board configuration is not everpal
hardware evidence.

## DS28E16 continuation checkpoint

The DS28E16 sources are committed in the tooling repository, and the new
`BSP_DS28E16_DIAGNOSTIC=1` integration stages them with their matched ABI patch
and both stock built-in selections. Initial full BSP run
[47466425878](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/47466425878)
at `bf4cf33` failed compilation on the removed of_get_named_gpio_flags API,
a malformed debug format and a 2928-byte HMAC frame. All three have source fixes;
validation of the corrected sources is pending. Required target
coverage remains fatal. The existing 27 host callback/one-wire checks pass.

The crypto continuation fixes the inherited full-state SHA3 output overrun,
negative HMAC lengths, unchecked hash results and excessive HMAC stack usage.
Sixty HMAC comparisons plus four SHA3 digest/guard cases pass against Python's
independent implementation, including sanitizer and invalid-input checks.
Its ARM64 validation is still pending. [DS28E16.md](DS28E16.md) records the
implementation and outstanding MMIO, transaction, ABI, affinity, pack-profile
and hardware work. Earlier claims that these edits were uncommitted are stale.

## Current continuation

Both K16A panels now have source ports under `drivers/k16a/`, including the
distinct stock DCS commands, 50/60/90 Hz timing, matched MTK extension callbacks,
checked power sequencing and real ATA status. Nine panel, five new Novatek API
and nine expanded MTK recovery tests pass with ASan/UBSan. A separate recovery
state API preserves stock panel-dead semantics; published Novatek panel calls
drain before removal and propagate SPI failures. An opt-in matched BSP profile
stages and selects both panels and all genuine providers for full module builds.
Initial ARM64 integration run `46935197908` at `ec5ce85` passed all 111 host
checks, then failed before BSP configuration or provider/controller compilation:
the new overlay assumed a nonexistent `kernel_device_modules-6.6/drivers/Makefile`.
The continuation registers providers in the actual root `Kbuild`, inside its
existing external-module guard. Fourteen panel/overlay checks now use the pinned
real Kbuild and panel build files, evaluate enabled/disabled provider traversal
with GNU make, and reject missing/ambiguous build inputs before staging sources.
Corrected ARM64 run `46937960465` at `bd99644` completed the Image/core build,
all 669 selected BSP device-module links and both K16A panel modules, but failed
the strict panel-group audit because `mediatek-drm` had two owners for
`mdp_set_resource_callback`. Follow-up run `46959278150` at `d28215e` passes the
Image/core build, all 669 device-module links and the strict nine-module audit.
The dummy adapter now exports `mdp_dummy_set_resource_callback`; the display's
public API has the sole owner `cmdq_helper_inf`. Independent replay verifies all
nine ARM64 module hashes, 947 import modversions and 28 panel/provider bindings.
The added MDP ownership host suite passes all ten checks with ASan/UBSan.
The run reported seven required-everpal configuration mismatches under the then-
current contract. A stock-source audit established that DS28E16 authentication
also requires the separate `CONFIG_ONEWIRE_GPIO=y` selection; that is now an
eighth required entry. Stock driver and power-supply API evidence is retained in
`evidence/ds28e16-source-audit/` before beginning that port.

The corrected source and checkpoint metadata are published in the kernel fork on
`everpal-k16a-integration` at `d93791710b74490e67fc9eeef000a800e0ad09d6`.
All three paths changed by that follow-up commit were read back and verified;
the original 100-entry source manifest now includes the renamed MDP header.
Evidence and publication scope: `evidence/k16a-module-validation-2/`. The strict
K16A group audit does not validate the complete load set, signature trust,
board-DT, boot or hardware behavior.
[K16A.md](K16A.md) records the implementation and remaining runtime/board limitations.

The K16A dependency continuation now ports the genuine stock LM36273 provider
under `drivers/lm36273/`. It preserves the electrical table, brightness scaling,
both panel-specific HBM3 values and boot-calibration tokens, with checked I2C
counts, serialized lifetime and complete brightness retry handling. Ten host
tests pass with ASan/UBSan, covering faults, concurrency, removal and four original-source failure
controls. Six additional evidence-rejection tests pass on a synthetic ARM64 ELF.
Dedicated strict ARM64 module-link run `46929470675` at source `953b0d1`
**passed**, including independent verification of all eight export CRCs and
17 kernel import modversions. Local replay against the downloaded artifact also
passes. The compact report is retained in `evidence/lm36273-module-validation-1/`.
No panel/BSP/DT or hardware result is claimed. See
[LM36273.md](LM36273.md).

The display-recovery continuation now connects the touchscreen to the genuine
MTK worker through a panel-matched exported request API, replacing the missing
stock global. Eight provider host tests pass with ASan/UBSan. Four additional
consumer tests cover accepted/rejected requests and firmware retry/error
handling, including the display-recovery-disabled path. The runner workflow now
compiles the changed real MTK provider/CRTC translation units and can rebuild
fresh matching BSP exports before final touchscreen modpost/module linking.
Run `46801029664` at source `2b37be6` compiled the patched real MTK recovery/CRTC
translation units and complete touchscreen object, then built the matching
BSP Image/core modules and linked all 664 selected device modules. It failed
immediately afterward because the new script looked for the generated device
symbol table only in the source checkout. Final touchscreen modpost/link was
not reached. The corrected lookup accepts output/source Kbuild layouts and
rejects conflicting artifacts; its five regression tests pass. Nine independent
module-evidence verifier tests also pass. Corrected run `46805649570` at source
`27c738c` passed the Image/core build and linked all 664 selected BSP device
modules, then failed because its artifact collector searched for the Xiaomi
bridge in the external-module tree. The real overlay builds it in the core
tree; the run log confirms that path. Final touchscreen modpost/link and the
independent module verifier were not reached. Ten artifact-path tests now
cover both Kbuild output layouts, source identity/configuration drift and the
wrong-tree failure; nine independent module-evidence verifier tests also pass.
This checkpoint was superseded by the follow-up runs below.
Run `46882251961` at source `37c4f16` passed the Image/core build, all 664 BSP
device modules, Xiaomi bridge and hardware-info provider links, and controller
compile. Strict touchscreen modpost found the stock factory-CSV/partition-dump
VFS namespace imports; the controller now declares them and the ELF verifier
checks their CRC and metadata contract. The follow-up ARM64 run
`46895974736` at source `f26c021fde9b16604ef423aabfa423188d68428c` **passed**:
Image/core, all 664 BSP device modules, the five-module touchscreen/provider
group, strict modpost and independent artifact verification. It checks 115
client modversions, eight real provider bindings and two namespaced kernel
imports. Evidence summary: `evidence/nt36672c-module-validation-1/`.

This is not a complete Everpal kernel. The separate required-config check still
reports ten unresolved hardware selections. No module-load, boot, signature-
validation or hardware result is claimed.

The K16A panel continuation now pins both stock evergo panel sources and the
matched BSP panel-extension/Kconfig APIs. Six source-audit tests verify the
distinct Tianma/CSOT DCS tables, 50/60/90 Hz modes, board DT power resources and
that the panels have not been silently selected in the BSP. This is evidence
and a porting baseline only: neither panel is integrated or ARM64-built. See
`evidence/stock/k16a-panels/`, `evidence/k16a-panel-api/`, and
`scripts/test-k16a-panel-source.py`.
The NT36672C source now exports a read-only `nvt_touch_gesture_wakeup_enabled()`
query for the forthcoming panel lifecycle adapter, instead of requiring panel
code to dereference the touchscreen's private state. Four focused host tests
pass; no K16A consumer or panel build exists yet.
Seven object hashes/AArch64 ELF headers and the actual recovery export marker
and consumer imports are checked in `evidence/nt36672c-recovery-validation-1/`.
All 58 targeted driver host tests previously passed with ASan/UBSan, with 12
additional platform/display/CCU regression checks passing. Those recovery
checks alone do not establish runtime behavior; final module linkage is recorded
above, and no runtime result is claimed.
[DISPLAY-RECOVERY.md](DISPLAY-RECOVERY.md) records the API and checks.

The genuine stock hardware-info provider is now ported under
`drivers/hardware-info/`, with the unchanged ioctl ABI header, bounded
mutex-protected identity publication, full-width camera SET handling, real
boot-token parsing and complete registration unwind. The touchscreen uses its
exported setter instead of the unexported Tp_name global. Seven new provider
tests plus a new panel publication-failure test pass with ASan/UBSan; all 46
targeted host tests pass. CI now includes separate strict ARM64 provider
compile/modpost/module-link validation. Run `46797345835` passed at source
`fa6cdf1a03fe1c43bc2166de38b129ab05086f06`, including the controller rebuild. This
source change does not yet close display recovery, BSP integration or runtime
validation; [HARDWARE-INFO.md](HARDWARE-INFO.md) records exact scope and ABI changes.
Independent artifact inspection now verifies the provider's AArch64 ELF,
SHA-256, sole `hardwareinfo_set_prop` export and CRC `0x8124e3e6` against its
retained symbol table. The matching controller object imports the setter and
no longer imports Tp_name; it still has the historical recovery-global import.
The provider binary, compiler/build/test logs, run identity and verification
report are retained under `evidence/hardware-info-validation-1/`.

Run `46792126485` **passed** at source
`5540d33bc149f23b2ad249dbd685828eafa04c7a`. The complete NT36672C main controller,
firmware, extra-proc and manufacturing translation units compile with the
genuine pinned BSP configuration, Android clang r510928 and W=1. Kbuild also
links their combined `nt36672c-everpal.o`. All 35 CI host tests and the separate
bridge module's compile/modpost/link pass. Independent artifact inspection
verifies nine hashes/AArch64 ELF headers, the combined object's controller and
support definitions, and all four bridge export CRCs. Evidence is retained in
`evidence/nt36672c-controller-validation-2/`.

This is a combined-object checkpoint, not a final NT36672C module link. The
combined object still imports Tp_name and g_trigger_disp_esd_recovery. Neither
appears in the historical full-BSP core/device export tables; __this_module is
the only other historical comparison miss and is normally supplied by Kbuild
module generation. Matching current providers and modpost remain necessary.
Next: port genuine hardware-info publication and panel/ESD recovery ownership,
repair the remaining lifetime/wake/error paths, then perform combined module
modpost/link and BSP integration. Nine required-everpal coverage mismatches,
module loading, board DT, boot and hardware validation remain unresolved.

Continuation of main-controller run `46789485857` retains the real BSP MTK
blocking display notifier instead of assuming CONFIG_FB or the removed stock
panel-notifier API. The pinned provider/header, serialized early-powerdown and
post-unblank dispatch, duplicate filtering, registration faults and callback
drain pass four sanitizer tests. The legacy panel/firmware lookup remains
required. GPIO parsing now uses the 6.6 API, propagates missing/deferred inputs
and rejects invalid IRQ mappings; one additional sanitizer test covers both
hardware-reset configurations and GPIO zero. Unused pen-battery bookkeeping is
removed without changing input reports. Probe class failures release the receive
buffer, normal removal releases both transport buffers, and shutdown drains
display callbacks before disabling IRQs. All 38 targeted host tests pass. The
ARM64 controller/composite-object run `46792126485` passed at source
`5540d33`; its completion watcher has finished. These checks do not
establish module linking, display/gesture/ESD behavior or a bootable kernel.

The main-controller continuation now uses the native 6.6 SPI delay fields.
It derives durations from the actual parent spi-clk rate, rejects values that
cannot reproduce the stock setup/hold/idle counts 30/25/5, and leaves the MTK
controller's owned controller_data and DT tick-delay configuration untouched.
Three new ASan/UBSan checks pass: seven pinned source identities, sixteen
actual-source timing/ownership comparisons across the ACK/BSP setters and
clock/capability/setup failure paths. Clock values in the host fixture are
synthetic; no board-clock or hardware validation is claimed. The Xiaomi
consumer gates now handle CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=m, and the
exported VDD recovery prototype matches its real int32_t result. All 33 local
tests pass. A new fatal CI phase prepares the pinned genuine BSP configuration
and attempts the complete controller/composite-object compilation. First run
`46789485857` failed on removed GPIO lookup, panel-header/state guards and unused
pen-battery bookkeeping after all support objects and bridge linking passed.
The current continuation addresses those errors; full module-link work remains open.

ARM64 support-object run `46784815552` **passed** at source
`c806223497d3a80690c91ff38ee8849970042fc4`. All three complete NT36672C support
translation units (firmware, extra proc and manufacturing) compile with the
pinned ACK configuration, Android clang r510928 and strict W=1 checks. The
Xiaomi bridge again passes compile/modpost/module linking. Independent local
inspection verifies all four artifact hashes, AArch64 relocatable ELF headers,
the expected support-object globals and all four bridge export CRCs against
Module.symvers. The bridge has no appended signature trailer. Thirty local
tests pass; twenty-seven of those also ran successfully in this CI workflow.
Exact artifacts, logs, source/run identity and the independent verification
report are retained in `evidence/nt36672c-support-validation-2/`.

That earlier support-only run did not compile the main controller. Run
`46792126485` now validates the main controller and combined object; it does not
perform NT36672C modpost or link a final module. The last full BSP run still has
nine fatal hardware-coverage mismatches; neither standalone run establishes a
new full BSP build, module loading, board-DT, boot or hardware result.

The unfinished NT36672C source capture now has five passing pinned-source,
actual-Kbuild and coverage-rejection checks. They establish that Everpal stock
uses SPI1 with `novatek,NVT-ts-spi`, whereas the imported `NT36672C_I2C` driver
uses I2C with `mediatek,cap_touch`. The required SPI selection is unchanged.
[TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md) records the evidence and next port steps.

The real stock Xiaomi touch-feature provider is being ported under
`drivers/xiaomi-touch/` as a dependency of that SPI driver. Four host tests pass
with AddressSanitizer/UndefinedBehaviorSanitizer, covering nine actual-source
ABI/error/lifetime/concurrency scenarios and two original-ioctl failure controls.
Its six-int userspace ioctl layout and palm-sensor sysfs interface are retained.
Client lifecycle and class-access source APIs are documented in
[TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md). Real ARM64 module run `46691437141`
passed compilation, modpost and linking at source `4170b464b8a79b5727702d7ce5f32991f9a0f32e`.
The retained module's four exports and CRCs independently match its symbol
table. Import run `46694658011` published the byte-identical provider into
`mt6833-bsp` at `90d36c202436b76a981af879832a8bf0f5e51291`, preserving the
prior staging parent. Provider-enabled full BSP run `46695355098` completed
with orchestration `4ce1489957800c462e96138777ff803a8447e438`. Image/core modules
and all 664 device modules passed compilation/linking. The bridge clears its
coverage mismatch; nine required-everpal mismatches remain fatal. ELF capture
checked 785 modules with matching export/CRC records. There are still 143
multiply owned export names, three differing CRCs, 152 ambiguous imports and no
signature trailers. Evidence is retained in `evidence/bsp-diagnostics-27/`.
Board-DT, module-loading and hardware validation
remain open. Publication and independent source read-back are recorded in
`evidence/xiaomi-touch-bsp-staging.json`.

An initial stock SPI bounds/transfer-count patch now passes three sanitizer
checks, including eight transport scenarios and four original-source failure
controls. It prevents zero/oversize buffer accesses and treats short transfers
as errors. The complete SPI driver/API/lifecycle port remains open; this patch
alone is not an integrated touchscreen driver.

Continuation source under `drivers/nt36672c/` now contains the complete pinned
SPI/firmware/manufacturing source and unchanged hardware-limit headers. Fifteen
proc callback tables use 6.6 proc_ops without changing callbacks, endpoints or
modes. Diagnostic writes use kernel_write with partial-write/error handling.
CSV formatting supports full signed readings with bounded row storage and
actual append offsets; the legacy 16 KiB overflow and seven-byte field overlap
are removed. Four host tests pass with ASan/UBSan, covering 16 CSV scenarios
across zero/three touch keys, three enabled-dump scenarios, endpoint preservation
and three original-source failure controls. The optional firmware dump remains
disabled by default. Real ARM64 support-object compilation now passes in
`46784815552`. Main
controller/provider/display lifecycle, combined module link and BSP integration
remain open; see [TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md). First ARM64 attempt
`46708571789` stopped before compilation on a truncated toolchain archive;
host checks passed. The workflow now verifies gzip integrity and retries.

Follow-up proc publication/removal corrections pass three ASan/UBSan host tests.
They fault all 50 manufacturing allocations across no-pen/pen modes, all 19
extra-proc and 12 factory-proc creation stages, check repeated cleanup/rebind,
and reproduce three stock publication/cleanup failures. Factory buffers are
allocated before publication and freed after all owned proc callbacks drain.
Both raw-data nodes keep independent handles; partial init failures unwind.
The controller lifecycle now passes the consumer device to the Xiaomi class
accessor, checks class/device errors, unregisters its callback owner before
proc/device teardown, tracks requested IRQs, initializes completions before
notifier exposure and cancels display callback work before freeing state. These
changes compile in `46792126485`; their runtime validation remains open.

Continuation of failed support-object run `46714251742` fixes missing/shared
prototypes, file-private linkage, an obsolete parameter list and an unused
firmware variable without suppressing strict warnings. Four switch read/write
nodes now bound user copies, use per-file offsets, propagate controller errors
and avoid writer allocation/cleanup defects. Three additional ASan/UBSan host
tests pass with five failing stock-source controls. ARM64 support-object
run `46784815552` passes; main-controller SPI/DRM/hardware-info dependency adaptation,
combined linking, BSP integration and runtime remain open. See
[TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md).

ARM64 follow-up `46783198378` cleared those strict errors and passed its host
suites/bridge link, but failed one remaining support-object diagnostic: the
built-in __setup hook was unused in a module. A real bounded module bootargs
fallback and persistent built-in metadata copy now replace the unsafe original
pointer/formatter behavior. Four new sanitizer tests pass. Four more tests
cover bounded boot-panel/firmware selection, malformed/unknown boot data and
DRM provider error handling. Run `46784815552` validates the support objects;
run `46792126485` additionally compiles the main controller. Pinned SPI/display evidence
also confirms that stock timing values
are clock counts and must not be copied as nanoseconds into the 6.6 API.

The current device reports `evergreen`, `mt6833`, `arm64-v8a` and kernel
`4.14.357-Aqua` through read-only properties/uname. This is a running baseline,
not the port. Unprivileged reads of the live DT model/compatible were denied;
no privileged action was attempted. See `evidence/device-runtime-baseline.json`.

## Completed checks

Additional source-backed display and CCU lifetime repairs pass five and three
host checks respectively. They restore the valid auto-mode command path,
correct seven malformed log calls and balance parsed CCU node references in
both implementations. Full ARM64 validation of these additional patches is
pending. [PLATFORM-SAFETY.md](PLATFORM-SAFETY.md) also records the inherited
MSSV no-op IPC body and the unresolved CCU/LPM ownership/configuration hazards.

The legacy GT9896S correction isolates all thirteen exports from the current
driver ABI without disabling either implementation. Five host source/macro/
notifier checks and five ELF-parser/capture checks pass. BSP run 11 reached
ARM64 Image/core-module and all 666 device-module links, but its ELF collector
expected external modules under `O=out` while the vendor Kbuild emitted them
under the source checkout. Run 12 ([46573654427](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46573654427))
compiled the display/CCU safety patches, reached Image/core-module and all 666
device-module links, but its collector rejected one legitimate internal `./`
component in `modules.order` before ELF inspection. The corrected collector
canonicalizes only that harmless component, accepts exact source-checkout paths
and copies their bytes unchanged into evidence, while retaining traversal and
escape checks. Required-everpal coverage remains fatal; run-9 counts below
remain historical measurements. No ELF file was inspected in run 12.
Run 13 ([46581449430](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46581449430))
completed the same source-backed build and reached both successful compilation
phases. Required coverage failed as before. Its collector reached real module
ELF inspection but stopped on a repeated non-critical `.rela.text` section
name; no final ELF ownership report or module archive was produced. Compact
evidence is retained under `evidence/bsp-diagnostics-13/`. The parser fix and
regression tests for duplicate relocation and metadata-section names pass
locally; a new CI run is needed for actual report generation.
[TOUCH-EXPORTS.md](TOUCH-EXPORTS.md) records the changed legacy module ABI and
the independent GT9886/common-TUI ownership/lifetime blocker.

- Generic ACK [run 46508538746](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46508538746)
  passed the unchanged GKI Image and modules build with pinned Android clang
  r510928. Artifact `ack-baseline-1` contains configuration, compiler identity,
  exported symbols and the generic Image. Its log is preserved in
  `evidence/ack-baseline-46508538746.log`. This Image has no everpal board port.
- BSP import [run 46508613087](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46508613087)
  published branch `mt6833-bsp` at
  `4d671a384c087dd68f83b20ea251570c43b4ef27`. A separate Git tree comparison
  confirms every original Santi BSP root entry is unchanged, with only the
  `everpal` metadata directory added.
- AW8697 [run 46511194150](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46511194150)
  compiled both source objects and their composite object at porting revision
  `5155fcb`. The preceding falsely green job is preserved as failure evidence.
- AW8697 [run 46513437458](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46513437458)
  passed full module compilation, modpost and linking with the exact baseline
  configuration and Android clang. `CONFIG_CFI_CLANG=y` and `CONFIG_WERROR=y`;
  BTF was skipped because vmlinux was unavailable. Runtime, signatures and
  hardware validation remain open. See [AW8697.md](AW8697.md) for evidence.
- The adapted haptic source is available in the full kernel fork on branch
  [`everpal-aw8697`](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/tree/everpal-aw8697),
  initial commit `798a6223aab0a765f0aeb5a81faf6aad429f4506`, under
   `drivers/input/misc/aw8697-everpal`. Import run
   [46643697578](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46643697578)
   successfully published it into `mt6833-bsp` at
   `3c7b9b1363bd19be99d8178244fad165c2207060`, preserving the prior staging
   parent. The integrated tree uses `CONFIG_EVERPAL_AW8697_HAPTIC`; the
   provider-enabled diagnostic configuration turns off the separate vendor
   AW8697 implementation to avoid two drivers claiming the same DT compatible.
   Compile, ELF, runtime and hardware validation remain open.
  Allocation fixes were subsequently published at
  `510edc9bf931c6fde767e97381c4213157d89f41`; their repeat module build passed.
- The required-config checker accepts the explicit everpal haptic replacement
  and rejects a missing replacement or disabled SC8551 symbol. This checks
  configuration only.
- [BSP diagnostic run 46518787870](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46518787870)
  completed configuration and compiled the kernel Image and core modules.
  Its overall result failed: required everpal coverage is incomplete, and the
  separate device-module compilation found header, camera Makefile and sensor
  identifier errors. [BSP-BUILD.md](BSP-BUILD.md) records the phase evidence.

## BSP diagnostic failure and follow-up

[Run 46511544986](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46511544986)
failed before compilation: the imported charger link
`kernel_device_modules-6.6/drivers/power/oplus` still points one directory above
the flattened kernel root. `scripts/prepare-bsp-layout.py` repairs only tracked
dangling links with that exact relocation when their real vendor source exists
inside the checkout. It preserves driver selections and emits a JSON audit plus
Git patch with the next diagnostic build. Synthetic checks verified the repair,
preservation of valid/out-of-scope/missing links, and idempotence.

AW8697's first module-link attempt, run 46513079740, stopped before compilation
because wildcard artifact downloads add a directory named after the artifact.
The workflow now downloads the exact baseline artifact name directly.

[BSP run 46513511566](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46513511566)
repaired 41 relocated links, then failed before compilation at the fingerprint
Kconfig include. Two source defects also exist in the original OPPO repository:
the fingerprint link names absent `non_uff_drivers`, and a DFR include link has
the wrong relative path. The repair now has explicit exceptions with verified
destination Git tree IDs; it retains real source and Kconfig contents. Regression
checks cover source identity rejection, old-target rejection, linked dependencies,
preservation of out-of-scope links and idempotence. See [PROVENANCE.md](PROVENANCE.md).

The subsequent BSP diagnostic run was
[46518787870](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46518787870),
with orchestration pinned to `2f29d2644f866340cfd77a435f63620bb78b8606`.
All 43 link repairs completed. Header/build-path corrections and the camera
Makefile correction were checked by
[run 46527242016](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46527242016)
at orchestration `db9978d82984b26ce1633220dab3e8b22609e9e5`. Kernel/core modules
passed again; the repaired header and malformed-command errors disappeared.
Device modules still failed at the camera fallback objects and Nanohub IDs.
That run predates the additional MT6833 camera selector and Nanohub guards.
Three host regression tests passed for those additional changes. Their full
compilation was checked by
[run 46531919152](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46531919152)
at orchestration `ae8768df0243e104e0c9735a4472016b16223c6b`: affected sources
compiled and device modules reached modpost. The run failed on unresolved OPPO
project-info symbols and an incorrectly annotated GPIO unload callback; ten
additional unresolved reports were suppressed by modpost's default limit.
The next patch corrects __init to __exit on that callback and expands diagnostic
reporting while keeping unresolved symbols fatal. It was checked by
[run 46536694329](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46536694329)
at orchestration `fb70aacbbd9fcdcd73dcc96d44915f4076737ae2`: the GPIO section
warning cleared. Kernel/core modules passed, required coverage still failed,
and device-module modpost reports 20 references across six missing symbols.
Two are genuine SIA audio helpers whose selected provider is skipped by an
incorrect parent-directory config gate. The audio traversal repair retains all
inner codec gates and passes host make regression checks. Full module validation
is [run 46544992849](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46544992849)
at orchestration `32d72a466a27235d871937b40bb8d0dd5bba18c0`: SIA sources and
composite objects compile and both audio-symbol errors disappear. Kernel/core
modules pass; coverage still fails and device-module modpost now reports 18
references across the four project-info symbols. Exact evidence is preserved
in `evidence/bsp-diagnostics-7/`. That run did not complete device-module linking.

The newer genuine boot/oplus_projectinfo MTK provider is already reachable by
the external Kbuild. A separate opt-in fragment selects that provider and its
real serial-number/build-variant parser dependencies for compile/link diagnosis.
Three actual-source host make/identity checks pass. Full Android compilation
of the optional mode passed in
[run 46550901160](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46550901160)
at orchestration `04bb23a82e506889a2cd942c689c147d2471b446`. Kernel/core
modules and all 666 selected device-module links passed, including the genuine
provider and both parsers. All 18 previous project-info unresolved references
cleared. The resolved configuration changes only the three intended selections.
The overall workflow still **failed** because required-everpal coverage reports
the same ten mismatches. Exact logs, configurations, patches, module-link list,
run metadata and hashes are preserved in `evidence/bsp-diagnostics-8/`, with the
Actions failed-step log alongside it. The artifact retains build evidence,
not the complete linked module binaries or device-module symbol table.
Real project-info policy and Xiaomi boot-argument mapping remain open; no OPPO
project constants or DT values were invented. [BSP-BUILD.md](BSP-BUILD.md)
records the selection and limitations. No completion watcher remains for this run.

An actual-source policy audit now reproduces missing-node/property fallbacks,
unsigned error values and optional-feature carry-over in thirteen host scenarios.
Three stock charger Makefile controls also confirm that SC8551 selects the PD
policy manager used for LN8000 fallback. [PROJECT-POLICY.md](PROJECT-POLICY.md)
records the evidence and the still-unmapped everpal identity/charging contract.

Follow-up [run 46556786530](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46556786530)
completed host policy-audit CI and collection of separate device-module
Module.symvers/modules.order at orchestration
`c469e9f68b2f76b84790ba2f0a4ca0d497cee135`, workflow commit
`957fe059d9f1b0ac10a7f20bcbbc7f1b99c913b6`, with project_provider=true.
Kernel/core and all 666 selected device-module links passed; the same ten
coverage mismatches keep the overall result at failure. Artifact inspection
confirms 666 build-order entries and 4,741 export records, including 156 names
with multiple exporting modules and seven with differing CRCs. The pinned
loader rejects simultaneous duplicate export ownership; link success does not
establish a loadable set. Source/configuration/patches and selected modules
match the previous run. [MODULE-EXPORTS.md](MODULE-EXPORTS.md) records the
collision inventory, source checks and limitations. Evidence is preserved in
  `evidence/bsp-diagnostics-9/`. Run 11's compact diagnostics are retained in
   `evidence/bsp-diagnostics-11/`; its Image and System.map remain in the remote
   Actions artifact. Provider-enabled run 46651294667 compiled the Image/core
   and all 664 device modules but failed the unchanged ten-entry coverage gate.
   Its 784-module archive passed an offline replay through the canonicalized
   ELF collector: export/CRC agreement and Goodix ownership checks pass. The
   separate audit found 143 duplicate export names across 68 module pairs and
    three differing CRCs; no load set is validated. Run 46671115926 completed
    with current-source verification and both audits passing in CI. Image/core
    and all 664 device-module links passed, but the unchanged ten-entry coverage
    gate keeps the overall result at failure. It captured 784 module ELFs and
    confirmed 143 duplicate export names, three differing CRCs, 152 ambiguous
    imports and no signature trailers. Compact evidence is now retained under
    `evidence/bsp-diagnostics-24/`; no load set is validated. See
   [BSP-BUILD.md](BSP-BUILD.md) for evidence and blockers.

The sensor ABI comparison also found seven differing shared constants against
Xiaomi stock. Source evidence and limits are in [BSP-BUILD.md](BSP-BUILD.md).

AW8697 allocation fixes at `8b77136` have a new
[module-link check 46519180941](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46519180941).
It passed compilation, modpost and linking with the same CFI-enabled baseline
and compiler. The allocation fixes are now covered by a passing module build;
runtime allocation-failure injection has not been performed. The allocation
audit and remaining streaming issues are in [AW8697.md](AW8697.md).

AW8697 transfer-count and ring-write bounds fixes are published at kernel
revision `5b12ee78e2bc27ea23536014a0fe8f33aba104c8`. Serial host checks pass,
including reproduction of the previous source's incorrect empty-read count.
Their full module check
[run 46532600520](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46532600520)
passed at tooling revision `45ff9760c1fed3fb2ebb64e87b7393e64442fae6`, including
the serial host checks, compilation, modpost and module linking. Logs and
diagnostics are preserved under `evidence/aw8697-module-link-4/` and alongside it.
Additional sysfs changes now delay EOF until final bytes are accepted, wake the
prefill worker on each chunk, reject excessive periods and return partial
progress on interrupted writes. The expanded host checks pass and reproduce the
previous premature-EOF failure. Full module compilation of these later changes
passed in [run 46534524071](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46534524071)
at tooling revision `fde8b4982a98c8715fa69841bd0a9061dbc913c1`, including host
checks, compilation, modpost and linking. Evidence is preserved under
`evidence/aw8697-module-link-5/` and alongside it. Matching kernel staging sources are at
`53d44a4602a06c04a5da1419c182cf3c5ff74d80`. Concurrency, firmware, ioctl,
device lifetime and hardware streaming remain open.

The next ring-core correction adds acquire/release producer/consumer index
publication, removes shared free-space scratch state and waits on actual space
or forced exit. Serial checks pass. A new actual-source C11/pthread test passes
4 MiB of patterned concurrent transfers with an advisory-size observer and
coordinated blocked-writer space/cancellation wakeups. Full Android module
validation of these changes passed in
[run 46552269407](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46552269407)
at tooling revision `1f8325dc7befb5dfac0c56ab93661c7139a41ff3`: both host
suites, compilation, modpost and module linking passed. Evidence is preserved
in `evidence/aw8697-module-link-6/`, with the Actions log alongside it. Matching
kernel ring sources are at `68ed935010a18f89e686075ecf3c949401fad56e`.
The single-producer/single-consumer
contract still needs enforcement across sysfs writers, reset and remove;
firmware/open-file lifetime, prefill, underrun and ioctl work remain unresolved.

The diagnostic BSP run is expected to expose missing everpal coverage; neither
that check nor a generic ACK build establishes an everpal kernel.

## Next actions

1. Preserve the completed diagnostic build evidence, map genuine everpal
   project/revision and charging policy, and resolve the ten hardware-coverage
   mismatches without disabling required functionality. Complete vendor, GPU
   and connectivity coverage and validate device-module dependencies/signatures.
2. Complete AW8697 firmware/open-file/remove lifetime, misc ioctl ABI and
   ringbuffer synchronization before hardware use; repeat module-link validation
   after driver changes, then verify loading, signatures and runtime CFI behavior.
3. Convert the verified legacy board pinctrl/device settings to the 6.6 bindings.
   The pinned reference generator now reproduces the published evergo include
   exactly except its timestamp and regenerates evergreen from its own DWS.
   [BOARD.md](BOARD.md) records provenance, reproducible checks and the remaining
   binding/DT/hardware validation. All 189 legacy muxes per board match both
   pinned 6.6 binding and runtime function names. Bias/direction/output handling,
   ownership, initialization order and omitted GPIO65–76 still need review.
   An actual-source parser/setter experiment rejects a direct generic pinconf
   mapping: Schmitt-disable overrides input direction for nine entries per board.
   Resolve that coupling and identify the legacy tuple consumer before conversion.
   No generated include is integrated into 6.6.
4. Continue the board/subsystem work in [UNRESOLVED.md](UNRESOLVED.md).

No everpal 6.6 boot, runtime test, flashable image or release is available.
Full kernel checkouts stay on runners; local work remains compact.
