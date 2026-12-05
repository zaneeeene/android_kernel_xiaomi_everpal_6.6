# Unresolved work and limitations

No task in this document is a decision to abandon a driver. Nothing has been
declared impossible. No flashable everpal 6.6 kernel is available yet.

## DS28E16 continuation (2026-12-05)

The dedicated battery BSP workflow now stages the real built-in authentication
and GPIO53 drivers with the matched power-supply patch and checks the linked
ARM64 kernel. Initial run 47466425878 failed on the removed GPIO API, malformed debug
format and oversized HMAC frame. Corrected-source validation is pending. The crypto continuation
fixes the inherited 200-byte SHA3 output overrun and unsafe HMAC lengths/stack
usage; independent host digest checks pass. Native validation is pending.
[DS28E16.md](DS28E16.md) records the incomplete raw-data property callbacks,
transaction/global-state locking, MMIO ownership, affinity helper, profile
refresh and runtime requirements. No required driver is dropped or stubbed.

## BUILD-001: build validation

The ACK baseline build is separate from the MT6833 BSP build. The imported
vendor configuration spans several SoCs. Required everpal symbols must be
identified from stock configuration and device tree, then checked after
olddefconfig. Keep failing compiler diagnostics; do not disable failing drivers
to make a green build. Build all selected modules, GPU and connectivity stacks,
and verify symbol dependencies and signatures before packaging.
The unchanged generic ACK Image/modules and the adapted AW8697 full module
link have passed; the latter used CONFIG_CFI_CLANG=y. BSP run 46518787870 passed
configuration and the kernel Image/core-module phase after audited link repairs,
then failed required-everpal coverage and device-module compilation. Header
paths, malformed camera build rules and missing sensor identifiers are tracked
in [BSP-BUILD.md](BSP-BUILD.md). Source ancestry and link repairs are tracked in
[PROVENANCE.md](PROVENANCE.md). These earlier runs did not complete the selected
BSP device-module links. Run 46531919152 cleared the camera/Nanohub compilation failures and
reached device-module modpost. Run 46536694329 cleared the GPIO unload-section
mismatch and exposed 20 unresolved references across six symbols: four OPPO
project-info functions and two SIA audio helpers. Run 46544992849 compiles the
newly reachable SIA sources and composite objects and clears both audio-symbol
errors; modpost still fails on 18 references to the four project-info functions.
An opt-in build mode selects the genuine newer boot/oplus_projectinfo MTK
provider and its serial-number/build-variant parser dependencies. Actual-source
host checks pass. Run 46550901160 passed kernel/core compilation and all 666
selected device-module links, clearing the 18 project-info unresolved references.
Its overall result remains failure: required-everpal coverage has the same ten
mismatches. Evidence is preserved under `evidence/bsp-diagnostics-8/` and in the
adjacent Actions log; complete device-module binaries/symbol tables were not
retained by that artifact. This diagnostic pass does not establish an everpal
hardware build, module loading or boot. The genuine project provider depends
on OPPO CDT/DT properties; its charging-policy use must
be mapped to everpal with source evidence. Do not replace those dependencies
with constant project IDs.
The actual-source policy audit in [PROJECT-POLICY.md](PROJECT-POLICY.md)
reproduces unsigned PCB/engineering error returns for missing OPPO data,
is_project(0) matching unknown project state, optional-feature carry-over and
repeated initialization after required-property failures. Provider OF-node
release, concurrency and procfs lifetime remain unresolved.
The successful diagnostic device build also retains 211 compiler warning lines,
including seven missing-format-argument and thirteen excessive-stack-frame
diagnostics. The core build log has 37 Kconfig warning lines. The full inventory
is `evidence/bsp-diagnostics-8/build-warnings.json`; review and fix substantive
source defects without suppressing their diagnostics.

Staged display corrections address all seven run-9 missing-format-argument
sites and an unbraced guard that unconditionally rejects valid auto-mode
commands. Five actual-source host checks pass, including failing original-source
controls. A separate CCU correction releases parsed node references on both
lookup outcomes; three host checks pass, preserving the returned device
reference. Full ARM64 validation remains pending. Other warnings, display
runtime behavior and CCU consumer/device lifetime remain open. See
[PLATFORM-SAFETY.md](PLATFORM-SAFETY.md).

