"""Offline comparison of sleep and telemetry trials against pinned vendor_boot files."""
import csv
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import add, inspect, module_metadata
from rproc_compare import snapshot


def by_object(path):
    data, refs, code, _ = snapshot(path)
    objects = {}
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            if sym["st_info"]["type"] != "STT_OBJECT" or not sym["st_size"]:
                continue
            section = elf.get_section(sym["st_shndx"]).name
            if section not in data:
                continue
            start = sym["st_value"]
            key = section, sym.name
            if key in objects:
                raise ValueError(key)
            objects[key] = start, data[section][start:start+sym["st_size"]]

    def address(section, offset):
        for key, (start, raw) in objects.items():
            if key[0] == section and start <= offset < start + len(raw):
                return key, offset - start
        return section, offset

    def target(ref):
        if ref and ref[1] in data:
            return ref[0], *address(ref[1], ref[2])
        return ref

    named = {key: raw for key, (_, raw) in objects.items()}
    mapped = {address(*k): target(v) for k, v in refs.items()}
    text = {name: [(w, target(t)) for w, t in ops] for name, ops in code.items()}
    return named, mapped, text


if len(sys.argv) != 7:
    sys.exit("check-sleep.py BOOT SLEEP KERNEL_SYMVERS OBJECTS POWER SYSMON")
boot, stage, kernel, obj, power, sysmon = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
versions = {}
for table in [kernel, *[p/"Module.symvers" for p in
                        (obj/"rproc", obj/"providers", power, sysmon)]]:
    for line in table.read_text().splitlines():
        value, key, *_ = line.split()
        add(versions, key, int(value, 16))
cleanup = {"tracepoint_probe_unregister", "tracepoint_srcu", "synchronize_srcu", "synchronize_rcu"}
exact = 0
for driver in ("boot_stats", "cpuss_telemetry", "qcom_cpuss_sleep_stats_v4", "lmh_stats",
               "smp2p_sleepstate", "smp2p", "adsp_sleepmon", "qcom_stats"):
    name = driver + ".ko"
    stock, trial = boot/name, stage/name
    a, b = inspect(stock, hashes[name]), inspect(trial)
    extra = b[0].keys() - a[0].keys()
    if not a[0].items() <= b[0].items() or extra != (cleanup if driver == "qcom_stats" else set()):
        raise ValueError("Unexpected import differences in " + name)
    if not b[0].items() <= versions.items():
        raise ValueError("Unresolved imports in " + name)
    if a[1] != b[1] or module_metadata(stock) != module_metadata(trial):
        raise ValueError("Exports or metadata differ in " + name)
    for key, value in b[1].items():
        add(versions, key, value)
    print(name, "matching stock imports", len(a[0]), "exports", len(a[1]),
          "selected metadata matches, extra imports", sorted(extra))
    left, right = by_object(stock), by_object(trial)
    diff = sorted(k for k in left[2].keys() | right[2].keys()
                  if left[2].get(k) != right[2].get(k))
    print("Executable sections identical", a[2] == b[2], "named data identical",
          left[:2] == right[:2], "differing resolved .text functions", diff)
    if driver == "smp2p":
        x, y = left[2]["qcom_smp2p_intr"], right[2]["qcom_smp2p_intr"]
        # AND x24,x24,#0xffffffff and MOV w24,w24 both zero-extend the low word.
        if x != y and (len(x) != len(y) or [(i, u, v) for i, (u, v) in
                enumerate(zip(x, y)) if u != v] != [(182, (0x92407f18, None), (0x2a1803f8, None))]):
            raise ValueError("Unexpected SMP2P interrupt change")
    if a[2] == b[2]:
        exact += 1
print("Raw executable matches", exact, "of 8")
sys.exit(int(exact != 8))
