"""Offline AArch64 WALT placement regression checks for the pinned toolchain."""
import csv
from pathlib import Path
import sys

from elftools.elf.elffile import ELFFile
from module_versions import inspect

TARGETS = ("pipeline_demand", "walt_find_new_ilb")


def functions(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_by_name(".text")
        reloc = elf.get_section_by_name(".rela.text")
        if not text or not reloc:
            raise ValueError(f"Missing code or relocations in {path}")
        symbols = elf.get_section(reloc["sh_link"])
        code = text.data()
        found = {}
        for symbol in symbols.iter_symbols():
            if symbol.name not in TARGETS or symbol["st_info"]["type"] != "STT_FUNC":
                continue
            if symbol.name in found or elf.get_section(symbol["st_shndx"]).name != ".text":
                raise ValueError(f"Ambiguous function in {path}")
            start = symbol["st_value"]
            end = start + symbol["st_size"]
            rows = []
            for entry in reloc.iter_relocations():
                if start <= entry["r_offset"] < end:
                    target = symbols.get_symbol(entry["r_info_sym"]).name
                    if not target:
                        raise ValueError(f"Unnamed placement relocation in {path}")
                    rows.append((entry["r_offset"] - start, entry["r_info_type"],
                                 target, entry["r_addend"]))
            if not rows or not start < end <= len(code):
                raise ValueError(f"Incomplete function in {path}")
            found[symbol.name] = (code[start:end], sorted(rows))
        return found


if len(sys.argv) != 3:
    sys.exit("check-placement.py REFERENCE_DIR PERF_BUILD")
reference, candidate = (Path(arg) / "sched-walt.ko" for arg in sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as stream:
    digest = next(row["sha256"] for row in csv.DictReader(stream, delimiter="\t")
                  if row["file"] == reference.name)
required, exports, _ = inspect(reference, digest)
built, actual, _ = inspect(candidate)
failed = exports != actual or any(required[k] != built[k] for k in required.keys() & built.keys())
print("Matching imports", len(required.items() & built.items()), "of", len(required))
print("Matching exports", len(exports.items() & actual.items()), "of", len(exports))
expected, results = functions(reference), functions(candidate)
for name in TARGETS:
    body, rows = expected[name]
    got, relocs = results.get(name, (b"", []))
    print(name, len(got), "bytes", len(relocs), "relocations",
          "code match", got == body, "relocations match", relocs == rows)
    failed |= got != body or relocs != rows
sys.exit(int(failed))