## MODULE-001: export ownership and loadable module set

K16A run `46937960465` at `bd99644` completed the Image/core build and all 669
selected BSP device-module links, but its strict nine-module audit failed because
both `cmdq_helper_inf` and `mdp_drv_dummy` exported
`mdp_set_resource_callback` with CRC `0x2811d5f8`. Follow-up ARM64 run
`46959278150` at `d28215e` passes the strict nine-module audit after the dummy
adapter was assigned the distinct `mdp_dummy_set_resource_callback` symbol. The
display's callback now has one owner, and independent native-artifact inspection
checks nine modules, 947 import modversions and 28 panel/provider bindings.
That run measured seven required-everpal configuration mismatches. A later
source audit added the separately selected `ONEWIRE_GPIO` prerequisite, so the
current contract has eight unresolved configuration entries. This resolves the K16A
group's duplicate export only; the complete module load set, signatures, board
DT, boot and hardware remain unvalidated. Evidence and the persistent source
checkpoint at `d93791710b74490e67fc9eeef000a800e0ad09d6` are recorded in
`evidence/k16a-module-validation-2/`. Older collision counts below are historical.

Follow-up run 46556786530 again passes kernel/core compilation and all 666
selected device-module links, with the same ten fatal coverage mismatches.
Its inspected artifact now preserves the separate device symbol/build-order
tables and host policy-audit results in `evidence/bsp-diagnostics-9/`.
The 4,741 device export records contain 156 multiply exported names across
69 conflicting module pairs, including seven names with different CRCs.
There is no root/core versus device export-name overlap. The pinned external
modpost rules can permit distinct non-vmlinux owners, but the runtime loader
rejects a duplicate export already present in another module. These modules
have not been validated as a loadable set. [MODULE-EXPORTS.md](MODULE-EXPORTS.md)
records all owners, CRCs, verified source checks and reproducible strict audit.

A staged source patch gives the legacy GT9896S driver's thirteen exports their
own names through its shared header, preserving both implementations and the
current driver's names. Host checks pass; the next ARM64/actual-ELF check is
pending. External legacy consumers must rebuild against the matching header.
The separate GT9886/common-TUI collision exposes missing unregister/lifetime
and error-propagation contracts and remains unfixed. See
[TOUCH-EXPORTS.md](TOUCH-EXPORTS.md). Run-9 counts above remain historical.

The normal/MSSV CCU modules claim identical OF compatibles; the existing MSSV
IPC-send body returns success without transport and is not accepted as working
everpal functionality. LPM v1/v2 register different callback layouts under
the same export name, and the legacy MT6833 Kconfig dependency does not match
its build gate. These require source/ELF consumer and real Kconfig review;
neither CRC matching nor renaming alone resolves the ownership contracts.
[PLATFORM-SAFETY.md](PLATFORM-SAFETY.md) preserves the pinned source findings.

Establish actual board requirements, preserve every required function and
resolve shared/global export ownership and ABI differences in real sources.
Prove any platform-alternative packaging decisions from hardware/source evidence;
do not discard required drivers, substitute stubs or suppress diagnostics.
Retain module ELF/dependency/signature evidence and validate actual loading
before packaging. modules.order records build order, not a verified device
load sequence. Run 46564880244 reached Image/core-module and all 666
device-module links, but its ELF collector assumed external modules were under
`O=out`; the corrected collector now accepts exact source-checkout paths from
modules.order and copies bytes unchanged before auditing. Required coverage and
all runtime/load blockers remain open. Run 12 included the additional
display/CCU safety patches and reached all device links, but its collector
rejected one legitimate internal `./` path before ELF inspection. Neither
coverage nor hardware validation is inferred from that build.
Provider-enabled run 46651294667 completed the Image/core-module phase and all
664 device-module links, but the ten required-everpal coverage mismatches remain.
Its retained 784-module archive passes a corrected offline ELF replay, including
export/CRC agreement and the Goodix symbol-isolation contract. A separate audit
found 143 multiply owned export names across 68 module pairs, three differing
CRCs and 152 ambiguous imports; no signature trailers were present. Those
counts expose unresolved load-set ownership, not permission to choose or drop
drivers. Run 46671115926 completed the fixed collector, source-blob verification
and ownership audit in CI. Image/core and all 664 device-module links passed;
the same ten fatal coverage mismatches remain. Its 784-module capture confirms
the above collision/import/signature counts. Compact evidence is preserved in
`evidence/bsp-diagnostics-24/`. Required hardware coverage, module loading and
hardware validation remain open.

