# NT36672C controller/composite-object checkpoint

GitHub Actions run 46792126485 passed at source
5540d33bc149f23b2ad249dbd685828eafa04c7a. The unmodified downloaded artifact
xiaomi-touch-module-link-7 is under ci-artifact/. Its compiler, configurations,
logs, source identities, SHA-256 manifests, five BSP controller/composite objects,
three independent ACK support objects and Xiaomi bridge module are preserved.
arm64-run.json records the API run/step receipt. arm64-verification.json records
independent local hash, ELF-header, symbol and bridge export/CRC checks.

The controller-build.log shows four compilations and the combined-object link
with no warning/error diagnostics. This is not NT36672C modpost or a final .ko
link. Tp_name and g_trigger_disp_esd_recovery remain undefined in the composite;
their absence from historical BSP export tables identifies provider work, not
a matching-current-build modpost result. __this_module is normally supplied by
Kbuild during final module generation. The historical tables were never passed
to the compiler/linker for this check.

The root artifact STATUS.txt retains stage-local support-only wording written
before the later controller step. The run receipt, controller-out/STATUS.txt
and controller build log define the completed scope. No raw artifact was edited
to rewrite its original status. No NT36672C loading, board DT, boot, touchscreen,
gesture, wake, panel or ESD behavior is established. Full BSP hardware coverage
was not rerun by this standalone workflow.
