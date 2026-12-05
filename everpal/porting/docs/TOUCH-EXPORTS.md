# Touch module symbol ownership

## Source-backed legacy GT9896S isolation

Run 46556786530 linked both the current GT9896S and legacy_gt9896s modules.
They export the same thirteen names; ts_core_for_tui,
gt9896s_register_ext_module, gt9896s_unregister_ext_module and
gt9896s_ts_irq_enable have different CRCs between the modules. Their private
core/device structures differ. Shared symbol spelling is therefore not an
interface contract, and loading both cannot safely choose a provider by order.

`patches/bsp-legacy-goodix-exports.patch` adds thirteen aliases in the legacy
driver's own goodix_ts_core.h. Every legacy C translation unit reaches that
header, including goodix_cfg_bin.c through goodix_cfg_bin.h. Definitions,
declarations, notifier/extension/IRQ callers and TUI callbacks in that driver
therefore expand to a distinct legacy symbol family. Current GT9896S source
and exported names are unchanged. This changes the legacy kernel-module
symbol ABI: an external consumer must use the matching legacy header and be
rebuilt. Binary clients expecting the old shared names are not declared
compatible.

| Previous legacy export | Distinct legacy export |
| --- | --- |
| ts_core_for_tui | legacy_gt9896s_ts_core_for_tui |
| gt9896s_register_ext_module | legacy_gt9896s_register_ext_module |
| gt9896s_unregister_ext_module | legacy_gt9896s_unregister_ext_module |
| gt9896s_get_default_ktype | legacy_gt9896s_get_default_ktype |
| gt9896s_get_default_kobj | legacy_gt9896s_get_default_kobj |
| gt9896s_msg_printf | legacy_gt9896s_msg_printf |
| gt9896s_ts_register_notifier | legacy_gt9896s_ts_register_notifier |
| gt9896s_ts_unregister_notifier | legacy_gt9896s_ts_unregister_notifier |
| gt9896s_ts_blocking_notify | legacy_gt9896s_ts_blocking_notify |
| gt9896s_ts_irq_enable | legacy_gt9896s_ts_irq_enable |
| gt9896s_tui_flag | legacy_gt9896s_tui_flag |
| gt9896s_tpd_enter_tui | legacy_gt9896s_tpd_enter_tui |
| gt9896s_tpd_exit_tui | legacy_gt9896s_tpd_exit_tui |

No implementation body, Kconfig selection, driver binding, firmware name or
userspace interface is altered. Both drivers remain selected for diagnosis.
Distinct exports alone do not fix their probe/remove/global-state behavior,
prove simultaneous bus registration, or identify which implementation everpal
needs. Device tree, firmware and Xiaomi touchfeature integration remain open.

## Host checks and next ARM64 evidence

`python3 -B scripts/test-bsp-touch-exports.py` passes five checks:

- Verify exact Git blob identities of all 176 retained BSP source/build files
  and five pinned ACK headers.
- Apply the patch to the imported header, cover exactly the thirteen recorded
  collisions, preserve the rest of the header and follow direct/transitive
  local includes from every legacy C file.
- Compile isolated export fixtures through the actual pinned ACK export.h and
  inspect both thirteen-symbol families and their export labels with nm.
- Exercise __GENKSYMS__ preprocessing through the same header, verifying that
  version-generation inputs contain the renamed legacy exports.
- Compile and run the unchanged current/legacy notifier wrappers with host
  observation services; verify separate chain addresses, forwarded arguments
  and return values for registration, unregistration and notification.

These are host macro/source checks, not a complete driver compile or hardware
test. Observation services and synthetic declarations exist only inside the
test harness and are never added to the kernel.

`scripts/capture-bsp-module-elf.py` extends the next runner diagnostic to retain
actual ELF imports/exports, __versions, .modinfo dependencies/vermagic,
signature-trailer metadata, hashes and exact unmodified module files. Its
five host checks compile real ELF fixtures using the pinned ACK
export-internal.h, verify a complete synthetic ARM64 capture/archive, and
reject missing modules and malformed/truncated input. A trailer is not
cryptographic signature validation.

The runner will verify that both GT9896S modules retain all thirteen expected
exports under their distinct names, that neither module imports the opposite
family, and that the current driver's thirteen CRCs match run 9. It also scans
tracked patched source for interface references, checks every ELF export set
against the retained symbol tables, preserves ambiguous owners/CRC bindings,
and records duplicate module names and dependency candidates. All module
binaries plus Image/System.map are retained in a separate runner artifact;
focus modules accompany the compact diagnostics artifact. vmlinux is not
retained by this change. No loading or signature-verification claim follows.

Host output is in `evidence/touch-export-audit/host-checks.log` and
`elf-parser-checks.log`. Run 46564420653 passed the five touch checks and the
synthetic ARM64 capture/archive check, then stopped at the host fixture's
overly narrow undefined-symbol expectation: GCC on x86 also emits
_GLOBAL_OFFSET_TABLE_. The parser preserved that symbol correctly. The test
now compares the entire import inventory with independent nm output and
still requires the explicit strong and weak fixture imports. The workflow
also creates/logs the host-check artifact before executing checks. This run
did not compile the kernel or produce module artifacts; its failure log is
preserved in `evidence/bsp-diagnostics-46564420653.log`.

Run 46564880244 reached ARM64 Image/core-module and all 666 device-module
links, but collection stopped before ELF inspection because the vendor
external-module outputs were emitted in the source checkout instead of under
`O=out`. The corrected collector accepts only exact modules.order paths from
that checkout and copies those bytes unchanged into the evidence tree before
inspection. Run 12 (`46573654427`) reached all 666 links but stopped before ELF
inspection on an over-strict rejection of one internal `./` component in
`modules.order`; the corrected collector canonicalizes that component. The
156-name/seven-CRC-conflict counts in MODULE-EXPORTS.md describe run 9. No
reduction is claimed from host macro fixtures or from the run-12 link alone.
Run 13 ([46581449430](https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6/actions/runs/46581449430))
reached actual ELF inspection after compiling all 666 device modules, but its
collector stopped on a repeated non-critical `.rela.text` section name. The
compact failure evidence is under `evidence/bsp-diagnostics-13/`; no Goodix
ELF contract result was emitted. The parser now accepts repeated relocation
section names and the local regression suite has seven passing tests. A follow-up
ARM64 run is still required before the current/legacy Goodix ELF contract can
be reported.

## GT9886 and the common TUI dispatcher remain unresolved

The diagnostic builds GT9886's direct tpd_enter_tui/tpd_exit_tui exports and
the common tui-common dispatcher, which owns the same names. GT9886 already
has an alternate common-API branch, but that branch registers callbacks before
device confirmation and has no callback unregister path. The common dispatcher
stores raw function pointers without lifetime protection, silently overwrites
registrations and ignores callback failures. A missing handler returns success.

The current GT9896S core registers common callbacks through its own config
branch; the legacy core does not perform the equivalent registration. The
Trustonic tui-hal_mt.c consumer ignores the return codes from tpd_enter_tui
and tpd_exit_tui. These are source findings, not permission to invent a Xiaomi
TEE mapping or enable that branch merely to remove two exports. A sound repair
must define handler ownership, registration/probe success, active-session and
unregister/remove synchronization, plus error propagation through the real
TEE/display handoff. No TUI branch or trusted-UI feature was disabled.

The exact touchscreen and Trustonic TlcTui C/header inventories, selected build
files, Git tree identities and per-file blob manifests are preserved under
`evidence/touch-export-audit/`. The next whole-source/ELF consumer scan is needed
to extend this retained source subset to all compiled consumers.
