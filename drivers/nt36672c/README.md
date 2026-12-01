# NT36672C SPI port in progress

Original source: Xiaomi-MT6833/kernel_xiaomi_evergo at
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d`. The four C files and three original
headers come from `drivers/input/touchscreen/NT36672C/` and
`include/touch/nova36672c/`. Original authorship and license headers are retained.
The immutable copies and Git blob identities are in
`evidence/nt36672c-spi-port/sources.json`.

This directory is an unfinished port, not an installed BSP driver. Its Makefile
describes the complete composite module, but the main controller still needs
SPI, display, Xiaomi feature-client and hardware-info adaptation, including
error handling and teardown. No stubs or replacement providers are supplied.
The existing BSP's I2C Novatek driver is not this SPI controller.

The support sources now use 6.6 proc_ops, kernel_write and timekeeping APIs.
CSV output preserves the stock `%5d, ` formatting and CRLF rows for ordinary
values, supports full signed readings, completes partial writes and advances
all appended-table offsets by actual output length. A row-sized buffer replaces
the fixed 16 KiB matrix buffer. Starting a new file truncates stale contents;
subsequent tables use the same advancing offset. Errors propagate to the
manufacturing path; failed output can leave a partial diagnostic file.
The optional firmware dump checks transport errors and buffer/name limits.
Its stock disabled-by-default setting is retained.

The existing SPI bounds/count correction is incorporated into nt36xxx.c.
The shared memory-map and manufacturing-limit headers are unchanged. Manufacturing
criteria formatting now uses the real local buffer size instead of PAGE_SIZE.

Run `scripts/test-nt36672c-io.py` with EVERPAL_HOST_SANITIZERS enabled for the
actual-source file-I/O fixtures and original-source failure controls. The
Xiaomi touch workflow separately compiles the three complete support translation
units against pinned ACK 6.6/Android clang. These objects do not establish a
linked/loadable module. Procfs removal and global controller/buffer lifetime,
concurrent manufacturing access, firmware validation, panel hooks, DT and
hardware behavior remain open.