## BOARD-001: board device trees

Stock evergreen.dts uses NFC on i2c7 and an ST54 SPI node; evergo.dts uses
i2c3. Preserve both variants. Stock references <evergreen/cust.dtsi>, but the
published R source tree has no such file: establish the intended equivalent
from the newer listed Xiaomi trees and compare DWS pin definitions. The stock
overlay syntax and 4.14 phandles cannot simply be appended to a 6.6 DTB.
The stock evergreen DWS source has been found under `dws/mt6853`; its 24
setting differences from evergo are recorded in [BOARD.md](BOARD.md). A pinned
reference generator reproduces published evergo/cust.dtsi exactly except its
timestamp comment, and both board includes have now been regenerated as legacy
evidence. The 6.6 binding conversion, DT compilation and hardware verification
still need to be resolved; these generated files are not integrated into 6.6.
The mux audit matches all 189 legacy entries per board against 6.6 binding and
runtime function names, but does not validate bias, direction, output levels,
ownership or boot sequencing. Omitted GPIO65–76 have no new defaults assigned.
An actual-source generic parser/MTK setter check demonstrates that a mechanical
input-enable plus input-schmitt-disable conversion sets output direction for
nine input-designated entries per board (GPIO42, 95/96, 162/163, 188–191).
The generic parser's property order makes DTS text reordering ineffective.
Resolve independent direction/Schmitt behavior and identify the legacy tuple
consumer and boot handoff before integrating converted states.
Audit reserved memory, TEE/ATF ABI, clocks, pinctrl, regulators, UFS, DTBO symbols,
and bootloader-provided properties before first boot.

## DISPLAY-001: K16A panels and touch

The current K16A continuation supersedes the source-only panel checkpoint below:
both variants have source ports with real DCS tables, timings, MTK callbacks,
checked power ownership and ATA status. A panel-matched recovery-state API and
safe published Novatek reset/VDD/gesture calls replace the panels' legacy global
dependencies. Nine panel, five Novatek API and nine MTK recovery tests pass with
ASan/UBSan. Genuine Kconfig/provider staging for a complete matched BSP build is
prepared. Initial ARM64 run `46935197908` passed 111 host checks but failed
before BSP configuration/compilation on an overlay reference to the nonexistent
`kernel_device_modules-6.6/drivers/Makefile`. Registration now targets the real
root `Kbuild`; fourteen panel/overlay host checks use pinned real build files,
evaluate actual make selections and reject incomplete/ambiguous layouts.
Corrected ARM64 run `46937960465` at `bd99644` completes Image/core compilation,
all 669 selected BSP module links and both K16A modules. Its strict panel audit
fails on the MDP ownership ambiguity described in MODULE-001. Independent
inspection checks nine matching hashes and all 28 panel/provider CRC bindings
without declaring the group loadable. Eleven synthetic ELF verifier tests pass,
including a fatal matching-CRC duplicate-owner case. Seven required-everpal
configuration mismatches remain. The selected source checkpoint is published in
the kernel fork on `everpal-k16a-integration` at `39187b35`; native artifacts and
publication read-back are recorded in `evidence/k16a-module-validation-1/`.
Converted board DT,
module loading/signatures, other ODM/Xiaomi display consumers, boot and hardware
validation remain open. See [K16A.md](K16A.md).

