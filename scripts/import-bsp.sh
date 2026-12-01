#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
# Run on a disposable CI runner. Full source trees never need to live on phone.
kernel=${1:?usage: import-bsp.sh KERNEL_DIR}
kernel=$(realpath "$kernel")
root=$(cd "$(dirname "$0")/.." && pwd)
readarray -t pins < <(python3 - "$root/sources.lock.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
print(d['ack']['revision'])
print(d['camellia']['url'])
print(d['camellia']['alps_parent'])
print(d['camellia']['bsp_import'])
PY
)
test "$(git -C "$kernel" rev-parse HEAD)" = "${pins[0]}"
test -z "$(git -C "$kernel" status --porcelain)"
git -C "$kernel" remote add mt6833-reference "${pins[1]}"
# The ALPS parent is retained as ancestry, not squashed away.
git -C "$kernel" fetch --filter=blob:none --depth=250 mt6833-reference "${pins[2]}" "${pins[3]}"
git -C "$kernel" merge --ff-only "${pins[2]}"
git -C "$kernel" cherry-pick -x "${pins[3]}"
mkdir -p "$kernel/everpal"
cp "$root/sources.lock.json" "$kernel/everpal/sources.lock.json"
cp "$root/docs/UNRESOLVED.md" "$kernel/everpal/UNRESOLVED.md"
cat > "$kernel/everpal/README.md" <<'EOF'
# MT6833 BSP staging branch

MT6833 source drop, imported with original attribution on the pinned ACK/ALPS
history, plus the separately audited AW8697 6.6 source integration. This is
not an everpal kernel and has no passing device validation. OPPO board drivers
and generic vendor configurations are retained for audit. The diagnostic
configuration selects the audited AW8697 implementation instead of the
vendor implementation; it does not claim runtime equivalence.

Tracking, hardware evidence and CI: https://github.com/zaneeeene/everpal-6.6-porting
EOF

bash "$root/scripts/integrate-bsp-overlay.sh" "$kernel"
git -C "$kernel" add everpal drivers/input/misc/aw8697-everpal \
  drivers/input/misc/Kconfig drivers/input/misc/Makefile \
  drivers/input/touchscreen/xiaomi-everpal \
  drivers/input/touchscreen/Kconfig drivers/input/touchscreen/Makefile
git -C "$kernel" commit -m 'everpal: record MT6833 BSP provenance and unresolved bring-up work'
