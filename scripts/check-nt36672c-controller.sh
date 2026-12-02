#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on a disposable CI runner with the genuine BSP Kconfig and headers.
set -euo pipefail
kernel=$(realpath "${1:?usage: check-nt36672c-controller.sh KERNEL_DIR OUT_DIR}")
mkdir -p "${2:?usage: check-nt36672c-controller.sh KERNEL_DIR OUT_DIR}"
out=$(realpath "$2")
root=$(cd "$(dirname "$0")/.." && pwd)
dm=kernel_device_modules-6.6
BSP_PREPARE_ONLY=1 BSP_PROJECT_PROVIDER=1 bash "$root/scripts/build-bsp.sh" "$kernel" "$out"
cp -a "$root/drivers/nt36672c" "$kernel/drivers/input/touchscreen/nt36672c-everpal"
python3 - "$out/resolved.config" <<'PY'
from pathlib import Path
import sys
lines = set(Path(sys.argv[1]).read_text().splitlines())
for required in ('CONFIG_DEVICE_MODULES_SPI_MT65XX=m',
                  'CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=m',
                  'CONFIG_DRM_MEDIATEK_V2=y',
                  'CONFIG_DRM_PANEL=y'):
    if required not in lines:
        raise SystemExit('Required real BSP configuration did not resolve: ' + required)
PY
git -C "$root" rev-parse HEAD > "$out/orchestration-revision.txt"
printf '%s\n' 'MAIN CONTROLLER/COMPOSITE OBJECT DIAGNOSTIC ONLY. No modpost, module-link, module loading, board DT, boot or hardware claim.' > "$out/STATUS.txt"
make -C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1 W=1 -j4 \
    KCONFIG_EXT_PREFIX="$dm/" DEVICE_MODULES_REL_DIR="$dm" \
    DEVICE_MODULES_PATH="$kernel/$dm" KERNEL_SRC="$kernel" \
    "DEVCIE_MODULES_INCLUDE=-I$kernel/$dm/include" \
    M=drivers/input/touchscreen/nt36672c-everpal nt36672c-everpal.o \
    2>&1 | tee "$out/controller-build.log"
for object in "$out/drivers/input/touchscreen/nt36672c-everpal/"*.o; do
    test -s "$object"
    llvm-nm --defined-only "$object" >> "$out/controller-symbols.txt"
    printf '\n%s\n' "$object" >> "$out/controller-undefined.txt"
    llvm-nm --undefined-only "$object" >> "$out/controller-undefined.txt"
    llvm-readelf --wide --file-header "$object" >> "$out/controller-elf.txt"
    sha256sum "$object" >> "$out/controller-objects.sha256"
done
