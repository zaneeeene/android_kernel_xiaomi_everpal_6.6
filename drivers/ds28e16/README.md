# DS28E16 battery authentication port

The files in this directory begin from the exact Xiaomi evergo source pinned
in `sources.lock.json`. The current work includes the Maxim command/authentication
implementation and the GPIO53 one-wire transport. An initial callback/lifecycle
checkpoint fixes error reporting for failed property reads, constrains the selected
page, drains retry work on remove, and balances power-supply references. The host
suite compiles the actual property callbacks and GPIO slot helpers against host
test doubles. The one-wire probe now validates the seven pinned stock MMIO
addresses, requires successful mappings, owns the GPIO with devres, serializes
primitive bus calls, publishes the singleton only after setup, and drains its
sysfs interface before teardown. The captured BSP power-supply patch is also
checked for clean application.

The scalar-address DT contract still needs conversion to reserved 6.6 MMIO
resources; multi-command authentication transactions are not yet serialized as
a whole. Complete power-supply ABI mapping, target Kbuild and board DT are also
unfinished. Host tests are not a kernel build or hardware validation; this is
not validated for loading or use on a device.

The diagnostic integration and crypto continuation are documented in
`docs/DS28E16.md`. The actual SHA3/HMAC checks now cover digest output bounds,
negative lengths, independent expected values and reduced stack usage. This
does not resolve the MMIO, whole-transaction locking or power-supply ABI gaps.
