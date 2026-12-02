# LM36273 ARM64 module-link checkpoint

Run [46929470675](https://github.com/zaneeeene/everpal-6.6-porting/actions/runs/46929470675)
passed at orchestration commit `953b0d1942929b35c6a93247332913c1c042860c`.
The workflow used the pinned ACK source and Android clang r510928, then compiled,
strictly modposted and linked the real ARM64 `lm36273-everpal.ko` provider.

The independent verifier returned `passed: true` in CI and again on local replay
against the downloaded artifact. It checks the AArch64 ELF,
provider identity and DT/I2C aliases, all eight provider export CRCs, every
strong kernel import and all 17 modversions against the matching Kbuild symbol tables, and
the strict baseline configuration. The linked module SHA-256 is retained in
`independent-verification.json` and `lm36273-module.sha256`:

`c683618a387a32a2b45f13b95034e9f473784dcda1179f39a12a8aa734c3b0d1`

The module binary and complete logs remain in the GitHub artifact
`lm36273-module-link-1`; this compact evidence directory retains the
independent result, identity and compiler/build/host-test logs. BTF generation
was skipped because the standalone module build did not retain `vmlinux`.
The six synthetic ELF evidence-rejection tests
were added after this run and pass locally; that step is included in the workflow
for future builds. Provider source and verifier are unchanged since this run.

This is a provider compile/link checkpoint only. The K16A panel consumers,
matched BSP configuration and DT, module loading, signature trust, actual bias
voltage/backlight output, suspend/gesture behavior, boot and hardware remain
unvalidated.
