#!/usr/bin/env bash
# No loading. Compare these three pinned Coding-BR sources only in scratch.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
src=$(realpath "${1:?Directory with the three unmodified Coding-BR C files}")
dest=$(mktemp -d "$out/charging.XXXXXXXX")
echo "Isolated charging comparison: $dest"
echo "Do not install. Unverified supply ABI and device policy." >&2
cp "$src"/{zte_power_supply,zte_charger_policy,zte_misc}.c "$dest/"
cd "$dest"
sha256sum -c - <<'SUMS'
ec2be9fcb34d01574428ac3a3104234244886c63e2ed581093b9263974092804  zte_charger_policy.c
35d4c93079b0e3bf77181f769115b1a96146d28159e2955694e9df7f9c1e9071  zte_misc.c
0299ef36bceb4f285c8387cdf937ec2f2b28a82c23df4dcad17691bb9d6cc851  zte_power_supply.c
SUMS
git apply --no-index "$here/policy.patch"
git apply --no-index "$here/battery.patch"
git apply --no-index "$here/providers.patch"
git apply --no-index "$here/lifetime.patch"
git apply --no-index "$here/drain.patch"
cp "$here"/{battery,callbacks,properties,supply,pack,registry,cleanup}.h .
echo 'obj-m += zte_power_supply.o zte_charger_policy.o zte_misc.o' >Kbuild
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" modules
