# Device-module export ownership

## Staged touch ownership correction

A source-backed patch isolates all thirteen legacy GT9896S exports through
its own header while retaining both drivers and their implementations. Five
host source/macro/notifier checks pass. BSP run 12 compiled this patch on ARM64
and linked all 666 selected device modules; actual ELF imports, version CRCs,
dependencies, signature trailers and unmodified binaries. See
[TOUCH-EXPORTS.md](TOUCH-EXPORTS.md) for the changed module ABI, exact scope and
the separate unresolved GT9886/common-TUI lifetime conflict. Counts below
remain measurements of the unmodified export families in completed run 9.

## Completed metadata follow-up

[Run 46556786530](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46556786530)
completed on December 1, 2026 at 02:20 UTC. Kernel Image/core-module compilation
and all 666 selected device-module links passed. Required-everpal coverage
still fails on the same ten mismatches, so the workflow's overall result is
failure. Its host project-policy audit also ran successfully.

The source is mt6833-bsp at
`4d671a384c087dd68f83b20ea251570c43b4ef27`, tooling is
`c469e9f68b2f76b84790ba2f0a4ca0d497cee135`, and the workflow commit is
`957fe059d9f1b0ac10a7f20bcbbc7f1b99c913b6`, with project_provider=true.

Artifact mt6833-diagnostics-9 (ID 15445936664) now retains the separate device
Module.symvers and modules.order, plus the project-policy audit log/report.
Their extraction is preserved under `evidence/bsp-diagnostics-9/`, alongside
configurations, patches, compiler/build logs, phase results, run metadata and
file hashes. The failed-step Actions log is
`evidence/bsp-diagnostics-46556786530.log`.

The device build order has 666 distinct .o entries. Replacing that suffix with
.ko matches all 666 completed link records, which select the same module set
as run 46550901160. Source revision, requested/resolved configuration, compiler
version, repair patches, coverage output and root/core symbol/order tables
match the previous run byte for byte. The CI policy report matches the
preserved host report: thirteen fault-injection/control scenarios and three
stock charger Kbuild controls. Compiler warnings remain: 211 device compiler
warning lines and 37 core Kconfig warning lines.

The artifact contains 4,741 device export records covering 4,550 distinct
symbol names, and 16,593 distinct root/core exports. Every device export owner
appears in the retained device build order. There is no core/device export-name
overlap. All four genuine project getters and both parser exports have unique
owners in the device table; their CRCs and owners are retained in the report.

## Newly visible ownership conflicts

The device table has **156 symbol names with multiple exporting modules**,
forming 69 conflicting module pairs. Seven names have differing CRCs among
their owners. These are separate export records, not repeated identical rows.
The audit preserves every owner instead of using a dictionary that would
silently select the last provider for each name.

Examples from the full collision inventory:

| Module pair, relative to kernel_device_modules-6.6/ | Shared export names |
| --- | ---: |
| drivers/misc/mediatek/lpm/mtk-lpm and drivers/misc/mediatek/lpm_legacy/mtk-lpm-legacy | 48 |
| drivers/misc/mediatek/lpm/modules/debug/v1/mtk-lpm-dbg-common-v1 and drivers/misc/mediatek/lpm/modules/debug/v2/mtk-lpm-dbg-common-v2 | 26 |
| drivers/tee/gud/600/MobiCoreDriver/mcDrvModule and drivers/tee/gud/600/MobiCoreDriver/mcDrvModule-ffa | 22 |
| drivers/ufs/vendor/ufs-mediatek-mod and drivers/ufs/vendor/ufs-mediatek-mod-ise | 13 |
| drivers/input/touchscreen/GT9896S/gt9896s and drivers/input/touchscreen/legacy_gt9896s/legacy_gt9896s | 13 |

The JSON report records full paths for all 69 pairs.

The seven CRC-conflicting symbol names are mtk_ccu_get_pdev, mtk_ccu_da_to_va,
ts_core_for_tui, gt9896s_register_ext_module, gt9896s_unregister_ext_module,
gt9896s_ts_irq_enable and lpm_dbg_plat_ops_register. Different CRC records
require ABI/type review; matching CRCs do not make duplicate export ownership
safe. The artifact does not retain module ELF binaries, so consumer imports,
actual linked type use and dependency metadata remain unverified.

