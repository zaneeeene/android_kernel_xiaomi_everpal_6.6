# Project identity and charging-policy integration

## What the successful diagnostic establishes

BSP run 46550901160 compiles and links the genuine OPPO MTK boot project
provider, its serial/build-variant parser dependencies and all 666 selected
device modules. It clears the 18 previous project-info unresolved references.
Required-everpal coverage still fails on ten entries. See
[BSP-BUILD.md](BSP-BUILD.md) for the exact source/configuration and phase results.

No source-backed translation from everpal bootloader/revision data to OPPO
project, PCB or engineering-mode values has been established. These provider
modules remain diagnostic-only and are not ready for device loading.

Follow-up run 46556786530 reproduced both successful compile/link phases and
the same ten fatal coverage mismatches. Its CI policy report matches the
preserved host report. The newly retained device symbol/order tables confirm
unique owners for all four getters and both parser exports, but also expose
156 multiply exported names elsewhere in the diagnostic module set. See
[MODULE-EXPORTS.md](MODULE-EXPORTS.md) for that separate loading blocker.

## Actual-source failure-path experiment

Run `TMPDIR=<temporary-directory> python3 -B scripts/audit-project-provider-policy.py`.
The script verifies preserved Git blob identities, then compiles the original
initializer, four exported getters, OCDT data definitions and two PMIC project
predicate helpers into a temporary host executable. Only the OF inputs and
logging are replaced by host recorders. Injected values are test fixtures;
none is an everpal identity or a kernel/DT/configuration change.

The source is pinned to SantiPT007/kernel_xiaomi_mt6833 at
`7c0fc6f3b7e43c5672aa615edd4467b452a9f0d6`. Provider/header evidence and blob
identities are in `evidence/bsp-modpost-audit/`; the three preserved PMIC callers
and their manifest are in `evidence/project-policy-audit/`.

Thirteen fault-injection/control scenarios pass their expected observations:

| Input condition | Observed source behavior |
| --- | --- |
| No oplus_project node | get_project returns 0; PCB and engineering getters return unsigned -EINVAL (4294967274 with 32-bit unsigned int); is_project(0) is true |
| Any one of eight required u32 properties absent | The provider is not published; getters return the same fallback values and retry the initializer |
| Complete host fixture | Supplied fields are published once and returned by the getters; matching project predicates become true |
| Required property restored after an earlier failure | A later getter retries and publishes the fixture |
| Optional nRF absent | The provider still publishes, with RF left at its zero-initialized value in this isolated test |
| Optional nFeature1 absent after nFeature0 succeeded | The provider still publishes, copying nFeature0's previous byte into Feature[1] |

The eight required u32 properties are nVersion, nProject, nPrj, nDtsi, nAudio,
nPCB, eng_version and is_confidential. The initializer logs failures for nRF
and the feature array without aborting publication. Its shared tmp_feature
array is not reset when an individual feature read fails. This reproduces
feature carry-over; the experiment does not choose a safe replacement default.

The PMIC helper controls use the original
is_fan53870_always_enable_on_probe and is_DIO8018_always_enable_on_probe
functions. Both predicates are false for missing project data and true for a
complete fixture using an OPPO project number already present in their source.
This demonstrates policy dependence, not whether either PMIC is present or how
everpal rails should be powered. No register, GPIO or voltage operation runs.

The initializer also has no matching of_node_put call. Failed required reads
leave the provider unpublished, so subsequent getters repeat node lookups.
The audit records this source pattern; it does not emulate kernel reference
counting, concurrent initialization, procfs teardown or module removal.

The prior charger audit already identifies engineering-mode branches affecting
current limits, cold-temperature policy, timeout and high-temperature shutdown.
An unsigned error or a false project predicate cannot establish the correct
everpal policy. Successful symbol resolution therefore does not clear this
runtime blocker.

## Stock charging contract to preserve

Five stock charger selection/policy files are preserved with exact blob IDs in
`evidence/project-policy-audit/stock/sources.json`, from
Xiaomi-MT6833/kernel_xiaomi_evergo at
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d`. The existing stock evergo_defconfig
selects MTK_CHARGER, CHARGER_SC8551 and CHARGER_LN8000 as built-ins.

Three GNU make controls follow the actual stock charger Makefile:

| Selection control | Charge-pump objects selected |
| --- | --- |
| Both required pumps enabled | sc8551_charger.o, ln8000_charger.o, pd_policy_manager.o |
| Only LN8000 enabled | ln8000_charger.o; pd_policy_manager.o is absent |
| Both disabled | None of those three objects |

These controls characterize source selection only. The LN8000-only and disabled
cases are test controls, not proposed device configurations. In this source the
SC8551 option also selects the shared PD policy manager, whose primary supply
lookup first requests sc8551-master or sc8551-standalone, then falls back to
ln8000-master or ln8000-standalone. Preserve that shared policy and supply-name
contract while adapting both required devices.

The preserved stock mtk_charger.c contains LCD-on/off JEITA state machines;
pd_policy_manager.c uses their policy and charge-pump power-supply properties.
These are stock integration evidence. They do not establish compatibility with
6.6 charger classes, vendor power-supply extensions, TCPC, battery verification,
probe ordering or userspace interfaces. Existing stock bugs and lifetimes also
need review before reuse.

## Remaining work

Establish genuine everpal board/revision input and its consumers. Port the stock
charger manager, both charge pumps, PD/JEITA behavior and authentication contract
with explicit error handling and initialization ordering. Trace every remaining
project-info caller against actual everpal hardware. Fix and test the provider's
failure/lifetime behavior if any such provider remains part of the device design.
Do not infer an OPPO project/PCB value from an unresolved symbol or host fixture.

The reproducible report is
`evidence/project-policy-audit/provider-policy-report.json`, with output in
provider-policy-check.log. These checks deliberately reproduce unresolved
behavior and do not certify provider safety, charging safety or hardware support.
