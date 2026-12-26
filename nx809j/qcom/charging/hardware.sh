#!/usr/bin/env bash
# Compile only. Never load a trial GPIO driver or use it to select a charge rate.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
src=$(realpath "${1:?Pass Coding-BR reconstructed/nubia_hw_version directory}")
dest=$(mktemp -d "$out/hardware.XXXXXXXX")
echo "Isolated hardware comparison: $dest"
cp "$src"/nubia_hw_version.{c,h} "$dest/"
cd "$dest"
sha256sum -c - <<'SUMS'
bb9a57f9875c4fa6b7409d6493ecb4d5831246fa2a2625e62dc2e63160eaf8fe  nubia_hw_version.c
729291f1ae014d370034c013cf3a419adf7700dad537f120e21619c018f7f710  nubia_hw_version.h
SUMS
git apply --no-index "$here/hardware.patch"
echo 'obj-m += nubia_hw_version.o' >Kbuild
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" modules
