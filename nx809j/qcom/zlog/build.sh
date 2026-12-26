#!/usr/bin/env bash
# Compile only. No binary modules or reference symbol tables are used as input.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:-$root/out-nx809j}")
src=$(realpath "${1:?Pass kernel_platform_msm-kernel checkout at 8de9d7cd9c27d419b33569e2d0480a40911afb68}")
dest=$(mktemp -d "${NX_ZLOG_TMP:-$out}/zlog.XXXXXXXX")
echo "Isolated ZLOG comparison: $dest"
echo "Do not install. Client lifetime and device access are untested." >&2
mkdir -p "$dest/vendor/comdef"
for part in zlog_common zlog_exception; do
    cp "$src/drivers/vendor/common/zlog/$part/$part".{c,h} "$dest/"
done
cp "$src/include/vendor/comdef/zlog_common_base.h" "$dest/vendor/comdef/"
cd "$dest"
while read -r hash path; do
    if [[ $(git hash-object --no-filters "$path") != "$hash" ]]; then
        echo "Unexpected source blob for $path" >&2
        exit 1
    fi
done <<'BLOBS'
1b616b71283429ac9b1d44f103c0bcdb36d281f9 vendor/comdef/zlog_common_base.h
58154a9348d4fed04b4a378bb4c977e9d77578bb zlog_common.c
83ada66f9e6a61578fd26df2c7c22ffdec143e84 zlog_exception.c
0c5b3ca0ae5a9fc5aa63777bb0fd42784f35a108 zlog_common.h
6b772bf275fa497a06d2d6208642cfde42c11549 zlog_exception.h
BLOBS
# Both operands are size_t. Keep the compiler's format checks enabled.
sed -i 's/count(%d) != zlog_cmd_t(%d)/count(%zu) != zlog_cmd_t(%lu)/' zlog_common.c
cat >Kbuild <<'KBUILD'
obj-m += zlog_common.o zlog_exception.o
ccflags-y += -I$(src) -DCONFIG_VENDOR_ZTE_LOG_EXCEPTION=1
KBUILD
make -C "$root/kernel_platform/common" O="$out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 \
    M="$dest" -j"${JOBS:-4}" modules
