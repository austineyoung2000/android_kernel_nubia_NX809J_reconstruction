"""Static ARM64 comparison. No module loading or changes to ELF files."""
import argparse
import csv
from pathlib import Path
import struct

from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from module_versions import inspect

HOOKS = ["android_rvh_" + name for name in (
    "set_task_cpu", "new_task_stats", "account_irq", "enqueue_task",
    "dequeue_task", "try_to_wake_up", "tick_entry", "schedule",
)] + ["android_vh_scheduler_tick"]
CALLBACK = "nbia_android_rvh_wakeup_success"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def branch(word, pc):
    # B, BL, conditional B, CBZ/CBNZ, TBZ/TBNZ
    if word & 0x7c000000 == 0x14000000:
        bits, value = 26, word
    elif word & 0xff000010 == 0x54000000 or word & 0x7e000000 == 0x34000000:
        bits, value = 19, word >> 5
    elif word & 0x7e000000 == 0x36000000:
        bits, value = 14, word >> 5
    else:
        return None
    sign = 1 << (bits - 1)
    return pc + 4 * ((value & (sign - 1)) - (value & sign))


def read_module(path, stock):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_index(".text")
        code = elf.get_section(text).data()
        symbols = list(elf.get_section_by_name(".symtab").iter_symbols())
        funcs = {s.name: (s["st_value"], s["st_size"]) for s in symbols
                 if s["st_shndx"] == text and s["st_info"]["type"] == "STT_FUNC"}
        locations = {(s["st_shndx"], s["st_value"]): s.name for s in symbols
                     if s["st_info"]["type"] in ("STT_OBJECT", "STT_FUNC") and s["st_size"]}
        rel = {}
        for section in elf.iter_sections():
            if not isinstance(section, RelocationSection):
                continue
            require(elf.get_section(section["sh_link"]).name == ".symtab", section.name)
            for r in section.iter_relocations():
                sym = symbols[r["r_info_sym"]]
                index, add = sym["st_shndx"], r["r_addend"]
                if stock and index == text:
                    start, size = funcs[CALLBACK]
                    if start <= sym["st_value"] + add < start + size:
                        require(section.name == ".rela.init.eh_frame", "Review " + section.name)
                if section["sh_info"] == text:
                    off = r["r_offset"]
                    require(off not in rel, "Overlapping text relocations")
                    rel[off] = (r["r_info_type"], sym.name, index, add)
        if stock:
            audit_registration(code, funcs, text, rel, symbols)
        result = {}
        for name in HOOKS:
            start, length = funcs[name]
            body = []
            for pc in range(start, start + length, 4):
                word, = struct.unpack_from("<I", code, pc)
                if pc in rel:
                    kind, target, index, add = rel[pc]
                    if not target:
                        sec = elf.get_section(index)
                        if sec.name == ".rodata.str1.1":
                            target = sec.data()[add:].split(b"\0", 1)[0]
                        else:
                            matches = [(s.name, add - s["st_value"]) for s in symbols
                                       if s["st_shndx"] == index and s["st_info"]["type"] == "STT_OBJECT"
                                       and s["st_value"] <= add < s["st_value"] + s["st_size"]]
                            require(len(matches) == 1, f"Ambiguous {sec.name}+{add:x}")
                            target = (sec.name, *matches[0])
                        add = 0
                    body.append((word, kind, target, add))
                elif word >> 26 == 0x25:  # BL to a local function
                    body.append(("BL", locations[text, branch(word, pc)]))
                else:
                    body.append(word)
            result[name] = body
        return result


def audit_registration(code, funcs, text, rel, symbols):
    start, length = funcs[CALLBACK]
    require(not any(s.name in ("__ksymtab_" + CALLBACK, "__tracepoint_android_rvh_wakeup_success")
                    for s in symbols), "Review export or new wake hook")
    for pc in range(0, len(code), 4):
        if pc in rel or start <= pc < start + length:
            continue
        dest = branch(struct.unpack_from("<I", code, pc)[0], pc)
        require(dest is None or not start <= dest < start + length, f"Callback branch at {pc:x}")
    # Positive controls from the same pinned binary. Check both halves of
    # each address materialization and the call to the registration routine.
    for offset, event, handler, register in (
        (0x2bd4, "android_rvh_try_to_wake_up", "android_rvh_try_to_wake_up", "android_rvh_probe_register"),
        (0x2c80, "android_rvh_ttwu_cond", "android_rvh_ttwu_cond", "android_rvh_probe_register"),
        (0x3cc18, "android_vh_sched_setaffinity_early", "nbia_sched_setaffinity_early", "tracepoint_probe_register"),
    ):
        for delta, kind in ((0, 275), (4, 277)):
            require(rel[offset + delta][:2] == (kind, "__tracepoint_" + event), event)
            require(rel[offset + 8 + delta] == (kind, "", text, funcs[handler][0]), handler)
        require(rel[offset + 20][:2] == (283, register), register)
        print(event, "->", handler)
    callers = [pc for pc, r in rel.items() if r[1] == "q_scp_work"]
    require(callers == [start + 24] and rel[callers[0]][0] == 283, "Review queue callers")
    print("Persistence callback has no direct incoming branch or non-unwind relocation")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("vendor_boot", type=Path)
parser.add_argument("perf", type=Path)
args = parser.parse_args()
with Path(__file__).with_name("vendor.tsv").open() as stream:
    digest = next(row["sha256"] for row in csv.DictReader(stream, delimiter="\t")
                  if row["file"] == "sched-walt.ko")
stock = args.vendor_boot / "sched-walt.ko"
built = args.perf / stock.name
inspect(stock, digest)
imports, _, _ = inspect(built)
reference = read_module(stock, True)
candidate = read_module(built, False)
others = [p for p in args.vendor_boot.rglob("*.ko") if p != stock]
for path in others:
    data = path.read_bytes()
    require(not any(key in data for key in (b"android_rvh_wakeup_success", b"q_scp_work")),
            "Review " + path.name)
print("Other supplied modules scanned for callback and queue names", len(others))
failed = bool(set(imports) & {"ext_sched_class", "__scx_ops_enabled"})
for name in HOOKS:
    ok = reference[name] == candidate[name]
    print(name, len(candidate[name]) * 4, "bytes, normalized match", ok)
    failed |= not ok
raise SystemExit(int(failed))
