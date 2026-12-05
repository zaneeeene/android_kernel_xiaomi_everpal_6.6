# MT6833 diagnostic build evidence

## Additional display and CCU safety checks

Tooling revision `c3f7fb5` adds `bsp-display-safety.patch` and
`bsp-ccu-node-lifetime.patch`. Five actual-source display checks and three CCU
lifetime checks pass, including original-source negative controls. These
patches preserve configurations, implementations and export interfaces; they
repair a valid-command rejection, seven malformed logs and parsed-node leaks.
[PLATFORM-SAFETY.md](PLATFORM-SAFETY.md) records exact scope and remaining
runtime/provider hazards. ARM64 compilation of these patches passed in run 12;
the already
dispatched run 46564880244 uses tooling `b467945` and predates these additions.
Run 11 completed its ARM64 Image/core-module and 666 device-module link
phases, but required-everpal coverage still failed. Its ELF collector then
failed because the vendor external-module links were emitted in the runner
source checkout rather than under `O=out`. The next collector revision accepts
only exact modules.order paths from that checkout, copies their bytes unchanged
into evidence, and applies the same ELF/CRC/Goodix checks. It does not invent,
rebuild, strip or load modules. Run 11's compact diagnostics are retained in
`evidence/bsp-diagnostics-11/`; its Image and System.map remain available from
the remote Actions artifact.

## Staged ownership correction and ELF capture

The next tooling revision applies bsp-legacy-goodix-exports.patch in the
disposable runner checkout after the existing repairs. It isolates thirteen
legacy GT9896S symbols while retaining both current and legacy modules and
their implementation bodies. Five host source/export-macro/notifier checks
pass; five ELF parser/capture checks also pass, including exact-byte archive
retention of two synthetic ARM64 fixtures and rejection of a missing module.
[TOUCH-EXPORTS.md](TOUCH-EXPORTS.md) records the ABI change and limitations.

After compilation, a separate always-run step extracts actual ELF imports,
export CRCs, modversions, dependency metadata and signature trailers. It
verifies actual exports/CRCs against the retained symbol tables and checks
the distinct Goodix families plus unchanged current-driver CRCs. All unmodified
linked .ko files are archived separately with Image and System.map. Compact
diagnostics retain the report, source-consumer scan and focus module files.
No module is stripped or loaded, and no signature is cryptographically
validated. vmlinux is not retained. Failure to capture expected modules or to
satisfy the Goodix/ELF contract is fatal to this inspection step; existing
compilation and required-everpal coverage failures remain fatal independently.
ARM64 compilation of this correction was reached by run 12; actual ELF
inspection was blocked only by the collector path assumption and the harmless
internal `./` component. Run 13
([46581449430](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46581449430))
completed with the canonical-path collector and the same source-backed safety
patches. Its phase results are coverage 1, kernel/core modules 0, device
modules 0, and Image present. The collector reached actual linked module
inspection but stopped on a legitimate repeated non-critical ELF section name
(`.rela.text`) before writing the final report/archive. Compact diagnostics are
retained in `evidence/bsp-diagnostics-13/`; the failed collector log is not
ELF/load evidence. A follow-up parser revision now permits repeated relocation
section names while continuing to reject duplicate `.symtab`, `.modinfo` and
`__versions` tables; its seven host regression tests pass. The ten required
everpal coverage mismatches remain unchanged.

Run 12 ([46573654427](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46573654427))
completed the same provider diagnostic with the display and CCU lifetime
patches. It reached the Image/core-module phase and all 666 device-module
links, but the collector rejected the legitimate order entry
`kernel_device_modules-6.6/drivers/dma-buf/heaps/./mm_boost_pool/oplus_boost_pool_mtk.o`.
This was an over-strict path check; it did not inspect any ELF file. Run 13
uses a collector that accepts internal `./` components after canonicalization
while still rejecting traversal and escaped paths. Run 12's compact diagnostics are in
`evidence/bsp-diagnostics-12/`; its Image and System.map remain in the remote
Actions artifact. Compilation and ELF/export contracts remain separate from
everpal coverage, module loading, boot and hardware operation.

