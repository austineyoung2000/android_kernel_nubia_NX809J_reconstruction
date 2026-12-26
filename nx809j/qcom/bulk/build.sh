#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
repo=${NX_SYSMON_REPO:-$out/qcom-cache/sysmon.git}
rev=4012e6925ca71bc6de5897c94d2dd68eb31c5553
stock=$(realpath "${1:?Pass the stock module directory}")
mode=${2:-build}
case "$mode" in
    build)
        providers=$(realpath "${3:?Pass OBJECTS}")/providers
        usb=$(realpath "$3")/usb
        power=$(realpath "${4:?Pass POWER}")
        perf=$(realpath "${5:?Pass PERF}")
        transport=$(realpath "${6:?Pass TRANSPORT}")
        for sym in "$out" "$providers" "$usb" "$power" "$perf" "$transport"; do
            test -s "$sym/Module.symvers" || { echo "Missing $sym/Module.symvers" >&2; exit 1; }
        done
        for opt in ARM64_4K_PAGES MODVERSIONS MODULE_SIG MODULE_SIG_ALL MODULE_SIG_PROTECT CFI_CLANG CFI_ICALL_NORMALIZE_INTEGERS TRIM_UNUSED_KSYMS FORTIFY_SOURCE UBSAN_BOUNDS STACKPROTECTOR_STRONG; do
            grep -Fxq "CONFIG_$opt=y" "$out/.config" || { echo "Missing CONFIG_$opt" >&2; exit 1; }
        done
        grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
        ;;
    stage) mkdir -p "$out" ;;
    *) echo 'Expected stage or build' >&2; exit 2 ;;
esac
dest=$(mktemp -d "$out/bulk.XXXXXXXX")
echo "Bulk output $dest"
mkdir "$dest/platform"
mapfile -t dirs < <(cut -f3 "$here/sources.tsv" | sed 's@/[^/]*$@@' | sort -u)
git -C "$repo" archive "$rev" include "${dirs[@]}" | tar -x -C "$dest/platform"
python3 "$here/stage.py" "$dest/platform" "$dest/modules"
audit=(python3 "$here/audit.py" "$dest/platform" "$stock" "$dest")
"${audit[@]}"
python3 "$here/tables.py" "$dest/platform" "$stock" | tee "$dest/tables.txt"
if [[ $mode == stage ]]; then exit 0; fi
failed=0
for group in "$dest"/modules/*; do
    name=${group##*/}
    echo "Building $name"
    if make -k -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 \
        KBUILD_GENDWARFKSYMS_STABLE=1 M="$group" -j"${JOBS:-8}" \
        KBUILD_EXTRA_SYMBOLS="$providers/Module.symvers $usb/Module.symvers $power/Module.symvers $perf/Module.symvers $transport/Module.symvers" \
        modules >"$dest/$name.log" 2>&1; then
        echo "$name linked"
    else
        echo "$name failed, see $dest/$name.log" >&2
        failed=1
    fi
done
"${audit[@]}" --built "$dest/modules" >"$dest/comparison.log" 2>&1 || failed=1
cat "$dest/comparison.log"
exit "$failed"
