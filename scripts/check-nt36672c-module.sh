#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Continue the prepared controller diagnostic with fresh matching BSP symbols.
set -euo pipefail
kernel=$(realpath "${1:?usage: check-nt36672c-module.sh KERNEL_DIR OUT_DIR}")
out=$(realpath "${2:?usage: check-nt36672c-module.sh KERNEL_DIR OUT_DIR}")
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/scripts/bsp-artifacts.sh"
dm=kernel_device_modules-6.6
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2
test -s "$out/resolved.config"
cmp "$out/.config" "$out/resolved.config"
git -C "$root" rev-parse HEAD > "$out/module-orchestration-revision.txt"
printf '%s\n' 'MATCHING BSP MODULE-LINK DIAGNOSTIC IN PROGRESS. Required-everpal coverage, module loading, board DT, boot and hardware remain unverified.' > "$out/module-STATUS.txt"
stage=xiaomi-provider-source-and-config
trap 'code=$?; printf "MODULE-LINK DIAGNOSTIC FAILED: %s (exit %s). See build logs. No module-loading, board-DT, boot or hardware result.\n" "$stage" "$code" > "$out/module-STATUS.txt"' ERR
# The overlay belongs to the core kernel, not the external device-module tree.
# Reject stale source or build gates before starting the expensive BSP rebuild.
xiaomi=drivers/input/touchscreen/xiaomi-everpal
for name in xiaomi_touch.c xiaomi_touch.h Kconfig Makefile; do
    cmp "$root/drivers/xiaomi-touch/$name" "$kernel/$xiaomi/$name"
done
if ! grep -qx 'CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=m' "$out/resolved.config"; then
    echo 'The matching BSP must select the staged Xiaomi bridge as a module.' >&2
    printf 'MODULE-LINK DIAGNOSTIC FAILED: %s (exit 1). No build was started.\n' \
        "$stage" > "$out/module-STATUS.txt"
    exit 1
fi
# No historical symbol-table substitution or warning-only modpost is permitted.
unset KBUILD_MODPOST_WARN
args=(-C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 -j"$jobs"
      KCONFIG_EXT_PREFIX="$dm/" DEVICE_MODULES_REL_DIR="$dm"
      DEVICE_MODULES_PATH="$kernel/$dm" KERNEL_SRC="$kernel"
      "DEVCIE_MODULES_INCLUDE=-I$kernel/$dm/include")
stage=kernel-core
make "${args[@]}" Image modules 2>&1 | tee "$out/module-core-build.log"
test -s "$out/Module.symvers"
stage=bsp-device-modules
make "${args[@]}" M="$dm" modules 2>&1 | tee "$out/module-bsp-build.log"
stage=bsp-artifact-lookup
device_symbols=$(bsp_artifact "$kernel" "$out" "$dm/Module.symvers")
cp "$device_symbols" "$out/device-Module.symvers"
mkdir -p "$out/module-link-evidence"
display="$dm/drivers/gpu/drm/mediatek/mediatek_v2"
for relative in "$display/mediatek-drm.ko" "$display/mtk_disp_notify.ko" \
    "$xiaomi/xiaomi_touch.ko"; do
    module=$(bsp_artifact "$kernel" "$out" "$relative")
    cp "$module" "$out/module-link-evidence/"
done
stage=hardware-info-module
if grep -qx 'CONFIG_EVERPAL_NT36672C=m' "$out/resolved.config"; then
    # These providers were selected, compiled and modposted together by M=$dm.
    provider_module=$(bsp_artifact "$kernel" "$out" "$dm/drivers/misc/everpal-hardware-info/hardware_info.ko")
    cp "$provider_module" "$out/module-link-evidence/"
    touch=$(bsp_artifact "$kernel" "$out" "$dm/drivers/input/touchscreen/nt36672c-everpal/nt36672c-everpal.ko")
    mkdir -p "$out/panel-module-link-evidence"
    for relative in \
        "$display/mtk_panel_ext.ko" \
        "$dm/drivers/gpu/drm/panel/lm36273-everpal/lm36273-everpal.ko" \
        "$dm/drivers/gpu/drm/panel/panel-k16a-36-02-0a-vdo.ko" \
        "$dm/drivers/gpu/drm/panel/panel-k16a-42-02-0b-vdo.ko"; do
        module=$(bsp_artifact "$kernel" "$out" "$relative")
        cp "$module" "$out/panel-module-link-evidence/"
    done
else
cp -a "$root/drivers/hardware-info" "$kernel/drivers/hardware-info-everpal"
make "${args[@]}" W=1 M=drivers/hardware-info-everpal modules \
    2>&1 | tee "$out/module-hardware-info-build.log"
provider_symbols=$(bsp_artifact "$kernel" "$out" drivers/hardware-info-everpal/Module.symvers)
cp "$provider_symbols" "$out/hardware-info-Module.symvers"
provider_module=$(bsp_artifact "$kernel" "$out" drivers/hardware-info-everpal/hardware_info.ko)
cp "$provider_module" "$out/module-link-evidence/"
stage=nt36672c-module
make "${args[@]}" W=1 M=drivers/input/touchscreen/nt36672c-everpal \
    "KBUILD_EXTRA_SYMBOLS=$device_symbols $provider_symbols" modules \
    2>&1 | tee "$out/module-touchscreen-build.log"
touch=$(bsp_artifact "$kernel" "$out" drivers/input/touchscreen/nt36672c-everpal/nt36672c-everpal.ko)
fi
stage=artifact-preservation
cp "$touch" "$out/module-link-evidence/"
if [[ -d $out/panel-module-link-evidence ]]; then
    cp "$out/module-link-evidence/"*.ko "$out/panel-module-link-evidence/"
    sha256sum "$out/panel-module-link-evidence/"*.ko > "$out/panel-module-link-objects.sha256"
fi
for module in "$out/module-link-evidence/"*.ko; do
    llvm-readelf --wide --file-header --symbols "$module" > "$module.elf.txt"
    grep -q AArch64 "$module.elf.txt"
    sha256sum "$module" >> "$out/module-link-objects.sha256"
done
llvm-readelf --wide --string-dump=.modinfo "$touch" > "$out/module-touchscreen-modinfo.txt"
# Preserve coverage as a separate, fatal-for-readiness result. A module link
# must never be presented as proof that all required board drivers are covered.
coverage_status=0
cp "$out/.config" "$out/module-final.config"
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