## Run 46651294667 and canonical export-owner audit

[Run 46651294667](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46651294667)
used the provider-enabled diagnostic on staging revision
`5e3f885c2782977c95641a6e654a52851c0afc97`. The kernel Image/core-module phase
and all 664 selected device-module links passed. Required-everpal coverage
remained incomplete for the same ten entries; `phase-results.json` records
coverage 1, kernel/core 0, device modules 0, and Image present. The exact
configuration deltas are in the run's `everpal-coverage.log`.

The collector inspected the complete 784-module ELF set but rejected one
export-table owner because vendor `Module.symvers` spells its path with an
internal `/./` while the linked ELF path is canonical. The retained
`mt6833-linked-elf-23` artifact was replayed unchanged through the corrected
collector: all 784 modules match build order, the ELF exports/CRCs match both
symbol tables, and the 13-symbol Goodix isolation check passes. The replay found
152 ambiguous imports, no import CRC without a retained owner, and no appended
module-signature trailers. This is ELF evidence only, not a loadability result.

The separate ownership audit canonicalizes internal `./` components in both
symbol providers and build/link paths. It reports 143 duplicate export names
across 68 module pairs, with three names carrying differing CRCs and no
core/device export-name overlap. All 664 device-module binaries were retained;
the load set is still unvalidated. The pinned module-loader source blobs at
staging revision `5e3f885c…` were independently checked against the ACK pin.
Run [46671115926](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46671115926)
completed that source check and the canonical ELF/ownership audit in CI on
December 1, 2026. Image/core and all 664 selected device-module links passed;
the unchanged ten fatal coverage mismatches keep the overall result at failure.
The collector captured all 784 module ELFs, verified build-order/export/CRC
agreement and passed the Goodix isolation contract. It found 152 ambiguous
imports, no import CRC without a retained owner, no duplicate module names and
no appended signature trailers. The separate audit confirms 143 duplicate
export names across 68 module pairs, including three names with differing CRCs.
`load_set_validated` remains false.

Compact diagnostics are retained under `evidence/bsp-diagnostics-24/`: the
verified run metadata, source-blob verification, exact configurations, compiler,
build/coverage logs, symbol and order tables, warning and ownership reports, and
SHA-256 manifest. `module-elf-summary.json` is explicitly a summary of the full
remote report; it records that report's byte size and SHA-256 rather than
claiming to contain its complete per-module inventory. The full report is in
`mt6833-diagnostics-24`; unmodified Image/modules remain in `mt6833-linked-elf-24`.
There is no pending run or completion watcher for run 46671115926.

## Xiaomi touch-feature bridge integration

Standalone ARM64 run `46691437141` passes actual bridge compilation, fatal
modpost, module linking and ELF inspection against the exact successful ACK
baseline and Android clang r510928. `evidence/xiaomi-touch-module-link-1/`
retains unmodified module bytes, symbols, source/run identity, host checks and
hashes. The bridge implements the stock ioctl/palm-sensor interfaces; it does
not supply the missing NT36672C SPI controller or board nodes.

Import run `46694658011` passes the history/idempotence/selection checks and
publishes the byte-identical provider plus native touchscreen Kconfig/Kbuild
entries at `90d36c202436b76a981af879832a8bf0f5e51291`. Its sole parent is the
previous staging revision. Independent source read-back verifies all four
provider files and the exact seven-path commit scope, preserved in
`evidence/xiaomi-touch-bsp-staging.json`. The diagnostic fragment now selects
this real implementation; none of the required-target acceptance entries is
removed or weakened.

