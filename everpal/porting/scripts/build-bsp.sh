#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
kernel=${1:?usage: build-bsp.sh KERNEL_DIR OUT_DIR}
out=${2:?usage: build-bsp.sh KERNEL_DIR OUT_DIR}
kernel=$(realpath "$kernel")
mkdir -p "$out"
out=$(realpath "$out")
root=$(cd "$(dirname "$0")/.." && pwd)
dm=kernel_device_modules-6.6
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || exit 2
project_provider=${BSP_PROJECT_PROVIDER:-0}
[[ $project_provider == 0 || $project_provider == 1 ]] || exit 2
prepare_only=${BSP_PREPARE_ONLY:-0}
[[ $prepare_only == 0 || $prepare_only == 1 ]] || exit 2
k16a=${BSP_K16A_DIAGNOSTIC:-0}
[[ $k16a == 0 || $k16a == 1 ]] || exit 2
battery_auth=${BSP_DS28E16_DIAGNOSTIC:-0}
[[ $battery_auth == 0 || $battery_auth == 1 ]] || exit 2
fragments=("$root/configs/mt6833-diagnostic.config")
if [[ $battery_auth == 1 ]]; then
    python3 "$root/scripts/integrate-ds28e16-overlay.py" "$kernel" > "$out/ds28e16-overlay.json"
    fragments+=("$root/configs/ds28e16-diagnostic.config")
fi
if [[ $project_provider == 1 ]]; then
    fragments+=("$root/configs/mt6833-project-provider-diagnostic.config")
fi
if [[ $k16a == 1 ]]; then
    python3 "$root/scripts/integrate-k16a-overlay.py" "$kernel" > "$out/k16a-overlay.json"
    fragments+=("$root/configs/k16a-diagnostic.config")
fi
python3 - "$out" "$project_provider" <<'PY'
import json
from pathlib import Path
import sys
mode = {'oppo_project_provider_diagnostic': sys.argv[2] == '1',
        'everpal_policy_validated': False,
        'packaging_or_loading_validated': False}
(Path(sys.argv[1]) / 'diagnostic-mode.json').write_text(
    json.dumps(mode, indent=2) + '\n')
PY
args=(-C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1
      KCONFIG_EXT_PREFIX="$dm/" DEVICE_MODULES_REL_DIR="$dm"
       DEVICE_MODULES_PATH="$kernel/$dm"
       KERNEL_SRC="$kernel"
      "DEVCIE_MODULES_INCLUDE=-I$kernel/$dm/include")
clang --version > "$out/compiler.txt"
git -C "$kernel" rev-parse HEAD > "$out/source-revision.txt"
python3 "$root/scripts/prepare-bsp-layout.py" "$kernel" > "$out/layout-repairs.json"
git -C "$kernel" diff --binary > "$out/layout-repairs.patch"
for patch in bsp-build-paths.patch bsp-nanohub-feature-guards.patch bsp-modpost-diagnostics.patch bsp-audio-traversal.patch bsp-legacy-goodix-exports.patch bsp-display-safety.patch bsp-ccu-node-lifetime.patch bsp-panel-esd-request.patch bsp-panel-recovery-state.patch bsp-mdp-resource-owner.patch; do
    git -C "$kernel" apply --check "$root/patches/$patch"
    git -C "$kernel" apply "$root/patches/$patch"
done
git -C "$kernel" diff --binary > "$out/build-repairs.patch"
make "${args[@]}" gki_defconfig 2>&1 | tee "$out/config.log"
bash "$kernel/scripts/kconfig/merge_config.sh" -m -O "$out" "$out/.config" \
    "$kernel/$dm/arch/arm64/configs/mgk_64_k66_defconfig" \
    "$kernel/$dm/kernel/configs/mt6833_overlay.config" \
    "$kernel/$dm/kernel/configs/sign.config" \
    "$kernel/$dm/kernel/configs/userdebug.config" \
    "${fragments[@]}" 2>&1 | tee -a "$out/config.log"
cp "$out/.config" "$out/requested.config"
make "${args[@]}" olddefconfig 2>&1 | tee -a "$out/config.log"
cp "$out/.config" "$out/resolved.config"
if [[ $k16a == 1 ]]; then
    python3 - "$out/resolved.config" <<'PY'
from pathlib import Path
import sys
lines = set(Path(sys.argv[1]).read_text().splitlines())
for name in ('DRM_PANEL_K16A_36_02_0A_VDO', 'DRM_PANEL_K16A_42_02_0B_VDO',
             'EVERPAL_LM36273', 'EVERPAL_NT36672C', 'EVERPAL_HARDWARE_INFO'):
    if 'CONFIG_' + name + '=m' not in lines:
        raise SystemExit('Required genuine K16A/provider selection did not resolve: ' + name)
PY
fi
if [[ $battery_auth == 1 ]]; then
    python3 - "$out/resolved.config" <<'PYCONFIG'
from pathlib import Path
import sys
lines = set(Path(sys.argv[1]).read_text().splitlines())
for symbol in ('ONEWIRE_GPIO', 'BATT_VERIFY_BY_DS28E16'):
    if 'CONFIG_' + symbol + '=y' not in lines:
        raise SystemExit('Required battery selection did not resolve: ' + symbol)
PYCONFIG
fi
if [[ $project_provider == 1 ]]; then
    python3 - "$out/resolved.config" <<'PY'
from pathlib import Path
import sys
lines = set(Path(sys.argv[1]).read_text().splitlines())
for name in ('OPROJECT', 'OPLUSBOOT', 'BUILDVARIANT'):
    required = 'CONFIG_OPLUS_FEATURE_' + name + '=m'
    if required not in lines:
        raise SystemExit('Provider diagnostic selection did not resolve: ' + required)
PY
fi
if [[ $prepare_only == 1 ]]; then
    # Used only by explicitly labelled source-object diagnostics. This does not
    # generate phase-results.json or claim Image, module-link or coverage success.
    make "${args[@]}" -j"$jobs" modules_prepare 2>&1 | tee "$out/prepare.log"
    exit 0
fi
status=0
coverage_status=0
kernel_status=0
device_modules_status=0
python3 "$root/scripts/check-config.py" "$out/.config" > "$out/everpal-coverage.log" 2>&1 || coverage_status=$?
# Compile the published BSP configuration with explicit diagnostic corrections.
# This build is diagnostic and retains all selected vendor drivers.
make "${args[@]}" -k -j"$jobs" Image modules 2>&1 | tee "$out/build-kernel.log" || kernel_status=$?
if [[ -s $out/Module.symvers ]]; then
    make "${args[@]}" -k -j"$jobs" M="$dm" modules 2>&1 | tee "$out/build-device-modules.log" || device_modules_status=$?
else
    echo 'Device-module link validation blocked: kernel Module.symvers missing.' > "$out/build-device-modules.log"
    device_modules_status=1
fi
python3 - "$out" "$coverage_status" "$kernel_status" "$device_modules_status" <<'PY'
import json
from pathlib import Path
import sys
out = Path(sys.argv[1])
results = dict(zip(('everpal_coverage', 'kernel_image_and_core_modules',
                   'device_modules'), map(int, sys.argv[2:])))
results['image_present'] = (out / 'arch/arm64/boot/Image').is_file()
(out / 'phase-results.json').write_text(json.dumps(results, indent=2) + '\n')
PY
if (( coverage_status || kernel_status || device_modules_status )); then
    status=1
fi
echo 'BSP DIAGNOSTIC ONLY: no everpal boot validation; GPU and connectivity integration still required.' > "$out/STATUS.txt"
exit "$status"
