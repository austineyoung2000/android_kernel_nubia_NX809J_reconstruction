"""Fail on any mismatch, including the known scheduler difference."""
import argparse
import csv
from pathlib import Path
from module_versions import inspect
from module_versions import module_metadata
from elftools.elf.elffile import ELFFile


def nbia_modes(path):
    names = set("""sched_affinity_ctrl sched_class_persisted sched_class_persisted_active_tms
        sched_class_persisted_debug sched_early_downmigrate sched_early_upmigrate
        sched_nbia_debug sched_nbia_queuework_enable sched_nbia_rate_tns
        sched_nbia_rbuffer_size sched_prio_adjusted_info""".split())
    modes = {}
    with path.open("rb") as f:
        elf = ELFFile(f)
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            key = sym.name.removesuffix("_attr")
            if key in names and sym["st_size"] == 32 and sym["st_info"]["type"] == "STT_OBJECT":
                # AArch64 kobj_attribute starts with a name pointer and umode_t.
                offset = sym["st_value"] + 8
                data = elf.get_section(sym["st_shndx"]).data()
                modes[key] = int.from_bytes(data[offset:offset + 2], "little")
    return modes


def safg_defaults(path):
    values = {}
    with path.open("rb") as f:
        elf = ELFFile(f)
        for symbol in elf.get_section_by_name(".symtab").iter_symbols():
            if symbol.name.startswith("safg_") and symbol["st_info"]["type"] == "STT_OBJECT" and symbol["st_size"] == 4:
                section = elf.get_section(symbol["st_shndx"])
                offset = symbol["st_value"]
                values[symbol.name] = int.from_bytes(section.data()[offset:offset+4], "little", signed=True)
    return values


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("references",type=Path)
parser.add_argument("display",type=Path)
parser.add_argument("--perf",type=Path)
parser.add_argument("--power",type=Path)
parser.add_argument("--transport",type=Path)
parser.add_argument("--gpu",type=Path)
parser.add_argument("--device-kgsl",type=Path)
args = parser.parse_args()
if bool(args.gpu) != bool(args.device_kgsl):
    parser.error("Supply both --gpu and --device-kgsl")
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
display = """msm_hfi_core msm_ext_display sync_fence qcom_va_minidump
panel_event_notifier drm_display_helper msm_sysstats coresight ifas_inner
governor_gpubw_mon governor_msm_adreno_ro governor_msm_adreno_tz llcc-qcom qcom_iommu_util"""
performance = "qcom-pmu-lib qcom_llcc_pmu qcom_scmi_client socinfo msm_performance sched-walt"
power = "cmd-db qcom_aoss mdt_loader qcom-dcvs dcvs_fp qcom_rpmh"
transport = """altmode-glink qti_pmic_glink pdr_interface qcom_pdr_msg qmi_helpers
pinctrl-msm spmi-pmic-arb dwc3-msm redriver qti-regmap-debugfs wcd_usbss_i2c
qseecom_proxy si_core_module mem_object smcinvoke_dlkm hdcp_qseecom_dlkm"""
files = []
for directory, names in [(args.display,display),(args.perf,performance),(args.power,power),(args.transport,transport)]:
    if directory:
        for name in names.split():
            filename = name+".ko"
            files.append((directory/filename,args.references/filename,hashes[filename]))
if args.gpu:
    files.append((args.gpu/"msm_kgsl.ko",args.device_kgsl,
                  "35c4413aa5eaf923880a27bcf9321f4777ea5a3d13d0892706e547e9d406e208"))
failed = False
for path, reference, digest in files:
    actual = inspect(path)
    expected = inspect(reference,digest)
    print(path.name,len(expected[0]),"required,",len(expected[1]),"exported")
    for label,a,b in zip(("required","exported"),actual[:2],expected[:2]):
        if a != b:
            print(label,"missing",sorted(b.keys()-a.keys()),"added",sorted(a.keys()-b.keys()),
                  "different CRC",sorted(k for k in a.keys() & b.keys() if a[k]!=b[k]))
            failed = True
    if path.name == "sched-walt.ko":
        ref_modes, modes = nbia_modes(reference), nbia_modes(path)
        if len(ref_modes) != 11 or modes != ref_modes:
            print("NBIA descriptors differ", ref_modes, modes)
            failed = True
        else:
            print("NBIA descriptors match", len(modes), "modes", sorted(set(map(oct, modes.values()))))
        defaults = safg_defaults(reference)
        if len(defaults) != 4 or safg_defaults(path) != defaults:
            print("SAFG defaults differ", defaults, safg_defaults(path))
            failed = True
        else:
            print("SAFG defaults match", dict(sorted(defaults.items())))
    if path.name in ("msm_kgsl.ko", "sched-walt.ko"):
        stock = module_metadata(reference)
        built = module_metadata(path)
        for key, values in stock.items():
            if values != built[key]:
                print(key, "stock", values, "candidate", built[key])
                failed = True
        if stock == built:
            print("GPU metadata matches" if path.name == "msm_kgsl.ko" else "WALT metadata matches", {k:len(v) for k,v in stock.items()})
raise SystemExit(int(failed))
