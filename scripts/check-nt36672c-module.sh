#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Continue the prepared controller diagnostic with fresh matching BSP symbols.
set -euo pipefail
kernel=$(realpath "${1:?usage: check-nt36672c-module.sh KERNEL_DIR OUT_DIR}")
out=$(realpath "${2:?usage: check-nt36672c-module.sh KERNEL_DIR OUT_DIR}")
root=$(cd "$(dirname "$0")/.." && pwd)
dm=kernel_device_modules-6.6
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2
test -s "$out/resolved.config"
cmp "$out/.config" "$out/resolved.config"
git -C "$root" rev-parse HEAD > "$out/module-orchestration-revision.txt"
printf '%s\n' 'MATCHING BSP MODULE-LINK DIAGNOSTIC IN PROGRESS. Required-everpal coverage, module loading, board DT, boot and hardware remain unverified.' > "$out/module-STATUS.txt"
stage=kernel-core
trap 'code=$?; printf "MODULE-LINK DIAGNOSTIC FAILED: %s (exit %s). See build logs. No module-loading, board-DT, boot or hardware result.\n" "$stage" "$code" > "$out/module-STATUS.txt"' ERR
# No historical symbol-table substitution or warning-only modpost is permitted.
unset KBUILD_MODPOST_WARN
args=(-C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 -j"$jobs"
      KCONFIG_EXT_PREFIX="$dm/" DEVICE_MODULES_REL_DIR="$dm"
      DEVICE_MODULES_PATH="$kernel/$dm" KERNEL_SRC="$kernel"
      "DEVCIE_MODULES_INCLUDE=-I$kernel/$dm/include")
make "${args[@]}" Image modules 2>&1 | tee "$out/module-core-build.log"
test -s "$out/Module.symvers"
stage=bsp-device-modules
make "${args[@]}" M="$dm" modules 2>&1 | tee "$out/module-bsp-build.log"
test -s "$kernel/$dm/Module.symvers"
cp "$kernel/$dm/Module.symvers" "$out/device-Module.symvers"
stage=xiaomi-provider-source-identity
# The staged Xiaomi provider must be the same source already exercised locally.
xiaomi="$kernel/$dm/drivers/input/touchscreen/xiaomi-everpal"
for name in xiaomi_touch.c xiaomi_touch.h; do
    cmp "$root/drivers/xiaomi-touch/$name" "$xiaomi/$name"
done
stage=hardware-info-module
cp -a "$root/drivers/hardware-info" "$kernel/drivers/hardware-info-everpal"
make "${args[@]}" W=1 M=drivers/hardware-info-everpal modules \
    2>&1 | tee "$out/module-hardware-info-build.log"
provider_symbols="$out/drivers/hardware-info-everpal/Module.symvers"
test -s "$provider_symbols"
stage=nt36672c-module
make "${args[@]}" W=1 M=drivers/input/touchscreen/nt36672c-everpal \
    "KBUILD_EXTRA_SYMBOLS=$kernel/$dm/Module.symvers $provider_symbols" modules \
    2>&1 | tee "$out/module-touchscreen-build.log"
touch="$out/drivers/input/touchscreen/nt36672c-everpal/nt36672c-everpal.ko"
test -s "$touch"
stage=artifact-preservation
mkdir -p "$out/module-link-evidence"
cp "$touch" "$out/drivers/hardware-info-everpal/hardware_info.ko" \
    "$out/module-link-evidence/"
display="$kernel/$dm/drivers/gpu/drm/mediatek/mediatek_v2"
cp "$display/mediatek-drm.ko" "$display/mtk_disp_notify.ko" \
    "$xiaomi/xiaomi_touch.ko" "$out/module-link-evidence/"
for module in "$out/module-link-evidence/"*.ko; do
    llvm-readelf --wide --file-header --symbols "$module" > "$module.elf.txt"
    grep -q AArch64 "$module.elf.txt"
    sha256sum "$module" >> "$out/module-link-objects.sha256"
done
llvm-readelf --wide --string-dump=.modinfo "$touch" > "$out/module-touchscreen-modinfo.txt"
# Preserve coverage as a separate, fatal-for-readiness result. A module link
# must never be presented as proof that all required board drivers are covered.
coverage_status=0
python3 "$root/scripts/check-config.py" "$out/.config" \
    > "$out/module-everpal-coverage.log" 2>&1 || coverage_status=$?
python3 - "$out" "$coverage_status" <<'PY'
import json
from pathlib import Path
import sys
out = Path(sys.argv[1])
(out / 'module-phase-results.json').write_text(json.dumps({
    'kernel_image_and_core_modules': 0,
    'bsp_device_modules': 0,
    'hardware_info_module': 0,
    'nt36672c_module': 0,
    'everpal_coverage': int(sys.argv[2]),
    'module_loading_validated': False,
    'boot_or_hardware_validated': False,
}, indent=2) + '\n')
PY
printf '%s\n' 'MATCHING BSP AND NT36672C MODPOST/MODULE LINK PASSED. See module-phase-results.json for the independent required-everpal coverage result. No module loading, board DT, boot or hardware validation.' > "$out/module-STATUS.txt"
