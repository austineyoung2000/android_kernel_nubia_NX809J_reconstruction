#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Source-only experimental validation, not a deployment script.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out=$(realpath "${NX_OUT:?Strict completed ARM64 output}")
src=$(realpath "${1:?Original oem-reference/zte_ramdisk_reboot source stage}")
grep -Fxq CONFIG_WERROR=y "$out/.config"
grep -Fxq '# CONFIG_CFI_PERMISSIVE is not set' "$out/.config"
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/abi-three.XXXXXXXX")
echo "Comparison output: $dest"
cp "$src/"{zte_ramdisk_reboot.c,Makefile} "$dest/"
echo "3dbe87232fb9f6314e7e5afd14f9f5aa20c28ab7162de14cf887689d8df85fbb  $dest/zte_ramdisk_reboot.c" | sha256sum -c -
git -C "$dest" apply --no-index "$here/ramdisk.patch"
python3 - "$here" "$dest" <<'PY'
import sys
from pathlib import Path
here, dest = map(Path, sys.argv[1:])
text = (dest / "zte_ramdisk_reboot.c").read_text()
a = text.index("static __used noinline int extract_ocp_info")
b = text.index("static int zte_get_xbl_log_memory_region", a)
# Host fixture only; not a kernel translation unit.
(dest / "parser-host.c").write_text((here / "parser-prefix.h").read_text() +
                                   text[a:b] + (here / "parser-test.c").read_text())
PY
"${HOSTCC:-clang}" -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer "$dest/parser-host.c" -o "$dest/parser-host"
"$dest/parser-host"
make -C "$root/kernel_platform/common" O="$out" M="$dest" -j"${JOBS:-6}" modules >"$dest/build.log" 2>&1
echo "Comparison completed: $dest"