The LM36273 dependency now has a real stock-derived provider port in
`drivers/lm36273/`. Ten host tests cover the stock register/brightness contract,
I2C errors, HBM behavior, boot calibration and provider lifetime. A dedicated
strict ARM64 compile/modpost/module-link run `46929470675` at source `953b0d1`
**passed**; its compact independent report is retained in
`evidence/lm36273-module-validation-1/`. Six additional evidence-rejection
tests pass locally. The panels
must still consume the typed variant API and handle provider
errors/deferred availability, preserve their own GPIO/DVDD/gesture sequences,
and integrate the provider/DT in the actual BSP. No bias voltage, backlight,
module-load or hardware behavior is validated. See [LM36273.md](LM36273.md).

Both stock K16A panel sources are now pinned from evergo at
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d`, along with the exact matched BSP
panel-extension and panel Kconfig/Makefile inputs. The six-test source audit
checks both variants' DCS init counts and commands, advertised 50/60/90 Hz
modes, distinct porch values, and shared power resources in both stock DTS
files. It also confirms the matched BSP does not yet select either K16A panel.
This is source evidence only; no panel driver has been ported or built. See
`evidence/stock/k16a-panels/`, `evidence/k16a-panel-api/`, and
`scripts/test-k16a-panel-source.py`.
The NT36672C controller now exposes the gesture-wakeup request through
`nvt_touch_gesture_wakeup_enabled()`, so a future panel adapter can preserve
the stock gesture/bias policy without reading `struct nvt_ts_data` directly.
Four host tests cover the exported accessor, valid-mode publication, lifecycle
clearing and compiled on/off behavior. The K16A panel has not consumed this API
or been built; the stock panel-dead provider and LM36273 panel/BSP integration
remain unresolved. The LM36273 source port is recorded above.

The stock panel-dead provider is now located in
`drivers/gpu/drm/mediatek/mtk_disp_recovery.c` at the locked stock revision
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d`, Git blob
`d9e5c44d01b7d67975bf835442d9bd0a02de30aa`.
`get_panel_dead_status()` reads `is_panel_dead`: the worker sets it before
recovery, clears it after a successful recheck, and leaves it asserted after
exhausted retries. The port's queued touch-recovery request is not equivalent
to that state. A panel-matched status API must preserve these transitions and
context lifetime without taking the display commit/CRTC locks recursively from
panel callbacks. The exported Novatek reset/VDD helpers still dereference the
global `ts` and discard several SPI failures; their lifetime and error contract
must be repaired before the panels consume them.

The display-recovery continuation replaces the missing stock recovery global
with a panel-matched request queued to the real MTK worker. Eight provider and
four consumer tests pass with ASan/UBSan, including teardown races, suspended
dispatch and provider-error retry handling. Run `46801029664` compiles the real
BSP provider/CRTC and touchscreen object, builds the Image/core modules and
links all 664 selected device modules. Run `46805649570` then fails because the
Xiaomi bridge is emitted under the core output tree, not the external device
module tree. Matching touchscreen modpost/link and independent verification
are not reached. The core-tree lookup and staged-source/configuration checks
have five new regression tests. The later full-module attempts are recorded
below. Final touchscreen linking now passes; panel integration and hardware
behavior remain open. See [DISPLAY-RECOVERY.md](DISPLAY-RECOVERY.md).

The full-module run `46882251961` completed the Image/core build and all
664 device-module links, linked the staged Xiaomi and hardware-info providers,
and compiled the controller. Touchscreen modpost then reported missing imports
of the explicit VFS namespace used by stock manufacturing-CSV and firmware
partition-dump output. The controller now declares the namespace without
disabling those stock paths, and independent artifact checks require both
matching kernel export CRCs and the module's ELF import-namespace metadata. A
fresh strict modpost and final module-link result were still needed then. This
explicit import restores the stock factory/partition output paths for linking;
it does not by itself justify or validate filesystem I/O from a touchscreen
driver. Review a userspace-owned diagnostic-output path before hardware release.
The following run completed strict modpost and final linking.
Run `46895974736` at source `f26c021fde9b16604ef423aabfa423188d68428c` now passes
strict modpost, final touchscreen module link and independent five-module
ELF/CRC/namespace verification. Image/core and all 664 BSP device links pass.
This closes only the NT36672C module-link checkpoint. The required Everpal
configuration gate still reports ten unresolved selections; no full-target
readiness, module loadability, signature trust, board-DT integration, boot or
hardware result is established.