## Why modpost can pass

The pinned ACK scripts/mod/modpost.c sym_add_exported function diagnoses a
prior export when this is an internal build, when the prior owner is vmlinux,
or when both owners are the same module. It does not reject the distinct
non-vmlinux owners in an external-module build. The diagnostic invokes the
device phase with M=kernel_device_modules-6.6. No local patch introduced or
relaxed that rule; the existing modpost patch only raises the unresolved-report
limit from 10 to 1000.

The pinned kernel/module/main.c verify_exported_symbols function separately
looks up each incoming export in the running kernel/module namespace. If the
symbol is already exported, it reports a duplicate and returns -ENOEXEC.
Earlier signature/protected-export/dependency checks can also prevent loading.
Thus these successful individual links do not establish that the complete
diagnostic module set can coexist. Reordering modules cannot give two loaded
modules simultaneous ownership of the same exported name.

Both source files are preserved with verified Git blob identities in
`evidence/module-export-audit/ack/sources.json`. Their unpatched blobs also
match the exact BSP source revision used by the runner. The generated audit
includes source locations for the modpost and loader checks. This is source
inspection and retained build evidence; no module has been loaded for this
audit.

## Reproduce and resolve

Run the audit without modifying retained reports:

```sh
python3 -B scripts/audit-bsp-module-evidence.py evidence/bsp-diagnostics-9 \
  --compare evidence/bsp-diagnostics-8
```

Add --write-reports to regenerate module-evidence-audit.json,
build-warnings.json and linked-device-modules.txt in the evidence directory.
Regeneration completes successfully while preserving unresolved conflicts;
it is not a module safety pass. Add --require-unique-exports for a strict
check, which currently exits 1. No build or hardware configuration changes.

Resolve ownership against a source-backed everpal hardware/module plan.
Several collisions involve platform or legacy alternatives, but their names
alone do not prove that a driver is absent from everpal. Preserve all required
hardware; do not drop required drivers or substitute placeholders to satisfy
this audit. Where required implementations coexist, adapt their shared
interfaces and internal/global symbol ownership with real behavior and an
explicit ABI contract. Where board evidence establishes mutually exclusive
alternatives, document their selection and packaging rules.

Audit the seven CRC conflicts and every affected consumer before claiming
compatible interfaces. Then validate actual module ELF imports, dependencies,
signatures, vendor ABI, loading and unload/probe behavior. Retained modules.order
is a build-order record, not a validated device load sequence. Charging-policy
mapping, required-everpal coverage, device boot and hardware testing remain
independent blockers. Run 11 reached all device-module links but its collector
assumed the vendor external-module outputs were under `O=out`. Run 12 also
reached all links, then stopped on one internal `./` path before ELF inspection.
The corrected collector
copies only exact modules.order entries from the runner source tree, without
modifying their bytes, before inspection. It also includes the display and CCU
lifetime corrections documented in [PLATFORM-SAFETY.md](PLATFORM-SAFETY.md).
Run 12 exposed an over-strict path check on one vendor `modules.order` entry
containing an internal `./`; the corrected collector canonicalizes that harmless
component and still rejects traversal, absolute and escaped paths.
Run 13 ([46581449430](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46581449430))
completed the ARM64 links and reached the corrected collector, but the parser
stopped on a repeated non-critical `.rela.text` section name before producing
`module-evidence-audit.json` or a final module archive. Therefore the run-9
counts remained the latest complete ownership measurement at that point. The parser now allows
repeated relocation names and rejects duplicate critical metadata sections;
seven local ELF tests pass. The later complete ARM64 capture in run
46671115926 now passes the canonicalized collector and ownership audit. It
records 143 duplicate export names across 68 module pairs, three differing CRCs
and 152 ambiguous imports across the 784 retained modules. Source, summary and
exact ownership evidence are in `evidence/bsp-diagnostics-24/`; see
[BSP-BUILD.md](BSP-BUILD.md). The ten fatal target-coverage mismatches persist,
and this capture does not validate a loadable module set.
