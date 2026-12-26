#!/usr/bin/env bash
# Compile and assemble a separate offline candidate. Never flash or install.
set -euo pipefail
r="$(cd "$(dirname "$0")" && pwd)"
base="$PWD"
case "${1:-incremental}" in incremental|clean) ;; *) echo 'Usage: build-isolated.sh [incremental|clean]' >&2; exit 2;; esac
test ! -e experimental-global-01 || { echo 'Move existing experimental-global-01 aside first; refusing to overwrite it.' >&2; exit 2; }
sha256sum -c "$r/baseline.sha256"
test -f abi22/audit/inventory.tsv
test -d stock
mkdir -p experimental-global-01/{core,stages,logs}
if [[ "${1:-incremental}" == clean ]]; then
  cp out/{.config,abi_symbollist.raw,protected_module_names_list} experimental-global-01/core/
else
  # Use physical copies/reflinks only, not hard links to baseline objects.
  python3 - <<'PY'
from pathlib import Path
import subprocess
for p in Path('out').iterdir():
 if p.is_dir() and not p.is_symlink() and ('.' in p.name or p.name in {'qcom-cache','ir'}):continue
 if p.name=='host-test':continue
 subprocess.run(['cp','-a','--reflink=auto',str(p),'experimental-global-01/core'],check=True)
PY
fi
# Caller must already have configured the correct LLVM/Clang 19, Rust, pahole,
# host tools and Python pyelftools environment, e.g. source the prepared env.
# Do not export or pack signing keys.
make -C kernel/kernel_platform/common O="$base/experimental-global-01/core" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 -j"${JOBS:-9}" Image modules > experimental-global-01/logs/core-build.log 2>&1
cmp out/.config experimental-global-01/core/.config
cmp out/Module.symvers experimental-global-01/core/Module.symvers
python3 "$r/rebuild.py" > experimental-global-01/logs/rebuild.log 2>&1
python3 "$r/assemble.py" > experimental-global-01/logs/integration.log 2>&1
sha256sum -c "$r/baseline.sha256"
echo "Experimental compile-only bundle: $base/experimental-global-01/candidate-set"
echo 'See experimental-global-01/audit/summary.json. No boot image or flashable package was produced.'
