#!/usr/bin/env bash
# Rebuild from the preceding audited workspace and original selected stages.
set -euo pipefail
r="$(cd "$(dirname "$0")" && pwd)"
base="$PWD"
sha256sum -c "$r/common-kernel.sha256"
test ! -e abi27
mkdir -p abi27/{platform,nfc,gpi,regmap-trial}
git -C mirrors/nubia8550.git show 8de9d7cd9c27d419b33569e2d0480a40911afb68:drivers/irqchip/msm_show_resume_irq.c > abi27/resume-old.c
sha256sum -c "$r/oem-resume-source.sha256"
p=abi27/platform
cp -R recovery94/platform/include "$p/"
cp recovery94/platform/nx-canoe-options.h "$p/"
mkdir -p "$p/drivers/soc/qcom"
cp recovery94/platform/drivers/soc/qcom/{smp2p_sleepstate.c,sysmon_subsystem_stats.c} "$p/drivers/soc/qcom/"
cp recovery94/platform/drivers/irqchip/msm_show_resume_irq.c "$p/drivers/soc/qcom/"
patch --batch --fuzz=0 -d "$p" -p1 < "$r/platform.patch"
cp "$r/platform.Kbuild" "$p/Kbuild"
cp -R next17/st54/nfc/include abi27/nfc/
cp next17/st54/nfc/{st21nfc.c,st21nfc.h} abi27/nfc/
patch --batch --fuzz=0 -d abi27/nfc -p1 < "$r/nfc.patch"
cp "$r/nfc.Kbuild" abi27/nfc/Kbuild
p=abi27/gpi
cp -R normal49/platform/include "$p/"
cp normal49/platform/nx-canoe-options.h "$p/"
for dir in drivers/dma/qcom drivers/i2c/busses drivers/i3c/master drivers/spi drivers/tty/serial; do mkdir -p "$p/$dir"; done
cp normal49/platform/drivers/dma/qcom/{msm_gpi.c,msm_gpi_mmio.h} "$p/drivers/dma/qcom/"
cp normal49/platform/drivers/i2c/busses/{i2c-msm-geni.c,i2c-qup-trace.h} "$p/drivers/i2c/busses/"
cp recovery94/platform/drivers/i3c/master/{i3c-master-msm-geni.c,i3c-qup-trace.h} "$p/drivers/i3c/master/"
cp recovery94/platform/drivers/spi/{spi-msm-geni.c,spi-qup-trace.h} "$p/drivers/spi/"
cp recovery94/platform/drivers/tty/serial/{msm_geni_serial.c,serial_trace.h} "$p/drivers/tty/serial/"
patch --batch --fuzz=0 -d "$p" -p1 < "$r/gpi.patch"
cp "$r/gpi.Kbuild" "$p/Kbuild"
python - <<'PY'
from pathlib import Path
drop={'msm_gpi','i2c_msm_geni','i3c_master_msm_geni','spi_msm_geni','msm_geni_serial'}
Path('abi27/gpi/providers.symvers').write_text(''.join(l for l in Path('recovery94/providers.symvers').read_text().splitlines(True) if Path(l.split()[2]).name.replace('-','_') not in drop))
PY
p=abi27/regmap-trial
mkdir -p "$p/drivers/base/regmap"
cp -R restored-transport/include "$p/"
cp restored-transport/drivers/base/regmap/qti-regmap-debugfs.c "$p/drivers/base/regmap/"
cp "$r/regmap-trial.Kbuild" "$p/Kbuild"
build=(make -C kernel/kernel_platform/common O="$base/out" ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1 -j"${JOBS:-9}")
for stage in platform nfc regmap-trial; do
 "${build[@]}" M="$base/abi27/$stage" KBUILD_EXTRA_SYMBOLS="$base/recovery94/providers.symvers" modules
done
"${build[@]}" M="$base/abi27/gpi" KBUILD_EXTRA_SYMBOLS="$base/abi27/gpi/providers.symvers" modules
