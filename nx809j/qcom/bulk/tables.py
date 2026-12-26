# SPDX-License-Identifier: GPL-2.0-only
"""Compare selected data tables, including relocated pin and mux names."""
from pathlib import Path
from fractions import Fraction
import hashlib
import re
import csv
import struct
import sys
from elftools.elf.elffile import ELFFile

here = Path(__file__).resolve().parent


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def tables(text):
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    parents = {}
    for block in re.findall(r'^enum\s*\{(.*?)\};', text, re.M | re.S):
        for idx, name in enumerate(block.split(',')):
            if name.strip():
                check(re.fullmatch(r'\w+', name.strip()), name)
                parents[name.strip()] = idx
    for name, block in re.findall(r'static const struct freq_tbl (\w+)\[\]\s*=\s*\{(.*?)\};', text, re.S):
        entries = []
        for args in re.findall(r'\bF\(([^)]*)\)', block):
            hz, src, div, m, n = map(str.strip, args.split(','))
            encoded = 2*Fraction(div)-1
            check(encoded.denominator == 1, args)
            entries.append(struct.pack('<QBBHH2xQ', int(hz), parents[src], int(encoded), int(m), int(n), 0))
        check(re.fullmatch(r'\s*\{\s*\}\s*,?\s*', re.sub(r'\bF\([^)]*\)\s*,', '', block)), name)
        yield name, "rate", entries+[bytes(24)]
    for name, block in re.findall(r'static int (\w+_mux_(?:sels|pre_divs))\[\]\s*=\s*\{(.*?)\};', text, re.S):
        yield name, "mux", [struct.pack('<i', int(v.strip(), 0)) for v in block.split(',') if v.strip()]
    for name, block in re.findall(r'static const char \*const (\w+_mux_parent_names)\[\]\s*=\s*\{(.*?)\};', text, re.S):
        yield name, "parent", re.findall(r'"([^"]+)"', block)
    for name, block in re.findall(r'static const struct pinctrl_pin_desc (\w+)\[\]\s*=\s*\{(.*?)\};', text, re.S):
        yield name, "pin", [(int(i), label) for i, label in re.findall(r'PINCTRL_PIN\((\d+),\s*"([^"]+)"\)', block)]


def compare(elf, module, entries):
    symbols = elf.get_section_by_name(".symtab")
    refs = {}
    for sec in elf.iter_sections():
        if sec["sh_type"] == "SHT_RELA":
            for r in sec.iter_relocations():
                if r["r_info_type"] == 257:  # R_AARCH64_ABS64
                    refs[sec["sh_info"], r["r_offset"]] = (symbols.get_symbol(r["r_info_sym"]), r["r_addend"])
    counts = dict.fromkeys(("rate","mux","parent","pin"), 0)
    for name, kind, expected in entries:
        matches = symbols.get_symbol_by_name(name)
        check(matches and len(matches) == 1, (module,name,"symbol"))
        sym = matches[0]
        idx, start = sym["st_shndx"], sym["st_value"]
        size = dict(rate=24,mux=4,parent=8,pin=24)[kind]
        check(expected and sym["st_size"] == len(expected)*size, (module,name,len(expected),sym["st_size"]))
        data = elf.get_section(idx).data()
        for j, item in enumerate(expected):
            off = start+j*size
            actual = data[off:off+size]
            if kind in ("parent","pin"):
                target, addend = refs[idx, off+(8 if kind == "pin" else 0)]
                value = elf.get_section(target["st_shndx"]).data()
                label = value[target["st_value"]+addend:].split(b"\0",1)[0].decode()
                actual = (int.from_bytes(actual[:4],"little"), label) if kind == "pin" else label
            check(item == actual, (module,name,j,item,actual))
        counts[kind] += len(expected)-int(kind == "rate")
    return counts


def main(platform, stock):
    with (here.parents[1]/"vendor.tsv").open() as f:
        hashes = {r["file"]:r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
    print("module tables rates selectors_and_dividers parent_names pins")
    total = [0]*5
    for line in (here/"sources.tsv").read_text().splitlines():
        group, module, src, digest = line.split()
        if group not in ("clock","pins"):
            continue
        raw = (platform/src).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == digest, src)
        entries = list(tables(raw.decode()))
        if not entries:
            continue
        path = stock/(module+".ko")
        check(hashlib.sha256(path.read_bytes()).hexdigest() == hashes[path.name], module)
        with path.open("rb") as f:
            counts = compare(ELFFile(f),module,entries)
        values = [len(entries), *counts.values()]
        print(module, *values)
        total = [a+b for a,b in zip(total,values)]
    check(total == [117, 389, 636, 634, 579], ("Unexpected table coverage", total))
    print("Total", *total)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
