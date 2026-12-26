#!/usr/bin/env bash
# Compile only. No automatic installation or change to the kernel build.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
dest=$(mktemp -d "$out/fan.XXXXXXXX")
echo "Isolated fan comparison: $dest"
echo "Do not install. GPIO, regulator and PWM behavior not hardware tested." >&2
cp "$here"/{soc_fan.c,profile.h} "$dest/"
echo 'obj-m += soc_fan.o' >"$dest/Kbuild"
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" modules
