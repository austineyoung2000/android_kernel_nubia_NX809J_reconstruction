#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Strict isolated comparisons; never install or flash these modules.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Completed ARM64 common kernel output}")
oem=$(realpath "${1:?Coding-BR mirror}")
legacy=$(realpath "${2:?Previously patched/built followup legacy stage}")
platform=$(realpath "${3:?Previously built platform stage}")
panel=$(realpath "${4:?Source-built panel stage}")
oem_base=$(realpath "${5:?Previously built OEM stage}")
zlog=$(realpath "${6:?Source-built stock-compatible ZLOG stage}")
extra=${NX_PROVIDER_SYMVERS:?Previously built provider tables}
[[ "$extra" == *"$oem_base/Module.symvers"* ]]
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/final-nine.XXXXXXXX")
echo "Comparison output: $dest"
for dir in tpd pm dload; do mkdir "$dest/$dir"; done
run() {
    local dir=$1 tables=$2; shift 2
    make -C "$root/kernel_platform/common" O="$out" M="$dest/$dir" -j"${JOBS:-6}" KBUILD_EXTRA_SYMBOLS="$tables" "$@" modules >"$dest/$dir/build.log" 2>&1
}
mkdir -p "$dest/pm/drivers/vendor/soc/qcom/pmlog" "$dest/dload/drivers/power/reset"
cp "$legacy/drivers/vendor/soc/qcom/pmlog/"{pm_debugging.c,pm_subsystems_sleep.c,pm_subsystems_sleep.h} "$dest/pm/drivers/vendor/soc/qcom/pmlog/"
(cd "$dest/pm/drivers/vendor/soc/qcom/pmlog"; sha256sum -c <<'CHECK'
252812a93f69f5044d124594f5018c2cddc0e0f441db55fb068a3c37f9d24133  pm_debugging.c
e4340a7780f96a37a08786abc0e8fbfb685c8aa7e633ca36f98c1ac97dae945a  pm_subsystems_sleep.c
fa6fc2022daeb736906e2da7ec90ed8c07c8ee5fd16158825e9d7b5af6106a4b  pm_subsystems_sleep.h
CHECK
)
git -C "$dest/pm" apply --no-index "$here/pm.patch"
sed -n '/^obj-m += pm_debug.o$/p;/^pm_debug-y/p;/^ccflags-y/p' "$legacy/Kbuild" | sed "s|\$(src)/../restored-panel/include|$panel/include|" >"$dest/pm/Kbuild"
run pm "$extra $legacy/Module.symvers"
cp -a "$platform/"{include,nx-canoe-options.h} "$dest/dload/"
cp "$platform/drivers/power/reset/qcom-dload-mode.c" "$dest/dload/drivers/power/reset/"
(cd "$dest/dload"; echo '3a527587b4274e8b4a877982db900753a28f19d8fd54ce494c85b44dc575e81b  drivers/power/reset/qcom-dload-mode.c' | sha256sum -c -)
git -C "$dest/dload" apply --no-index "$here/dload.patch"
{ head -3 "$platform/Kbuild"; grep -E '^obj-m \+= qcom-dload-mode.o|^qcom-dload-mode-y|^CFLAGS_drivers/power/reset/qcom-dload-mode.o' "$platform/Kbuild"; } >"$dest/dload/Kbuild"
run dload "$extra $legacy/Module.symvers"
mapfile -t paths <"$here/tpd-source-paths.txt"
git -C "$oem" archive d2e37ef321b63c71bba26a5b7d0a71fd0ffa3445:kernel_development/drivers/reconstructed/zte_tpd "${paths[@]}" | tar -x -C "$dest/tpd"
git -C "$dest/tpd" apply --no-index "$here/tpd.patch"
sed -i "s|\$(src)/../../restored-panel/include|$panel/include|" "$dest/tpd/Makefile"
if grep -Eq 'fno-sanitize=kcfi|Wno-' "$dest/tpd/Makefile"; then echo 'Unexpected compiler exceptions'; exit 1; fi
# Remove only the old provider's ZLOG records; use the actual replacement module's
# compiled table and matching header, not CRCs copied from stock.
awk '$3 !~ /\/zlog_common\/zlog_common$|\/zlog_exception\/zlog_exception$/' "$oem_base/Module.symvers" >"$dest/oem-without-zlog.symvers"
run tpd "${extra//$oem_base\/Module.symvers/$dest\/oem-without-zlog.symvers} $legacy/Module.symvers $zlog/Module.symvers" ZLOG_INCLUDE="$zlog"
echo "Comparison completed: $dest"
