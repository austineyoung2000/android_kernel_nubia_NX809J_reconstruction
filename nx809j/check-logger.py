"""Compare NX809J charger logger code and debugfs probe failures offline."""
import csv
from pathlib import Path
import re
import subprocess
import sys

from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata

NAME = "charger-ulog-glink.ko"


def probe_paths(path, calls, literals):
    dump = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", str(path)],
                                   text=True)
    probe = dump.split("<chg_ulog_probe>:", 1)[1].split("\n\n", 1)[0]
    ins = {int(pc, 16): " ".join(op.split()).split(" //")[0].split(" <")[0]
           for pc, op in re.findall(r"^\s*([0-9a-f]+):\s+(.+)$", probe, re.M)}
    sites = [(pc, name) for pc, name in sorted(calls.items()) if pc in ins
             and name in ("debugfs_create_dir", "debugfs_create_file_unsafe")]
    paths = {}
    for index, (pc, name) in enumerate(sites):
        label = literals[pc - (12 if not index else 28)]
        if index and ins[pc - 12] != "mov w1, #0x180":
            raise ValueError("Expected 0600 for " + label)
        branch = pc + (12 if not index else 8)
        compare, jump = ins[branch - 4], ins[branch]
        # CMN sets carry on wrap. HI also excludes the equality case.
        if (compare, jump.split()[0]) not in (
                ("cmn x0, #0xfff", "b.hs"), ("cmn x0, #0x1, lsl #12", "b.hi")):
            raise ValueError("Unexpected error boundary for " + label)
        cursor = int(jump.split()[1], 16)
        route = []
        for _ in range(48):
            op = ins[cursor]
            if cursor in calls:
                route.append(calls[cursor])
                if route[-1] == "dev_err_probe":
                    if ins[cursor - 4] not in ("mov w1, #-0x16", "mov w1, #-22"):
                        raise ValueError("Expected EINVAL")
                    break
            if op.startswith("b "):
                cursor = int(op.split()[1], 16)
                continue
            # The injected error pointer has a nonzero low word.
            if op.startswith(("cb", "tb", "b.")) and not op.startswith("cbz w21,"):
                raise ValueError(op)
            cursor += 4
        expected = ["_printk"] + (["debugfs_remove"] if index else [])
        expected += ["pmic_glink_unregister_client", "dev_err_probe"]
        if route != expected:
            raise ValueError((label, route))
        paths[label] = route
    if list(paths) != ["charger_ulog", "category", "level", "enable", "time_ms"]:
        raise ValueError(paths)
    return paths


def check(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        symtab = elf.get_section_by_name(".symtab")
        probe, = symtab.get_symbol_by_name("chg_ulog_probe")
        end = probe["st_value"] + probe["st_size"]
        code = elf.get_section_by_name(".text").data()
        tail = code[end:]
        functions = {s["st_value"]: s.name for s in symtab.iter_symbols()
                     if s["st_shndx"] == probe["st_shndx"] and s["st_info"]["type"] == "STT_FUNC"}
        calls, literals, refs = {}, {}, []
        for r in elf.get_section_by_name(".rela.text").iter_relocations():
            pc, kind = r["r_offset"], r["r_info_type"]
            sym = symtab.get_symbol(r["r_info_sym"])
            name, add = sym.name, r["r_addend"]
            if not name:
                section = elf.get_section(sym["st_shndx"])
                name = section.name
                if name == ".rodata.str1.1":
                    add = section.data()[add:].split(b"\0", 1)[0]
                    if pc < end:
                        literals[pc] = add.decode()
                elif name == ".text":
                    add = functions[add]
            if pc >= end:
                refs.append((pc - end, kind, name, add))
            elif kind == 283:
                calls[pc] = name
        print("probe bytes", probe["st_size"], "remaining text bytes", len(tail),
              "remaining text relocations", len(refs))
        return tail, refs, probe_paths(path, calls, literals)


if len(sys.argv) != 3:
    sys.exit("check-logger.py BOOT_MODULES CLIENTS")
stock, trial = [Path(arg) / NAME for arg in sys.argv[1:]]
with Path(__file__).with_name("vendor.tsv").open() as f:
    digest, = [r["sha256"] for r in csv.DictReader(f, delimiter="\t") if r["file"] == NAME]
a, b = inspect(stock, digest), inspect(trial)
if a[:2] != b[:2] or module_metadata(stock) != module_metadata(trial):
    sys.exit("Logger ABI mismatch")
left, right = check(stock), check(trial)
for label, ref, built in zip(("Text after probe", "Relative relocations after probe",
                              "Debugfs error boundaries, file modes and cleanup calls"), left, right):
    print(label, "match", ref == built)
print("Full executable match", a[2] == b[2])
sys.exit(int(left != right))