Provider-enabled full BSP run `46695355098` is active with porting revision
`4ce1489957800c462e96138777ff803a8447e438` and workflow revision
`3850cc6e78c31feb6e797b462175322639b0ee9a`. It retains source-blob verification,
fatal coverage, actual ELF capture and ownership/warning audits, and adds the
bridge, SPI prerequisite and staging host checks. Full compilation, resolved
coverage and ELF outcomes for this integration are pending. Earlier ten-entry
counts above remain the last measured coverage results until this run finishes.
See [TOUCH-TRANSPORT.md](TOUCH-TRANSPORT.md) for the actual source changes and
remaining client/DT/runtime requirements.

## Run 46518787870

[Run 46518787870](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46518787870)
used unmodified staging branch revision
`4d671a384c087dd68f83b20ea251570c43b4ef27`, plus audited disposable-checkout
link repairs from orchestration `2f29d2644f866340cfd77a435f63620bb78b8606`.
Its overall result is **failure**.

The configuration completed after 43 link repairs. Three links remain unresolved:
two refer to external build-tool prebuilts, and one refers to an absent OPPO
device-tree source directory. The trace_sched_assist header resolved through a
repaired parent link. Exact link targets and changes are in
`evidence/bsp-diagnostics-3/layout-repairs.json` and `layout-repairs.patch`.

| Phase | Outcome | Evidence |
| --- | --- | --- |
| Configuration | Completed | config.log, requested.config, resolved.config |
| Everpal coverage | Failed: ten mismatched entries | everpal-coverage.log |
| Kernel Image and core modules | Completed, including vmlinux, BTF, Image and core module links | build-kernel.log |
| MediaTek device modules (`M=kernel_device_modules-6.6`) | Failed during compilation, before complete modpost/link | build-device-modules.log |

All evidence paths in that table are under `evidence/bsp-diagnostics-3/`.
The full Actions step log is `evidence/bsp-diagnostics-46518787870.log`.
The workflow did not retain the Image or vmlinux binaries; the compiler log
establishes completion of this phase. Device modules are built separately by the
vendor Kbuild when DEVICE_MODULES_ALLOW_BUILTIN is disabled. A successful first
phase therefore does not establish a complete BSP build.

Missing everpal coverage includes SC8551, LN8000, DS28E16, both K16A panels,
Xiaomi touchfeature, exact touch and camera lists, SIA8109 and AW87xxx. The
diagnostic configuration has not been changed to hide these mismatches.

## Compiler failures and corrections

The following corrections are recorded in `patches/bsp-build-paths.patch` and
`scripts/build-bsp.sh`. They retain all selected drivers and implementation
logic. Run 46527242016 cleared these compiler errors; the full device-module
build still failed at the separate camera-selector and Nanohub issues.

| Compiler failure | Cause and correction |
| --- | --- |
| Charger cannot find mt-plat/mtk_boot_common.h and tcpci.h | Include directories still refer to kernel_device_modules beside the kernel root. Use DEVICE_MODULES_PATH. |
| DMA boost pool cannot find mtk_page_pool.h | A relative include traverses a symlink to a vendor source location. Include by name through the real device-module heap directory. |
| SLC sources cannot find gpufreq_v2.h and QoS headers | Relative paths assume a different source layout. Use named headers with explicit device-module GPU/QoS include directories. |
| Camera clang invocation contains literal imgsensor_isp6s_mon-objs and += | A dangling continuation absorbs an object-list assignment into ccflags-y. Separate assignments and qualify camera_hw/imgsensor_cfg_table.o. |
| Cross-scheduler cannot find vhost.h | Its Makefile expects KERNEL_SRC, which the diagnostic command had not supplied. Pass the actual kernel root. |

`git apply --check` is required before applying the source patch. The resulting
full Git diff is saved as build-repairs.patch, alongside the link-only patch.
The patch was checked against exact source excerpts, and a GNU make check
verified the corrected camera flags and object list independently.

Subsequent runs also record phase exit codes and Image presence in
phase-results.json. Coverage remains a failing phase until all required target
symbols and exact hardware lists are satisfied.

## Follow-up validation

