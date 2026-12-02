# NT36672C display recovery and matching-provider validation

## Source and API

The stock touchscreen's `g_trigger_disp_esd_recovery` reference has no provider
in the pinned 6.6 BSP. `patches/bsp-panel-esd-request.patch` instead extends the
genuine MTK recovery worker with
`int mtk_disp_request_esd_recovery(struct drm_panel *panel)` and a GPL export.
The unchanged provider/header/DSI/CRTC inputs and Git blob identities are kept in
`evidence/nt36672c-esd-api/`. No hardware recovery implementation is replaced by
a no-op or invented provider.

Requests match the exact panel, reject absent/duplicate/inactive contexts, set
an atomic pending flag, and wake the real check worker. A zero return means
**queued**, not that recovery has completed. The existing display commit/CRTC
locks guard consumption. Requests pending across suspend remain pending until
the display is active again; they do not force a suspended panel on. Dispatch
then reaches the existing `mtk_drm_esd_recover()` path.

The registry unpublishes contexts before worker drain and resource release.
Initialization now checks allocation, IRQ mapping/request, pinctrl and thread
errors; teardown stops sleeping/waiting/disabled workers, drains the timer,
releases the owned IRQ/mapping and clears DSI/CRTC context pointers. The real
CRTC destructor invokes this teardown before releasing the CRTC.

The touchscreen retains its first two firmware-reload attempts. It disables
its local ESD retries only after the display provider accepts a request;
provider errors retain the enabled check and retry state. The firmware CRC
failure path also requests recovery, while preserving the firmware operation's
own failure result.

## Verified locally

Eight provider tests in `scripts/test-bsp-touch-recovery.py` exercise actual
patched functions with host service recorders, including request matching,
coalescing, suspend/resume dispatch, fault cleanup, worker stop, CRTC teardown
and requests racing context removal. A control with request consumption removed
fails its recovery assertion. Four consumer tests in
`scripts/test-nt36672c-recovery.py` execute the actual controller and firmware
retry functions with display recovery enabled and disabled. They cover deadline
and enable gates, panel matching, provider errors and firmware-error retention.
These are host logic checks; they cannot establish BSP compilation or hardware
operation.

## Runner validation

Run `46801029664` was dispatched at source `2b37be6` with
`full_module_link=true`. It compiled both patched MTK translation units and the
complete touchscreen composite object. The matching BSP Image/core build and
all 664 selected device-module links completed. The workflow then failed at a
source-tree-only symbol-table lookup, before the matching hardware-info build
or final touchscreen modpost/link. Seven object hashes/AArch64 ELF headers,
the real request definition/export marker and the controller's new imports are
independently checked in `evidence/nt36672c-recovery-validation-1/`.

`scripts/bsp-artifacts.sh` now resolves output-tree artifacts first, supports
source-tree emission and rejects conflicting copies. Five shell regression
tests pass, including the failed run's output-only symbol-table layout. The
module diagnostic preserves device exports and provider binaries immediately
after their build, before attempting dependent modules. Corrected run
`46805649570` was dispatched at source `27c738c` with `full_module_link=true`;
the Image/core build and all 664 selected device-module links passed. It then
failed in artifact collection: the stock Xiaomi Kconfig overlay builds
`xiaomi_touch.ko` in the core tree, while the script incorrectly searched only
the external device-module tree. The log confirms the actual output location in
the core `O=` tree. All preceding host checks passed, but matching-provider
module link and the independent artifact verifier were not reached. A follow-up
now checks the staged source and enabled module gate before rebuilding, collects the bridge
from its actual core tree, and includes output/source and wrong-tree regression
cases. Ten artifact-path tests and nine independent verifier tests pass.
The subsequent full-module runner results are recorded below.

Run `46882251961` at source `37c4f16` passed all host checks, the Image/core
build, all 664 BSP device-module links, the independent Xiaomi bridge link, the
hardware-info provider link and the NT36672C controller compile. Final
touchscreen modpost caught two imports of the core's explicitly namespaced VFS
API (`filp_open` and `kernel_write`) from stock factory-CSV and partition-dump
paths. The actual provider CRCs and namespace are preserved in its fresh
`Module.symvers`; the failure is not being suppressed. The controller now
declares that existing namespace, and the independent verifier checks the
matching kernel export CRCs and the resulting ELF `.modinfo` import record.
Eleven focused verifier tests exercise source use plus present, absent and
drifted namespace metadata. The failed modpost left final module link and audit
unresolved at this point; the follow-up below completes them.

The follow-up, run `46895974736` at source `f26c021fde9b16604ef423aabfa423188d68428c`,
passes strict touchscreen modpost and final `.ko` linking with the VFS namespace
import. The complete ARM64 workflow and its independent artifact verifier both
pass. The verifier checks five matching AArch64 modules, 115 client import
modversions, all eight touchscreen/provider CRC bindings, and both namespaced
kernel imports. The matching Image/core build and 664 BSP device-module links
also pass. Run metadata and the independent verification report are retained
in `evidence/nt36672c-module-validation-1/`; module binaries and build logs
remain in the linked Actions artifact.

This is scoped to compilation and module linkage: the separate Everpal-required
configuration check still fails on ten hardware selections. No modules have
been load-tested or hardware-tested; the retained modules have no appended
signature trailer. Board-DT integration, the complete module dependency/load
set, and boot remain unvalidated.

`scripts/build-bsp.sh` applies the provider patch to the disposable pinned BSP.
`scripts/check-nt36672c-controller.sh` compiles both changed provider translation
units using their real Kbuild and OPLUS display definitions, then compiles the
complete touchscreen composite object. This does not itself run modpost.

The touch diagnostics workflow's `full_module_link` input additionally runs
`scripts/check-nt36672c-module.sh`. It rebuilds the BSP Image/core modules and
all selected device modules to generate fresh matching export CRCs. The staged
Xiaomi provider source is compared byte-for-byte with this repository. The
hardware-info module then builds against the same configuration, and NT36672C
modpost/link receives the fresh device/provider symbol tables. There is no
historical export-table substitution or warning-only modpost. Logs, the linked
touchscreen and provider modules, ELF headers/symbols, modinfo and hashes are
retained when available. A failed stage remains a failed workflow step.

Required-everpal configuration coverage is recorded independently in
`module-everpal-coverage.log` and `module-phase-results.json`; module-link
success does not satisfy a failing coverage gate. The touchscreen is not yet
selected in the full board configuration. Loading, signatures, panel/DT
integration, boot and hardware operation remain unverified.

## Independent final-module inspection

After downloading a successful run's artifact, inspect its `controller-out`
directory with the exact orchestration SHA recorded by that run:

```sh
python3 scripts/verify-nt36672c-link.py <artifact>/controller-out --revision <full-source-SHA>
```

The verifier requires all five retained touch/provider modules, their original
hashes and consistent AArch64 metadata/vermagic. It compares all touchscreen
import modversions with the fresh core/device exports or matching hardware-info
ELF, checks the eight required provider bindings and declared dependencies, and
rejects the old raw globals. It never substitutes the separate ACK-only
hardware-info symbol table for a matching BSP provider. Noncritical ambiguous
imports, weak imports and absent signature trailers remain visible in the
report. Coverage and hardware/loading limitations remain explicit.

Nine verifier tests pass, including a complete compiled AArch64 fixture
artifact and rejection of altered hashes/revisions, missing providers/imports,
CRC drift, conflicting export owners and omitted dependency metadata. These
tests validate evidence handling, not the port's eventual module build. The
runner now invokes the same verifier on its actual final-module artifact group
after the build; mismatched identities, dependencies or CRCs fail the workflow.
