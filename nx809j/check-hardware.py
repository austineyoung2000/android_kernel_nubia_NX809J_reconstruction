"""Offline NX809J hardware version and charger query comparison."""
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata

MODULE = "nubia_hw_version.ko"
CHARGER = "qti_battery_charger.ko"


def references(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        symbols = list(elf.get_section_by_name(".symtab").iter_symbols())
        objects = {}
        tables = {}
        for sym in symbols:
            if sym["st_info"]["type"] != "STT_OBJECT" or not sym["st_size"]:
                continue
            sec, start, size = sym["st_shndx"], sym["st_value"], sym["st_size"]
            objects.setdefault(sec, []).append((start, start + size, sym.name))
            if sym.name in ("hw_pcb_gpio_map", "hw_rf_band_gpio_map", "of_match"):
                tables[sym.name] = elf.get_section(sec).data()[start:start+size]
        if len(tables) != 3:
            raise ValueError("Missing hardware table")

        def resolve(r):
            sym = symbols[r["r_info_sym"]]
            add = r["r_addend"]
            if sym.name:
                return sym.name, add
            sec = sym["st_shndx"]
            section = elf.get_section(sec)
            if section.name == ".rodata.str1.1":
                data = section.data()
                return "literal", data[add:data.index(b"\0", add)]
            for start, end, name in objects.get(sec, []):
                if start <= add < end:
                    return name, add - start
            return section.name, add

        ro = elf.get_section_by_name(".rodata").data()
        pointers = {r["r_offset"]: (r["r_info_type"], resolve(r))
                    for r in elf.get_section_by_name(".rela.rodata").iter_relocations()}
        refs = {}
        for section in (".text", ".init.text", ".exit.text"):
            for r in elf.get_section_by_name(".rela" + section).iter_relocations():
                off = r["r_offset"]
                target = resolve(r)
                # Clang may emit anonymous lookup arrays. Compare their contents
                # and any pointer targets rather than their position in .rodata.
                if target[0] in (".rodata", "charge_version", "hml_config_version"):
                    pos = r["r_addend"]
                    if symbols[r["r_info_sym"]].name:
                        pos += symbols[r["r_info_sym"]]["st_value"]
                    length = 12 if section == ".text" and off in (0xd28, 0xd2c, 0xdc4, 0xdc8) else 24
                    if pos < 0 or pos + length > len(ro):
                        raise ValueError("Truncated lookup array")
                    target = (ro[pos:pos+length], tuple(pointers.get(i) for i in range(pos, pos+length, 8)))
                refs[(section, off)] = (r["r_info_type"], target)
        return tables, refs


if len(sys.argv) != 3:
    sys.exit("check-hardware.py BOOT_MODULES HARDWARE_STAGE")
boot, stage = map(Path, sys.argv[1:])
digest = {n: h for h, n in (line.split() for line in
          Path(__file__).with_name("20260709.sha256").read_text().splitlines())}
ref, trial = boot / MODULE, stage / MODULE
stock = inspect(ref, digest[MODULE])
built = inspect(trial)
charger = inspect(boot / CHARGER, "3d7b94c0de13511cf260290c1bb1fbf3e272e86aa5cf7f8a1718fa1f6b0e0bb2")[0]
failed = False
for label, a, b in zip(("imports", "exports", "executable section hashes"), stock, built):
    print(label, "matching", len(a.items() & b.items()), "stock", len(a), "trial", len(b))
    failed |= a != b
for field in ("charger_80W", "charger_100W"):
    match = charger[field] == built[1].get(field)
    print(field, "stock QTI import version matches", match)
    failed |= not match
metadata = module_metadata(ref) == module_metadata(trial)
print("Selected metadata matches", metadata)
failed |= not metadata
(a, x), (b, y) = map(references, (ref, trial))
for name in sorted(a):
    print(name, "bytes match", a[name] == b[name])
print("Normalized executable relocations matching", len(x.items() & y.items()), "stock", len(x), "trial", len(y))
if x != y:
    print("Different relocation sites", sorted(k for k in x.keys() | y.keys() if x.get(k) != y.get(k)))
raise SystemExit(int(failed or a != b or x != y))
