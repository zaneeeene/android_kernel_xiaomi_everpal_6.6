#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the actual integrated checkout; do not restage historical BSP sources.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
kernel=$(cd "$root/../.." && pwd)
[[ -f $kernel/Makefile && -d $kernel/kernel_device_modules-6.6 ]] || {
    echo 'Run this script from the consolidated kernel repository.' >&2; exit 2;
}
mkdir -p "${1:?usage: build-integrated.sh OUT_DIR}"
out=$(realpath "$1")
[[ $out != "$kernel" ]] || exit 2
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2
dm=kernel_device_modules-6.6
args=(-C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1
      KCONFIG_EXT_PREFIX="$dm/" DEVICE_MODULES_REL_DIR="$dm"
      DEVICE_MODULES_PATH="$kernel/$dm" KERNEL_SRC="$kernel"
      "DEVCIE_MODULES_INCLUDE=-I$kernel/$dm/include")
clang --version > "$out/compiler.txt"
git -C "$kernel" rev-parse HEAD > "$out/source-revision.txt"
make "${args[@]}" gki_defconfig 2>&1 | tee "$out/config.log"
bash "$kernel/scripts/kconfig/merge_config.sh" -m -O "$out" "$out/.config" \
    "$kernel/$dm/arch/arm64/configs/mgk_64_k66_defconfig" \
    "$kernel/$dm/kernel/configs/mt6833_overlay.config" \
    "$kernel/$dm/kernel/configs/sign.config" \
    "$kernel/$dm/kernel/configs/userdebug.config" \
    "$root/configs/mt6833-diagnostic.config" \
    "$root/configs/mt6833-project-provider-diagnostic.config" \
    "$root/configs/k16a-diagnostic.config" \
    "$root/configs/ds28e16-diagnostic.config" 2>&1 | tee -a "$out/config.log"
cp "$out/.config" "$out/requested.config"
make "${args[@]}" olddefconfig 2>&1 | tee -a "$out/config.log"
cp "$out/.config" "$out/resolved.config"
# A dropped battery selection is an integration error before compilation.
for symbol in ONEWIRE_GPIO BATT_VERIFY_BY_DS28E16; do
    grep -qx "CONFIG_$symbol=y" "$out/resolved.config"
done
coverage_status=0
kernel_status=0
device_modules_status=0
python3 "$root/scripts/check-config.py" "$out/.config" > "$out/everpal-coverage.log" 2>&1 || coverage_status=$?
make "${args[@]}" -k -j"$jobs" Image modules 2>&1 | tee "$out/build-kernel.log" || kernel_status=$?
if (( kernel_status == 0 )) && [[ -s $out/Module.symvers ]]; then
    make "${args[@]}" -k -j"$jobs" M="$dm" modules 2>&1 | tee "$out/build-device-modules.log" || device_modules_status=$?
else
    echo 'Device-module linking blocked by the failed kernel build.' > "$out/build-device-modules.log"
    device_modules_status=1
fi
python3 - "$out" "$coverage_status" "$kernel_status" "$device_modules_status" <<'PYPHASES'
import json
from pathlib import Path
import sys
out = Path(sys.argv[1])
phases = dict(zip(('everpal_coverage', 'kernel_image_and_core_modules', 'device_modules'), map(int, sys.argv[2:])))
phases['image_present'] = (out / 'arch/arm64/boot/Image').is_file()
(out / 'phase-results.json').write_text(json.dumps(phases, indent=2) + '\n')
PYPHASES
echo 'Experimental everpal build: required hardware coverage, DT, loading and boot validation remain open.' > "$out/STATUS.txt"
(( coverage_status == 0 && kernel_status == 0 && device_modules_status == 0 ))
