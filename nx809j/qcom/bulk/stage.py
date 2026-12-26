# SPDX-License-Identifier: GPL-2.0-only
"""Generate separate, source-pinned external Kbuild targets."""
from collections import defaultdict
from pathlib import Path
import hashlib
import shutil
import sys

here = Path(__file__).resolve().parent
flags = {
    "clock": "COMMON_CLK_QCOM_MODULE QCOM_GDSC QCOM_RPMH_MODULE QCOM_COMMAND_DB_MODULE",
    "fabric": "INTERCONNECT_QCOM_BCM_VOTER_MODULE INTERCONNECT_QCOM_RPMH_MODULE QCOM_CRM_V2_MODULE QCOM_COMMAND_DB_MODULE QCOM_RPMH_MODULE QCOM_SOCINFO_MODULE",
    "pins": "PINCTRL_MSM_MODULE",
    "geni": "MSM_GPI_DMA_MODULE IPC_LOGGING_MODULE QCOM_SMEM_MODULE PINCTRL_MSM_MODULE",
    "regulator": "REGULATOR_DEBUG_CONTROL_MODULE REGULATOR_PROXY_CONSUMER_MODULE QCOM_RPMH_MODULE QCOM_COMMAND_DB_MODULE IPC_LOGGING_MODULE",
    "phy": "USB_REPEATER_MODULE QCOM_SCM_MODULE PHY_QCOM_UFS_MODULE",
    "peripheral": "QCOM_SCM_MODULE IPC_LOGGING_MODULE",
}


def main(platform, dest):
    groups = defaultdict(list)
    for line in (here/"sources.tsv").read_text().splitlines():
        group, name, src, digest = line.split()
        if hashlib.sha256((platform/src).read_bytes()).hexdigest() != digest:
            raise ValueError("Source mismatch "+src)
        groups[group].append((name, Path(src)))
    if groups.keys() != flags.keys():
        raise ValueError("Unexpected module groups")
    dest.mkdir()
    for group, entries in sorted(groups.items()):
        root = dest/group
        root.mkdir()
        lines = ["# SPDX-License-Identifier: GPL-2.0-only",
                 "ccflags-y += -I$(srctree) -I$(src)/../../platform/include",
                 "ccflags-y += "+" ".join("-DCONFIG_"+f+"=1" for f in flags[group].split())]
        for directory in sorted({p.parent for _, p in entries}):
            folder = root/directory
            folder.mkdir(parents=True)
            for h in (platform/directory).glob("*.h"):
                shutil.copyfile(h, folder/h.name)
            lines.append(f"ccflags-y += -I$(src)/{directory}")
        for name, path in entries:
            shutil.copyfile(platform/path, root/path)
            lines += [f"obj-m += {name}.o", f"{name}-y := {path.with_suffix('.o')}"]
        (root/"Kbuild").write_text("\n".join(lines)+"\n")
        print(group, len(entries))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
