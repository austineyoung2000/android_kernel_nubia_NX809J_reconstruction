#!/usr/bin/env bash
# Run from the prepared reconstruction workspace, after sourcing env.
set -euo pipefail
r="$(cd "$(dirname "$0")" && pwd)"
base="$PWD"
sha256sum -c "$r/common-kernel.sha256"
test ! -e abi22
mkdir -p abi22/pinctrl/drivers/pinctrl/qcom abi22/fan-oem
oem=8de9d7cd9c27d419b33569e2d0480a40911afb68
git --git-dir=mirrors/nubia8550.git show "$oem:drivers/pinctrl/qcom/pinctrl-msm.c" > abi22/pinctrl-old.c
git --git-dir=mirrors/nubia8550.git show "$oem:drivers/pci/controller/pci-msm-msi.c" > abi22/pci-old.c
git --git-dir=mirrors/nubia8550.git show "$oem:drivers/usb/repeater/repeater-i2c-eusb2.c" > abi22/repeater-i2c-old.c
git --git-dir=mirrors/nubia8550.git show "$oem:drivers/usb/repeater/repeater-qti-pmic-eusb2.c" > abi22/repeater-pmic-old.c
git --git-dir=mirrors/nubia8550.git show "$oem:drivers/vendor/common/fan/soc_fan.c" > abi22/fan-oem/source-original.c
sha256sum -c "$r/oem-source.sha256"
p=abi22/pinctrl
cp -R restored-tail/include "$p/"
cp restored-tail/drivers/pinctrl/qcom/{pinctrl-msm.c,pinctrl-msm.h,canoe-gpio.h} "$p/drivers/pinctrl/qcom/"
patch --batch --fuzz=0 -d "$p" -p1 < "$r/pinctrl.patch"
cp "$r/pinctrl.Kbuild" "$p/Kbuild"
python - <<'PY'
from pathlib import Path
Path('abi22/pinctrl/providers.symvers').write_text(''.join(l for l in Path('recovery94/providers.symvers').read_text().splitlines(True) if Path(l.split()[2]).name.replace('-','_')!='pinctrl_msm'))
PY
make -C kernel/kernel_platform/common O="$base/out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 M="$base/$p" KBUILD_EXTRA_SYMBOLS="$base/$p/providers.symvers" -j"${JOBS:-9}" modules
sha256sum -c "$r/built.sha256"
sha256sum -c "$r/common-kernel.sha256"
python kernel/nx809j/qcom/integration/audit.py --base "$base" --stock stock --manifest integration/reference-manifests --kernel-output out --report abi22/audit --prior-inventory abi27/audit-release/inventory.tsv --improve abi22/pinctrl/pinctrl-msm.ko --common-provider out/net/rfkill/rfkill.ko --common-provider out/lib/crypto/libarc4.ko $(find out remaining-plan-v3 restored-* followup-* next17 oem-reference abi-proc/pump abi-eight/pwrkey abi-three/ramdisk final-nine/pm final-nine/dload integration/q6 normal49/platform recovery94/platform recovery94/external recovery94/fan recovery94/secure recovery94/drm abi27/platform abi27/nfc abi27/gpi abi22/pinctrl -maxdepth 0 -type d)
