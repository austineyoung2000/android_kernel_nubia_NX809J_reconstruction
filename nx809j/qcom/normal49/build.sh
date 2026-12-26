#!/usr/bin/env bash
# Reproduce from the prior audited workspace, not a fresh standalone kernel checkout.
set -euo pipefail
recipe="$(cd "$(dirname "$0")" && pwd)"
test ! -e normal49
test -d remaining-plan-v3/platform
test -f integration/audit-final/inventory.tsv
test -f out/Module.symvers
sha256sum -c "$recipe/common-kernel.sha256"
mkdir normal49
cp -a remaining-plan-v3/platform normal49/platform
find normal49/platform -type f \( -name '*.o' -o -name '*.ko' -o -name '*.mod' -o -name '*.mod.c' -o -name '*.cmd' -o -name 'Module.symvers' -o -name 'modules.order' \) -delete
python "$recipe/stage.py"
cmp normal49/source-map.tsv "$recipe/source-map.tsv"
patch --batch --fuzz=0 -d normal49/platform -p1 < "$recipe/stock-alignment.patch"
cp "$recipe/Kbuild" normal49/platform/Kbuild
make -C kernel/kernel_platform/common O="$PWD/out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 M="$PWD/normal49/platform" KBUILD_EXTRA_SYMBOLS="$PWD/normal49/providers.symvers" -j"${JOBS:-9}" modules
