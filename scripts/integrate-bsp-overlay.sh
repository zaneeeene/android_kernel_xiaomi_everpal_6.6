#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

# Apply source overlays to a disposable, already assembled BSP checkout. Full
# kernel trees are created only by CI; this helper deliberately changes only
# the audited haptic/touch-bridge directories and their Kbuild entry points.
kernel=${1:?usage: integrate-bsp-overlay.sh KERNEL_DIR}
kernel=$(realpath "$kernel")
root=$(cd "$(dirname "$0")/.." && pwd)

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
    path.write_text(head + f'\n\n{source}\n' + sep + tail)
PY

python3 - "$kernel/drivers/input/misc/Makefile" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
legacy = 'obj-$(CONFIG_AW8697_HAPTIC) += aw8697-everpal/'
current = 'obj-$(CONFIG_EVERPAL_AW8697_HAPTIC) += aw8697-everpal/'
lines = [line for line in path.read_text().splitlines()
         if line.strip() != legacy]
if current not in lines:
    lines.append(current)
path.write_text('\n'.join(lines).rstrip() + '\n')
PY

touch_dir="$kernel/drivers/input/touchscreen/xiaomi-everpal"
mkdir -p "$touch_dir"
cp "$root/drivers/xiaomi-touch/"*.c "$root/drivers/xiaomi-touch/"*.h \
   "$root/drivers/xiaomi-touch/Kconfig" "$root/drivers/xiaomi-touch/Makefile" "$touch_dir/"

python3 - "$kernel/drivers/input/touchscreen/Kconfig" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
source = 'source "drivers/input/touchscreen/xiaomi-everpal/Kconfig"'
if source not in text:
    marker = '\nendif\n'
    head, sep, tail = text.rpartition(marker)
    if not sep:
        raise SystemExit(f'cannot locate final INPUT_TOUCHSCREEN endif in {path}')
    path.write_text(head + f'\n\n{source}\n' + sep + tail)
PY

python3 - "$kernel/drivers/input/touchscreen/Makefile" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
entry = 'obj-$(CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE) += xiaomi-everpal/'
lines = path.read_text().splitlines()
if entry not in lines:
    lines.append(entry)
path.write_text('\n'.join(lines).rstrip() + '\n')
PY

# Keep the branch metadata current without changing any vendor source.
mkdir -p "$kernel/everpal"
cp "$root/sources.lock.json" "$kernel/everpal/sources.lock.json"
cp "$root/docs/UNRESOLVED.md" "$kernel/everpal/UNRESOLVED.md"