The hardware-info continuation replaces the raw Tp_name consumer import with
the real bounded hardwareinfo_set_prop provider API. Its original ioctl header
is byte-identical, all 38 GET mappings are checked against stock, and seven
provider/fault/lifetime/concurrency tests pass for built-in and module host
fixtures. The touchscreen adds publication-error coverage. All 46 targeted host
tests pass; ARM64 provider compile/modpost/link passed in `46797345835` at
`fa6cdf1`. Other identity
producers, legacy raw-writer synchronization, module bootconfig input, BSP
integration and device validation remain open. See [HARDWARE-INFO.md](HARDWARE-INFO.md).

The main-controller SPI setup now preserves MTK controller_data ownership and
uses clock-derived native 6.6 delay fields, with exact source-clock-count
quantization checks and explicit failure paths. Three new sanitizer tests pass,
including sixteen actual-source register/ownership comparisons. Real hardware
timing and cached-versus-dynamic clock-rate behavior remain unvalidated. The
Xiaomi module-selection gates and VDD recovery prototype are corrected. First
genuine-BSP controller run `46789485857` passed bridge linking and support-object
compilation but failed on GPIO/display guards and unused bookkeeping. The next
revision uses the pinned real MTK blocking display chain with serialized
dispatch and callback drain, and the 6.6 GPIO lookup API with explicit lookup/IRQ
errors. Five additional sanitizer tests pass, bringing targeted host coverage
to 38 tests. Real suspend/resume transport-error handling, wake balance, panel
lock ordering, display doze/ESD mapping, full module modpost/link, DT and runtime
remain unresolved. ARM64 run `46792126485` passes main-controller/support
compilation and the combined-object link at source `5540d33`. Independent
verification matches all nine retained object/module hashes and AArch64 ELF
headers. That historical combined object retains Tp_name and g_trigger_disp_esd_recovery imports
absent from the historical full BSP exports. The separate bridge module passes
modpost/link; no final NT36672C .ko has been linked. Exact evidence is retained
in `evidence/nt36672c-controller-validation-2/`.

Both panel-k16a-36-02-0a-vdo.c and panel-k16a-42-02-0b-vdo.c require DRM and
MediaTek panel-extension API adaptation. Stock includes removed drmP.h and
direct Novatek global state and recovery hooks. Port the hooks with locking,
suspend/resume, ESD recovery and Xiaomi display-feature ABI intact. Implement
and build GT9886, GT9896S and NT36672C variant support; do not select Camellia's
FT8722 or assume its panel timings, bias sequencing or firmware are suitable.
The stock panels share DT resources but have different init commands and porch
timings; keep both variants and preserve their own tables. Replace the obsolete
panel/ODM notifier calls with the matched blocking MTK notifier contract, and
remove direct touchscreen-global ownership rather than importing an untracked
symbol. Map the LM36273/backlight and panel-dead recovery providers before
integration. Fix the stock DVDD helper's uninitialized error result while
preserving the 1.3 V supply contract. The source/API audit is wired into the
touch-module diagnostic workflow; it does not substitute for driver compilation,
modpost/linking, DT selection or hardware validation.
Pinned source and actual-Kbuild checks now establish that the stock NT36672C
uses SPI1/`novatek,NVT-ts-spi`; BSP `NT36672C_I2C` is an I2C/`mediatek,cap_touch`
implementation and is not an accepted replacement. The stock Xiaomi touch
feature bridge is being ported with real ioctl and palm-sensor callbacks,
fault handling, reference-counted open-file lifetime and callback unregister.
Its host checks pass with sanitizers; run `46691437141` also passes real ARM64
compilation, modpost and linking of the bridge. Its exact source is now
integrated at staging `90d36c202436b76a981af879832a8bf0f5e51291`; full BSP run
`46695355098` passed Image/core and all 664 device-module builds. ELF capture
checked 785 modules, while nine required-everpal coverage mismatches remain
fatal and module ownership/loading blockers are unchanged.
The complete SPI client, firmware, panel hooks and board DT remain open. An initial stock
SPI transfer-bound/count repair passes sanitizer checks and original-source
controls, but is not yet integrated into a complete 6.6 controller port. The
continuation sources under `drivers/nt36672c/` now include that correction,
proc_ops conversion and bounded diagnostic output with actual append offsets.
Four ASan/UBSan host tests pass, including original-source failure controls;
ARM64 support-object compilation passes in `46784815552`; main-controller and
combined-object compilation additionally pass in `46792126485`. Final module
modpost/link remains open.
Follow-up registration repairs allocate factory buffers before publication,
unwind all partial failures and remove owned factory entries before freeing
their buffers. Three additional sanitizer tests cover every allocation/proc
creation stage and reproduce the original defects. Complete global-state
lifetime against non-proc callbacks, concurrent manufacturing access and
per-open result snapshots still need repair before integration or loading. See
[TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md).

