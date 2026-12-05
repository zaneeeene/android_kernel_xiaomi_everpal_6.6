# Consolidated kernel repository

The canonical development repository is
https://github.com/zaneeeene/android_kernel_xiaomi_everpal_6.6 on `everpal-6.6`.
The consolidation preserves the previous default-branch history, the integrated
K16A/BSP branch history and the independent porting history as merge parents.
The complete tooling source snapshot lives at `everpal/porting/`, including
all tracked drivers, pinned references, patches, tests, documentation and evidence.
The original porting repository remains available as historical provenance.

Active driver sources are in their real kernel/BSP build paths. Tooling driver
copies remain the attributed overlay inputs for diagnostic replay. Changes to a
driver must keep its active source and overlay input synchronized. Root Actions
workflows are executable; the nested `.github/workflows` is the imported snapshot.
Historical evidence links and original source pins retain their original meaning.

To compile the integrated checkout with the pinned Android clang r510928 on Linux:

```sh
bash everpal/porting/scripts/build-integrated.sh /absolute/path/to/output
```

The root `Everpal integrated BSP` workflow runs the same command against its
actual checked-out commit. It builds Image, core and selected BSP modules and
retains phase logs and configuration. Required target coverage remains fatal,
so an overall failure can coexist with successful compilation; consult
phase-results.json and everpal-coverage.log. Neither result establishes boot.

The other migrated diagnostics retain their pinned-source experiments. Workflows
requiring a generic ACK baseline can use a successful `ACK baseline` run in this
same kernel repository; leaving baseline_run blank selects its latest success.
They do not download the old porting repository's source.

There is no flashable or hardware-validated everpal 6.6 release yet. The separate
UNRESOLVED.md ledger and subsystem documents remain the acceptance requirements.
