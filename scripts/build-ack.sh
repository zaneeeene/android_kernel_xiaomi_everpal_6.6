#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
kernel=${1:?usage: build-ack.sh KERNEL_DIR OUT_DIR}
out=${2:?usage: build-ack.sh KERNEL_DIR OUT_DIR}
kernel=$(realpath "$kernel")
mkdir -p "$out"
out=$(realpath "$out")
jobs=${JOBS:-2}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo 'JOBS must be positive' >&2; exit 2; }
args=(-C "$kernel" O="$out" ARCH=arm64 LLVM=1 LLVM_IAS=1)
clang --version | tee "$out/compiler.txt"
git -C "$kernel" rev-parse HEAD | tee "$out/source-revision.txt"
make "${args[@]}" gki_defconfig 2>&1 | tee "$out/config.log"
cp "$out/.config" "$out/requested.config"
make "${args[@]}" -j"$jobs" Image modules 2>&1 | tee "$out/build.log"
test -s "$out/arch/arm64/boot/Image"
cp "$out/.config" "$out/resolved.config"
sha256sum "$out/arch/arm64/boot/Image" > "$out/SHA256SUMS"
echo 'ACK BASELINE ONLY: this is not an everpal device kernel.' > "$out/STATUS.txt"