Run `46714251742` failed strict NT36672C support-object compilation on missing
prototypes and real cleanup defects. Follow-up source repairs and three new
switch-callback sanitizer tests pass locally; repeat ARM64 support-object
validation now passes in `46784815552`. Switch reads bound copies, use per-file
offsets and propagate transport errors; writes retain valid commands/ranges while rejecting malformed
suffixes and propagate failures without allocating cleanup buffers. The main
client still expects stock SPI-controller timing/bit-order fields, DRM panel
notifiers and hardware-info/display providers unavailable in the generic ACK
headers. Port these against the genuine BSP contracts before combined linking.
Per-open factory snapshots and non-proc/global lifetime remain unresolved.

Follow-up `46783198378` cleared the earlier strict errors but exposed the
built-in-only metadata hook in module builds. The subsequent bounded bootargs
fallback/persistent metadata copy passes four sanitizer tests; bootconfig-only
input remains unmapped. Four additional tests cover safe panel/firmware
selection and DRM provider errors. Support objects now pass in `46784815552`;
main-controller changes compile in `46792126485`. The stock SPI timing
values are controller-clock counts, whereas 6.6 delay fields have explicit time
units; the current conversion is source-backed and host/compile tested, with
board-clock/timing behavior still unvalidated. Pinned source receipts are in
`evidence/nt36672c-controller-api/`.

Support-object run `46784815552` now **passes** at source
`c806223497d3a80690c91ff38ee8849970042fc4`. Firmware, extra-proc and manufacturing
objects compile with the pinned ACK configuration/clang and W=1. Independent
artifact verification checks their hashes, AArch64 ELF headers and expected
globals. The bridge also passes modpost/link, and its export CRCs match its
symbol table. Thirty local tests and the workflow's 27 host tests pass. Exact
evidence is retained under `evidence/nt36672c-support-validation-2/`. This closes
the support-object compilation checkpoint only. The NT36672C main controller
was not compiled or linked; BSP integration, full target coverage, module
loading, DT/boot/hardware validation and the lifetime/dependency work above
remain open.

## POWER-001: charging, fuel gauge and battery authentication

Port SC8551 and LN8000 with the stock charger manager and charge-pump policy.
Preserve overvoltage/current/temperature protection, JEITA, USB-PD policy and
the board's battery profiles. Port Maxim DS28E16 and Xiaomi one-wire handling;
stock requires both `BATT_VERIFY_BY_DS28E16` and the separate `ONEWIRE_GPIO`
provider, and the target 6.6 power-supply API lacks the stock authentication
properties. See `evidence/ds28e16-source-audit/` for pinned source and ABI mapping.
An unpublished source scaffold now carries the stock Maxim/one-wire code. Its
26-test `scripts/test-ds28e16.py` suite executes the actual power-supply
callbacks and one-wire timing routines against host doubles, verifies the GPIO53
register contract against both stock DTS files, and dry-runs the power-supply
patch against captured 6.6 files. The provider has managed GPIO ownership,
checked mappings and probe/remove publication, but still consumes legacy scalar
MMIO addresses rather than reserved 6.6 resources; per-primitive locking does
not serialize a complete authentication transaction. It has not been compiled
against the target kernel or integrated into BSP Kbuild. Complete property ABI,
board-DT work, and module/hardware validation remain open.
Camellia's QC2-only policy and 100k NTC values are not everpal evidence.
Validate cold/hot rejection, high-temperature reduction, power-off charging,
unplug, recharge, capacity and suspend on real hardware.
Pinned stock sources and GNU make controls show that CHARGER_SC8551 also
selects pd_policy_manager.o, which discovers either SC8551 or LN8000 supplies.
Preserve both required pump drivers, their supply-name ABI and the shared stock
PD/JEITA policy during the 6.6 port; an OPPO provider link does not implement it.

