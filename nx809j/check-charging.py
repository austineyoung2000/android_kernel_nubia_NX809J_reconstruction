"""Check an isolated Coding-BR charging build. Fail on unresolved ABI differences."""
import csv
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect


def signatures(path, names):
    types, sections = {}, {}
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        for name in names:
            fn, = table.get_symbol_by_name(name)
            export, = table.get_symbol_by_name("__ksymtab_" + name)
            sections[name] = elf.get_section(export["st_shndx"]).name
            if fn["st_info"]["type"] != "STT_FUNC":
                continue
            offset = fn["st_value"]
            word = elf.get_section(fn["st_shndx"]).data()[offset-4:offset]
            if offset < 4 or len(word) != 4:
                raise ValueError(name)
            types[name] = word.hex()
    return types, sections


def properties(path, stock):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        attr, = table.get_symbol_by_name("zte_power_supply_attrs")
        data = elf.get_section(attr["st_shndx"]).data()
        stride = 88 if stock else 48
        if attr["st_size"] != 19 * stride:
            raise ValueError("Unexpected property table layout")
        relocs = {r["r_offset"]: r for r in elf.get_section_by_name(".rela.data").iter_relocations()}
        result = []
        for i in range(19):
            off = attr["st_value"] + i * stride
            if stock:
                name = data[off+8:off+40].split(b"\0")[0]
                result.append((i, name))
            else:
                r = relocs[off+16]  # device_attribute.attr.name
                sym = table.get_symbol(r["r_info_sym"])
                strings = elf.get_section(sym["st_shndx"]).data()
                start = sym["st_value"] + r["r_addend"]
                name = strings[start:].split(b"\0")[0]
                result.append((int.from_bytes(data[off+8:off+12], "little"), name.upper()))
        return result


def policy_data(path, stock):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        sym, = table.get_symbol_by_name("policy_psy_props" if stock else "policy_psy_properties")
        start = sym["st_value"]
        props = elf.get_section(sym["st_shndx"]).data()[start:start+sym["st_size"]]
    # These seven call sites pass a literal tick count in register 3.
    import re
    import subprocess
    lines = subprocess.check_output(["llvm-objdump", "-dr", "--no-show-raw-insn", str(path)],
                                    text=True).splitlines()
    delays = []
    for i, line in enumerate(lines):
        if match := re.match(r"^[0-9a-f]+ <(.+)>:$", line):
            fn = match[1]
        if "R_AARCH64_CALL26" in line and line.endswith("queue_delayed_work_on"):
            moves = re.findall(r"\bmov\s+[wx]3, #(0x[0-9a-f]+|[0-9]+)", "\n".join(lines[i-8:i]))
            if not moves:
                raise ValueError("Inspect delayed work argument in " + fn)
            delays.append((fn, int(moves[-1], 0)))
    return props, sorted(delays)


if len(sys.argv) != 3:
    sys.exit("check-charging.py BOOT_MODULES CHARGING_STAGE")
boot, stage = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as stream:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
failed = False
for name in ("zte_misc.ko", "zte_power_supply.ko", "zte_charger_policy.ko"):
    stock = inspect(boot / name, hashes[name])
    trial = inspect(stage / name)
    for label, a, b in zip(("imports", "exports"), stock, trial):
        print(name, label, "matching", len(a.items() & b.items()), "stock", len(a), "trial", len(b))
        print("missing", sorted(a.keys() - b.keys()), "extra", sorted(b.keys() - a.keys()),
              "changed", sorted(k for k in a.keys() & b.keys() if a[k] != b[k]))
        failed |= a != b
    for label, a, b in zip(("KCFI", "export sections"), signatures(boot / name, stock[1]),
                           signatures(stage / name, trial[1])):
        print(label, "matching", len(a.items() & b.items()), "stock", len(a), "trial", len(b))
        if label == "KCFI":
            print("different", sorted(k for k in a if a[k] != b.get(k)))
        failed |= a != b
    if name == "zte_power_supply.ko":
        a, b = properties(boot / name, True), properties(stage / name, False)
        print("Vendor property names and IDs matching", sum(x == y for x, y in zip(a, b)), "of 19")
        failed |= a != b
    if name == "zte_charger_policy.ko":
        a, b = policy_data(boot / name, True), policy_data(stage / name, False)
        print("Policy property order matches", a[0] == b[0])
        print("Work delays match", a[1] == b[1], "trial ticks", b[1])
        failed |= a != b or len(a[1]) != 7
raise SystemExit(int(failed))
