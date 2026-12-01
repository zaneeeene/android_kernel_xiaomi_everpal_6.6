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
and generic vendor configurations are retained for audit; no required driver
has been disabled to obtain a build.

Tracking, hardware evidence and CI: https://github.com/zaneeeene/everpal-6.6-porting
EOF

# Integrate the audited AW8697 port into the disposable BSP checkout. The
# source remains in this orchestration repository so the full kernel checkout
# is still created only on the CI runner. This is source integration, not a
# claim that the driver is ready to load: firmware, DT calibration, teardown
# and hardware validation remain tracked in everpal/AW8697.md.
aw_dir="$kernel/drivers/input/misc/aw8697-everpal"
mkdir -p "$aw_dir"
cp "$root/drivers/aw8697/"*.c "$root/drivers/aw8697/"*.h \
   "$root/drivers/aw8697/Kconfig" "$root/drivers/aw8697/Makefile" "$aw_dir/"
python3 - "$kernel/drivers/input/misc/Kconfig" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
source = 'source "drivers/input/misc/aw8697-everpal/Kconfig"'
if source not in text:
    marker = '\nendif\n'
    head, sep, tail = text.rpartition(marker)
    if not sep:
        raise SystemExit(f'cannot locate final INPUT_MISC endif in {path}')
    text = head + f'\n\n{source}\n' + sep + tail
    path.write_text(text)
PY
if ! grep -Fqx 'obj-$(CONFIG_AW8697_HAPTIC) += aw8697-everpal/' "$kernel/drivers/input/misc/Makefile"; then
    printf '\nobj-$(CONFIG_AW8697_HAPTIC) += aw8697-everpal/\n' >> "$kernel/drivers/input/misc/Makefile"
fi
git -C "$kernel" add everpal drivers/input/misc/aw8697-everpal \
    drivers/input/misc/Kconfig drivers/input/misc/Makefile
git -C "$kernel" commit -m 'everpal: record MT6833 BSP provenance and unresolved bring-up work'