[Run 46527242016](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46527242016)
tested the header/build-path patch and phase-result recording at orchestration
`db9978d82984b26ce1633220dab3e8b22609e9e5`. Its overall result is **failure**.
It predates the camera-selector and Nanohub guard changes below; do not count it
as validation of those changes.

`evidence/bsp-diagnostics-4/phase-results.json` records coverage exit 1,
kernel/core-module exit 0, device-module exit 2 and Image present. Its device
module log no longer reports the repaired charger, DMA boost-pool, SLC or
cross-scheduler missing headers, nor the malformed clang arguments. It contains
seven remaining compiler/make error lines: two missing camera fallback objects,
three undefined Nanohub IDs and two duplicate-case follow-on diagnostics. The
coverage check still reports the same ten target configuration mismatches.
Logs, resolved configuration and exact repair patches are preserved under that
evidence directory, with the Actions step log alongside it.

[Run 46531919152](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46531919152)
tested orchestration `ae8768df0243e104e0c9735a4472016b16223c6b`, including
the camera selector, Nanohub guards and host regression checks below. The host
checks and compilation passed, reaching device-module modpost. The overall
result remains **failure**: modpost found unresolved symbols and a section
mismatch, and the required-everpal coverage check still failed. Evidence is
preserved under `evidence/bsp-diagnostics-5/` and in the adjacent Actions log.
Phase results are coverage 1, kernel/core modules 0, device modules 2, Image
present. That run did not complete device-module linking.

Further investigation preserved pinned source excerpts and blob IDs under
`evidence/bsp-platform-audit/`, with a source manifest in sources.json.

- The camera Kconfig declares MACH_CAMERA_MT6833, but the published overlay does
  not set it. Both camera Makefiles test for y, then select mt6853 with derived
  platform mt6833 and project k6833v1_64. The existing camera_hw_mt6833 and
  seninf_mt6833 directories contain their implementation files. The additional
  `configs/mt6833-diagnostic.config` enables that selector explicitly. Host GNU
  make checks confirm selection of both real implementation objects and removal
  of the invalid fallback seninf object paths. The OPPO diagnostic sensor list
  remains diagnostic; the required everpal list remains unchanged.
- The Nanohub IDs are present in hf_sensor_type.h **only inside**
  CONFIG_OPLUS_FEATURE_SENSOR_ALGORITHM. The switch cases lacked that guard,
  while the diagnostic config leaves the feature disabled. The additional
  `patches/bsp-nanohub-feature-guards.patch` matches those cases to their existing
  header condition. No enum values or Kconfig feature selections change. When
  the feature is enabled all three cases remain available. The standard gesture
  cases remain available in both configurations.

`TMPDIR=<temporary-directory> python3 scripts/test-bsp-platform.py` applies both
patches to pinned excerpts, reproduces the original disabled-feature compiler
failure, verifies event payloads with the feature enabled/disabled, and exercises
actual camera Makefile selection. All three host tests passed. A subsequent
runner build 46531919152 also compiled the affected sources with Android clang.

## Modpost blockers from run 46531919152

- `get_eng_version`, `get_project`, `get_PCB_Version` and `is_project` are
  unresolved in charging, battery, keypad, display and modem modules. Modpost
  prints only ten reports by default and says ten more were suppressed. The
  printed reports are symbol/module pairs, not ten unique missing functions.
- The real MediaTek provider exists in
  `vendor/oplus/kernel/system/oplus_project/gki_mtk/oplus_project.c` and exports
  all four functions. Its parent Makefiles require OPLUS_FEATURE_OPROJECT, which
  is unset in this diagnostic configuration. The external device-module Kbuild
  also does not traverse the vendor system project-provider directory. Enabling
  a Kconfig symbol alone does not demonstrate provider compilation or linkage.
- That provider reads an `oplus_project` DT node and OPPO CDT properties such as
  nProject, nPCB and eng_version. They have not been mapped to everpal bootloader
  data or device-tree bindings. Preserve genuine everpal revision detection and
  policy rather than supply constant-return functions to satisfy modpost.
