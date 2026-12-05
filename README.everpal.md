# Xiaomi everpal / MT6833P: Android Common Kernel 6.6

This is the consolidated experimental everpal kernel repository. The kernel,
MT6833 BSP, Xiaomi driver overlays, build scripts, tests and unresolved-work
ledger are now available in one repository. No hardware-ready or boot-validated
release is available yet.

- Build and layout: [everpal/porting/docs/REPOSITORY.md](everpal/porting/docs/REPOSITORY.md)
- Current status: [everpal/porting/docs/STATUS.md](everpal/porting/docs/STATUS.md)
- Remaining work: [everpal/porting/docs/UNRESOLVED.md](everpal/porting/docs/UNRESOLVED.md)
- Battery integration: [everpal/porting/docs/DS28E16.md](everpal/porting/docs/DS28E16.md)

With the pinned Android clang r510928 on Linux:

```sh
bash everpal/porting/scripts/build-integrated.sh /absolute/path/to/output
```

The `Everpal integrated BSP` Actions workflow builds the actual checkout.
Hardware-coverage failures remain fatal even when the Image/module phases pass.
The original porting and kernel histories are retained as merge parents.
`everpal/legacy-ci/` retains the former external-source CI definitions.

