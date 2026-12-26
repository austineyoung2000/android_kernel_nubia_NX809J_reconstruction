#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Isolated integration comparison, never deploy.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Completed strict ARM64 output}")
src=$(realpath "${1:?Previously staged Q6 source directory}")
bridge=$(realpath "${2:?Source-built bridge provider directory}")
zlog=$(realpath "${3:?Verified source-built stock-ABI ZLOG stage}")
extra=${NX_Q6_PROVIDER_SYMVERS:?Actual provider tables excluding obsolete ZLOG/Q6 tables}
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
(cd "$src"; sha256sum -c "$here/q6-source.sha256")
cmp "$src/include/vendor/comdef/zlog_common_base.h" "$zlog/vendor/comdef/zlog_common_base.h"
# Require one source-built ZLOG provider and no conflicting older provider table.
for table in $extra; do
    if grep -Eq '[[:space:]](zlog_client_notify|zlog_client_record|zlog_register_client)[[:space:]]' "$table"; then
        echo "Obsolete/duplicate ZLOG provider in $table" >&2; exit 1
    fi
done
for symbol in zlog_client_notify zlog_client_record zlog_register_client; do
    grep -Eq "[[:space:]]$symbol[[:space:]]" "$zlog/Module.symvers"
done
dest=$(mktemp -d "$out/integration-q6.XXXXXXXX")
echo "Comparison output: $dest"
while read -r hash path; do
    mkdir -p "$dest/$(dirname "$path")"
    cp "$src/$path" "$dest/$path"
done <"$here/q6-source.sha256"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
make -C "$root/kernel_platform/common" O="$out" M="$dest" BRIDGE="$bridge" KBUILD_EXTRA_SYMBOLS="$extra $zlog/Module.symvers" -j"${JOBS:-6}" modules >"$dest/build.log" 2>&1
echo "Comparison completed: $dest"
