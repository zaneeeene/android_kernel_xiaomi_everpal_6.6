# Everpal hardware-information provider

The continuation under drivers/hardware-info adapts the genuine stock
hardware_info.c provider from Xiaomi-MT6833/kernel_xiaomi_evergo revision
b11b1d0b968ed95f2495e568b6c098bf92dcb18d. Its original source/header and Git blob
identities remain under evidence/nt36672c-spi-port. The new provider header is
byte-identical to the stock 64-byte ioctl ABI header, blob
b4ed56a7ab862c0bf28efd9d8308e5215ca956df. Ming He's original module attribution
is preserved.

## Publication and userspace contract

The provider retains /dev/hardwareinfo, the boardinfo platform driver and its
read-only boardinfo attribute. All 38 stock GET commands keep their original
command numbers and enum mappings. Successful GETs copy only the name bytes,
without a terminating NUL, as in stock. Names are at most 63 bytes plus a stored
NUL. The two original camera SET commands now copy the full advertised 64-byte
payload, reject missing terminators and return copy faults. Previously they
copied sizeof(pointer) and could truncate a module identity to eight bytes.
Native and compat command layouts are identical; compat pointers are converted
by a separate compat handler.

The genuine exported hardwareinfo_set_prop setter bounds a local copy, then
publishes both its cached value and the corresponding stock live array under a
mutex. The touchscreen uses this API instead of importing the unexported raw
Tp_name array. Its boot-panel parser propagates failed identity publication and
does not leave a valid panel selection after an error. The export creates a
normal module dependency on the real provider. No dummy Tp_name is added to the
touchscreen. This setter sleeps and requires process context.

Raw stock identity-array names remain defined for future built-in legacy
integration, but are not exported to new modules. GET bounds-checks legacy
arrays before taking a snapshot. Legacy writers bypassing the setter are not
synchronized by its mutex and still require migration/review. The new
touchscreen client uses the synchronized path.

Every enum has an explicit sysfs label; the original table only initialized
nineteen of its thirty-eight slots and its labels diverged from the header's
enum order. Output uses sysfs_emit_at, with bounded LCD reads and one page.
The old blanket Qualcomm sysfs strings and fixed NFC/radio/gauge GET identities
are not treated as validated hardware. Unpublished cached values retain the
stock NULL marker until a real driver publishes them. No feature is disabled;
remaining identity producers still need integration.

## Boot data and lifetime

Built-ins read the real saved_command_line. Modules parse the real /chosen
bootargs property with bounded token scanning and a balanced node reference.
Only exact board_id= and hw_id= tokens match. Missing input returns ENODATA,
malformed unterminated properties return EINVAL and oversized values return
E2BIG; no board identifier is synthesized. Bootconfig-only values remain an
unmapped input, and this module fallback must be checked on the actual device.

The misc device keeps THIS_MODULE ownership for open descriptors. A failed
platform-driver registration unregisters the earlier misc device and preserves
the real error. Removal unregisters both interfaces. Device-attribute creation
errors propagate and only successfully created attributes are removed.

## Validation

Run with TMPDIR set to a temporary directory and
EVERPAL_HOST_SANITIZERS='-fsanitize=address,undefined -fno-omit-frame-pointer -g':

    python3 -B scripts/test-hardware-info.py
    python3 -B scripts/test-nt36672c-panel.py

Seven tests compile the complete provider source into built-in/module host
fixtures. They derive all GET mappings from the original stock switch and
exercise bounds, full-width SETs, user-copy errors, compat forwarding, boot
tokens/node release, every sysfs label/page bound, registration unwind and
concurrent publication/snapshots. Five panel-parser tests include both setter
failure stages. Kernel services in these fixtures are recorders, not kernel
implementations. ARM64 compile/modpost/link is a separate fatal CI phase using
the genuine pinned ACK configuration and Android clang. Its first result is
pending. Matching BSP configuration/provider linking and device validation are
not established by the host checks.