- Source audit of `vendor/oplus/kernel/charger/oplus_charger.c` shows engineering
  version affects charging current, low-temperature limits, charge timeout and
  high-temperature shutdown paths. This dependency needs real board/policy work.
  The v1/oplus_charger.c path is a symlink; the evidence manifest records its
  link blob and the canonical target blob separately.
- The section mismatch is in `oplus_gpio`: module cleanup is annotated __init.
  `patches/bsp-modpost-diagnostics.patch` changes oplus_gpio_exit to __exit so
  module unload code is retained in the proper section. The same patch raises
  MAX_UNRESOLVED_REPORTS from 10 to 1000 for the next diagnostic run. It changes
  reporting only; unresolved symbols and section checks remain fatal.

Pinned source files and exact blob identities are preserved under
`evidence/bsp-modpost-audit/`. The patch applies cleanly to those exact source
files; full runner validation is
[run 46536694329](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46536694329)
at orchestration `fb70aacbbd9fcdcd73dcc96d44915f4076737ae2`. The GPIO section
warning disappeared. Kernel Image/core modules passed again; coverage failed
with the same ten mismatches and device modules failed at modpost. Expanded
reporting exposes 20 unresolved symbol/module pairs across six unique symbols:
the four project-info functions above plus soc_codec_conf_sia91xx and
soc_codec_conf_sipa. No reports were suppressed. Full logs/configuration/patches
and a parsed reference list are preserved in `evidence/bsp-diagnostics-6/`, with
the Actions step log alongside it. No driver selection was removed and no
project-info stub was added.

## Audio provider traversal

The two additional audio helpers are real exported functions in
`vendor/oplus/kernel/audio/codecs/sia91xx_v3.1.0/sipa_aux_dev_if.c`. The diagnostic
config selects SND_SOC_SIA91XX_V3_1_0=m but leaves OPLUS_MTK_AUDIO_EXT unset.
The device-module codecs Makefile gates the entire audio/ directory on the
extension option, so Kbuild never reaches the independently selected amplifier.
The inner audio Kbuild already gates individual codecs on their own options and
gates the extension's mtk/ directory on OPLUS_MTK_AUDIO_EXT.

`patches/bsp-audio-traversal.patch` traverses audio/ unconditionally and retains
all inner selection gates. It does not enable the extension or change any
amplifier selection. The extended host check follows the actual three-level
make path: it reproduces the missing provider with the old parent rule, reaches
snd-soc-sipa and its sipa_aux_dev_if.o with the fix regardless of the extension
option, and verifies that a disabled codec stays disabled. All four platform
tests pass; see `evidence/bsp-audio-traversal-host-check.log`.

Source blobs and manifests are preserved in `evidence/bsp-audio-audit/`. Full
Android-clang compilation of the newly reachable amplifier was checked by
[run 46544992849](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46544992849)
at orchestration `32d72a466a27235d871937b40bb8d0dd5bba18c0`. The SIA sources,
including sipa_aux_dev_if.o, and both snd-soc-sipa composite objects compile.
The two audio-symbol errors disappear. Device-module modpost still fails with
18 references across the four OPPO project-info symbols; no diagnostics are
suppressed. Kernel/core modules pass, coverage fails with the same ten
mismatches, device modules exit 2 and Image is present. Full logs/configuration,
repair patches, run metadata, hashes and the parsed reference comparison are
preserved under `evidence/bsp-diagnostics-7/`, with the Actions log alongside it.
This run does not complete device-module linking. SIA91xx is part of the imported diagnostic
configuration; these results do not establish everpal SIA8109 support, stock
bindings, calibration or safe playback. The separate SIA81xx option remains
unset, so required-everpal audio coverage remains incomplete.

## Optional genuine OPPO boot-provider diagnostic

