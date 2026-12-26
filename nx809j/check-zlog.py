"""Verify the pinned ZLOG providers and July device clients without loading modules."""
import csv
from pathlib import Path
import re
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect, add, module_metadata
from q6_compare import check_registration, callback_data, diagnostic_targets
from rproc_compare import check_stop, compare_paths


def functions(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        result = {}
        for s in elf.get_section_by_name(".symtab").iter_symbols():
            if s["st_info"]["type"] != "STT_FUNC" or not s["st_size"]:
                continue
            start = s["st_value"]
            raw = elf.get_section(s["st_shndx"]).data()
            result[s.name] = raw[start:start+s["st_size"]]
        return result


if len(sys.argv) < 8:
    sys.exit("check-zlog.py REFERENCES BOOT JULY_DEVICE ZLOG_STAGE SYSMON_STAGE Module.symvers OBJECTS [EXTRA_SYMVERS ...]")
refs, boot, device, stage, sysmon, kernel, obj = map(Path, sys.argv[1:8])
here = Path(__file__).parent
with (here/"vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
july = {name: digest for digest, name in
        (line.split() for line in (here/"20260709.sha256").read_text().splitlines())}
versions = {}
for table in [kernel, *map(Path, sys.argv[8:])]:
    for line in table.read_text().splitlines():
        value, name, *_ = line.split()
        add(versions, name, int(value, 16))
for cmd in obj.rglob("*.cmd"):
    for name, value in re.findall(r"^#SYMVER (\w+) (0x\w+)", cmd.read_text(), re.M):
        add(versions, name, int(value, 16))
providers = {}
failed = False
for name in ("zlog_exception.ko", "zlog_common.ko", "qcom_sysmon.ko", "qcom_pil_info.ko", "qcom_ramdump.ko",
             "microdump_collector.ko", "sysmon_subsystem_stats.ko"):
    if not name.startswith("zlog_"):
        ref, built = boot/name, sysmon/name
    else:
        ref, built = refs/name, stage/name
    a, b = inspect(ref, hashes[name]), inspect(built)
    for label, x, y in zip(("imports", "exports"), a, b):
        print(name, label, "matching", len(x.items() & y.items()), "stock", len(x), "trial", len(y))
        failed |= x != y
    if not b[0].items() <= versions.items():
        raise ValueError("Missing build dependencies for " + name)
    for key, crc in b[1].items():
        add(providers, key, crc)
        add(versions, key, crc)
    metadata = module_metadata(ref) == module_metadata(built)
    print("Selected metadata matches", metadata, "executable sections match", a[2] == b[2])
    left, right = functions(ref), functions(built)
    print("Different function bytes", sorted(k for k in left.keys() | right.keys()
                                              if left.get(k) != right.get(k)))
    failed |= not metadata or a[2] != b[2]
    if name in ("microdump_collector.ko", "sysmon_subsystem_stats.ko"):
        compare_paths(ref, built)
check_registration(refs/"zlog_common.ko", stage/"zlog_common.ko")
print("Registration block mapping, relocation targets and slot checks passed")
for name in ("zte_led.ko", "qcom_q6v5.ko"):
    req = inspect(device/name, july[name])[0]
    needed = {k: v for k, v in req.items() if k.startswith("zlog_")}
    matched = len(needed.items() & providers.items())
    print(name, "ZLOG versions", matched, "of", len(needed), "combined coverage",
          len(req.items() & versions.items()), "of", len(req))
    print("Unresolved", sorted(k for k, v in req.items() if versions.get(k) != v))
    failed |= matched != 3 or len(needed) != 3 or not req.items() <= versions.items()

name = "qcom_q6v5.ko"
a, b = inspect(device/name, july[name]), inspect(sysmon/name)
for label, x, y in zip(("imports", "exports"), a, b):
    print(name, "source", label, "matching", len(x.items() & y.items()), "of", len(x))
    print("Absent", sorted(x.keys() - y.keys()), "extra", sorted(y.keys() - x.keys()),
          "changed", sorted(k for k in x.keys() & y.keys() if x[k] != y[k]))
left, right = functions(device/name), functions(sysmon/name)
print("Different Q6V5 functions", sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k)))
print("Selected Q6V5 metadata matches", module_metadata(device/name) == module_metadata(sysmon/name), "executable sections match", a[2] == b[2])
metadata = module_metadata(device/name) == module_metadata(sysmon/name)
if callback_data(device/name) != callback_data(sysmon/name):
    raise ValueError("Unexpected callback code, type words or Q6V5 client data")
print("Panic accessors, name helper, type words and static client data match")
targets = diagnostic_targets(device/name)
if targets != diagnostic_targets(sysmon/name):
    raise ValueError("Q6V5 diagnostic references differ")
print("Matched diagnostic relocation targets", len(targets))
failed |= a != b or not metadata
if not b[0].items() <= versions.items():
    raise ValueError("Missing build dependencies for " + name)
check_stop(device/name, sysmon/name)
print("Q6V5 stop path matches after accounting for the shared zero return")
name = "qcom_q6v5_pas.ko"
req = inspect(device/name, july[name])[0]
before = len(req.items() & versions.items())
for key, crc in b[1].items():
    add(versions, key, crc)
print(name, "before Q6V5", before, "after", len(req.items() & versions.items()), "of", len(req))
print("Unresolved", sorted(k for k, v in req.items() if versions.get(k) != v))
failed |= not req.items() <= versions.items()
a, b = inspect(device/name, july[name]), inspect(sysmon/name)
for label, x, y in zip(("imports", "exports"), a, b):
    print(name, "source", label, "matching", len(x.items() & y.items()), "of", len(x),
          "trial", len(y))
if not b[0].items() <= versions.items():
    raise ValueError("Missing build dependencies for " + name)
stock, built = module_metadata(device/name), module_metadata(sysmon/name)
print("Selected PAS metadata matches", stock == built, "stock aliases", len(stock["alias"]),
      "executable sections match", a[2] == b[2])
left, right = functions(device/name), functions(sysmon/name)
print("Different PAS functions", sorted(k for k in left.keys() | right.keys()
                                         if left.get(k) != right.get(k)))
compare_paths(device/name, sysmon/name)
failed |= a != b or stock != built
sys.exit(int(failed))
