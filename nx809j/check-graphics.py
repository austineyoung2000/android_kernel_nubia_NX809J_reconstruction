"""Fail on any mismatch, including the known scheduler difference."""
import argparse
import csv
from pathlib import Path
from module_versions import inspect
from elftools.elf.elffile import ELFFile

def gpu_metadata(path):
    with path.open("rb") as f:
        entries = ELFFile(f).get_section_by_name(".modinfo").data().split(b"\0")
    result = {}
    for field in ("alias", "parm", "parmtype", "firmware", "depends"):
        values = [e.split(b"=", 1)[1].decode() for e in entries if e.startswith((field+"=").encode())]
        if field == "depends":
            if len(values) != 1:
                raise ValueError("Expected one dependency list")
            values = values[0].split(",")
        result[field] = sorted(values)
    return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("references",type=Path)
parser.add_argument("display",type=Path)
parser.add_argument("--perf",type=Path)
parser.add_argument("--power",type=Path)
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
files = []
for directory, names in [(args.display,display),(args.perf,performance),(args.power,power)]:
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
    if path.name == "msm_kgsl.ko":
        stock = gpu_metadata(reference)
        built = gpu_metadata(path)
        for key, values in stock.items():
            if values != built[key]:
                print(key, "stock", values, "candidate", built[key])
                failed = True
        if stock == built:
            print("GPU metadata matches", {k:len(v) for k,v in stock.items()})
raise SystemExit(int(failed))