## CAMERA-001: sensors, calibration and legacy vendor ABI

Stock selects s5kjn1sunny, ov50c40ofilm, ov16a1qofilm, ov16a1qqtech,
imx355ofilm and imx355sunny. Port these exact variants and their calibration,
power sequencing, lens, flash, CCU and ISP paths. Preserve ION/dma-buf, ioctl
layouts, compat ioctl and buffer-lifetime rules required by stock camera HALs.

## STUB-001: reference contains placeholder implementations

Camellia HEAD unconditionally builds drivers/misc/camellia_stubs. It exports
constant project/PCB identification, success-returning device registration,
ENODEV camera PMIC helpers and empty camera charging-state callbacks. The
evidence copy is not integrated into the current staging branch. The audited
AW8697 source is now wired into the next disposable BSP import, but it does not
make the board port complete. Trace each caller, preserve real board behavior,
and resolve cross-module dependencies. An unrelated OPPO
PMIC path may only be excluded after board evidence proves it is absent;
required everpal functions need real implementations. Audit other vendor
placeholders too; identifying this module is not an exhaustive stub audit.

## AUDIO-001 / INPUT-001

Port SIA8109/SIA81xx and evergreen AW87xxx rather than Camellia FS1815;
verify routing, calls, capture, headset, FM and offload. Port AW8697 haptics,
including firmware, calibration, interrupts and all expected userspace controls.
Verify Goodix/FPC fingerprint variant detection and trusted-world interaction.

AW8697 source/API work and compiler evidence are tracked in [AW8697.md](AW8697.md).
The first object CI run was falsely green because a pipeline hid compiler
errors; it must not be counted as a successful compile. Stock misc ioctl
commands are unimplemented, and firmware/open-file/timer/work lifetime and
ringbuffer concurrency remain release blockers. Acquire/release publication and
local occupancy calculations now pass serial and single-producer/single-consumer
pthread checks, including blocked-writer wakeups and 4 MiB of patterned transfer.
Run 46552269407 passed host suites, Android compilation, modpost and module
linking for that follow-up; multiwriter/reset/remove
serialization and a cancellation-completion handshake are still absent.
Do not load this driver on
hardware until those paths have been corrected and verified.

## RUNTIME-001: remaining shared platform coverage

Validate CPU/GPU DVFS, thermal protection, modem/VoLTE, connac1x Wi-Fi/BT/GPS/FM,
SCP sensors, UFS/RPMB, encryption, USB, NFC/eSE, IR, video codecs, DRM/Widevine,
SELinux enforcing, suspend/resume, wake sources and long-term stability on
stock and each target port ROM. 4.14 vendor modules are not ABI-compatible
with 6.6; rebuild from source and establish correct early loading order.
The pinned BSP and stock sensor headers also differ in OIS, secondary gyro,
elliptic-fusion and sensor limits; the BSP lacks stock's secondary SAR type.
The Nanohub compile-guard correction preserves optional feature definitions but
does not establish SCP/HAL event ABI compatibility. See [BSP-BUILD.md](BSP-BUILD.md)
and its reproducible comparison before enabling runtime sensor testing.

## RELEASE-001

Determine current boot image layout and AVB/signing requirements read-only.
Do not copy Camellia flashing or verity-disabling instructions. Verify a recovery
path and collect early console/pstore logs during device testing. Broad ROM
compatibility and a bug-free kernel cannot be established by compilation alone.
The old BSP baseline also needs current 6.6 security/stability integration.