Follow-up tracing found a second, newer provider at
`vendor/oplus/kernel/boot/oplus_projectinfo/mtk/oplus_project.c`. Unlike the
older system/oplus_project copy discussed above, its parent boot/ directory
is already reached from the external device-module Kbuild through the repaired
drivers/soc/oplus/boot link. Its Makefile selects the MTK source as the composite
module oplus_bsp_boot_projectinfo when OPLUS_FEATURE_OPROJECT=m. The provider
exports all four missing functions and references serial_no and build_variant.
The real boot/cmdline_parser/oplusboot.c and buildvariant.c export those arrays;
their selection options are also unset in run 46544992849.

`configs/mt6833-project-provider-diagnostic.config` selects precisely those
three existing modules. This fragment is **opt-in**, via BSP_PROJECT_PROVIDER=1
or the workflow's project_provider input. The default diagnostic configuration
is unchanged. The build records diagnostic-mode.json and requires all three
requested options to resolve to m before compiling. Coverage and missing-symbol
checks remain fatal. No provider body, project ID, PCB value, engineering-mode
value or OPPO DT property is fabricated. This is a compile/link experiment;
its passing link does not validate everpal project detection or policy.

`scripts/test-bsp-project-provider.py` checks preserved source blob identities
and follows the actual root Kbuild, boot Makefile, composite-provider Makefile
and parser Makefile using GNU make. All three host tests pass: disabled features
select none of these modules, and the opt-in fragment selects the MTK composite
plus its two genuine parser dependencies. Results are in
`evidence/bsp-project-provider-host-check.log`. Full Android compilation of
this optional mode was checked by
[run 46550901160](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46550901160)
at orchestration `04bb23a82e506889a2cd942c689c147d2471b446`, with
project_provider=true. The workflow commit is
`a300cb1f68e5189363c6a680c7479b01d2bf6f09`. Both compilation/link phases
**passed**. The workflow's overall result is **failure**, solely because the
required-everpal coverage phase remains fatal.

| Phase | Result |
| --- | --- |
| Required-everpal coverage | Exit 1: unchanged ten hardware/list mismatches |
| Kernel Image and core modules | Exit 0; Image present |
| Selected BSP device modules | Exit 0; 666 distinct .ko link records |
| Project provider and parser modules | All three compile and link |
| Previous project-info unresolved references | All 18 references across four symbols clear |

The device-module log has no compiler errors, modpost warnings, section warnings
or suppressed unresolved reports. It records links for oplusboot.ko,
buildvariant.ko and oplus_bsp_boot_projectinfo.ko. Compared with run 46544992849,
the resolved configuration changes only OPLUS_FEATURE_OPLUSBOOT,
OPLUS_FEATURE_BUILDVARIANT and OPLUS_FEATURE_OPROJECT from unset to m.
The default mode and hardware requirements are unchanged.

These passing phases are not warning-free: build-device-modules.log contains
211 compiler warning lines, including seven format-insufficient-args and
thirteen stack-frame-size diagnostics. The core build log contains 37 Kconfig
warning lines. A complete per-line/category inventory is preserved in
`evidence/bsp-diagnostics-8/build-warnings.json`. No warning policy was relaxed
for this diagnostic; these inherited warnings still need source review.

Exact configurations, repair patches, compiler/build logs, phase results,
diagnostic flags, linked-module list, configuration delta, reference comparison,
run metadata and SHA-256 manifest are preserved under
`evidence/bsp-diagnostics-8/`. The failed-step Actions log is
`evidence/bsp-diagnostics-46550901160.log`. The existing artifact captures
the root/core Module.symvers and modules.order; it does not retain the separate
device-module symbol table, complete device-module order or linked .ko binaries.
The 666 count comes from distinct completed LD [M] .ko records in the preserved
device build log, not from that core modules.order. No watcher remains active
for this completed run.

The published follow-up workflow also retains the separate
kernel_device_modules-6.6/Module.symvers and modules.order, plus the host
policy-audit log/report. This artifact correction does not change driver
selection, provider source, fatal coverage or build-phase checks. Collection
of those extra files was verified by completed
[run 46556786530](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46556786530),
with project_provider=true, orchestration
`c469e9f68b2f76b84790ba2f0a4ca0d497cee135` and workflow commit
`957fe059d9f1b0ac10a7f20bcbbc7f1b99c913b6`. Kernel/core compilation and all
666 selected device-module links passed again. The unchanged ten fatal
coverage mismatches keep the overall result at failure. The host policy-audit
report matches preserved local evidence. There is no pending build or watcher.

The retained device modules.order has 666 .o entries matching the .ko link
records, and the separate Module.symvers has 4,741 records covering 4,550
distinct names. Its 156 multiply exported names form 69 conflicting module
pairs; seven names have differing CRCs. No root/core versus device export-name
overlap exists. These collisions were not checked by the prior link-log count.
The pinned external modpost condition permits distinct non-vmlinux owners,
while the runtime loader rejects a name already exported by another loaded
module. [MODULE-EXPORTS.md](MODULE-EXPORTS.md) records source proof, the full
audit and ownership-remediation requirements. No required driver was disabled.

Evidence is in `evidence/bsp-diagnostics-9/`, including an export-ownership
report, warning inventory, module-link list, metadata and hashes. Source
revision, requested/resolved configuration, compiler, patches, coverage output
and root/core symbol/order tables match the previous run byte for byte.
The extra files were verified in this subsequent run; run 46550901160 remains
unchanged. Linked module binaries and Image/vmlinux are still not retained in
this diagnostic artifact, and package/dependency/signature/loading validation
remains open. The 211 device compiler and 37 core Kconfig warning lines persist.

The newer provider still reads OPPO OCDT properties from an oplus_project node.
Its module-parameter parsers do not establish Xiaomi boot-argument mapping.
Charging/thermal policy, missing-node behavior, initialization ordering,
procfs lifetime and hardware remain open. These modules are not approved for
everpal packaging or loading. Preserved boot sources and blob identities are in
`evidence/bsp-modpost-audit/`. The boot/Kconfig entry is a symlink; its evidence
file stores the exact link blob, because the GitHub Contents endpoint returns
dereferenced text while retaining the symlink's SHA.

[PROJECT-POLICY.md](PROJECT-POLICY.md) records the subsequent actual-source
fault-injection audit. Missing OPPO data yields project zero and unsigned PCB/
engineering errors; eight required properties block publication, while a
missing optional feature can repeat the previous feature byte. Thirteen host
scenarios reproduce those existing behaviors. Three stock Kbuild controls and
pinned charger sources establish the SC8551/LN8000 shared-policy selection
contract. None supplies an everpal-to-OPPO identity mapping or runtime approval.

## Open integration blockers

- Compiled enum comparison finds seven differences among 114 shared constants
  between the BSP header with the OPPO algorithm disabled and the Xiaomi stock
  header. In particular ID_OIS is 72 versus 74, ID_GYRO_SECONDARY is 73 versus
  75, and SENSOR_TYPE_ELLIPTIC_FUSION is 120 versus 77. Stock also defines a
  secondary SAR sensor that this BSP header lacks. The report is
  `evidence/bsp-platform-audit/sensor-enum-comparison.json`, reproducible with
  `TMPDIR=<temporary-directory> python3 scripts/compare-sensor-enums.py`.
  Establish mappings, event layouts and sensor limits against the actual everpal
  SCP firmware and vendor HAL. The compile guard does not resolve that ABI.
- Camera selector checks establish source selection, not everpal sensor, EEPROM,
  power sequence, GPIO, firmware or HAL compatibility. The actual everpal camera
  variants still require implementation and validation.
- The imported diagnostic configuration now completes the kernel/core and
  selected device-module build phases. Exact everpal hardware selections can
  expose additional API, warning or linkage failures and require new builds.
- Vendor, GPU and connectivity coverage, full module symbols/signatures and
  actual everpal device trees remain incomplete.

The diagnostics preserve the original attributed BSP import. They are not a
bootable everpal release or evidence of device runtime compatibility.
