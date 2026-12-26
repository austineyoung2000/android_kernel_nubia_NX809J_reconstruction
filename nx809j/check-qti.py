"""Compare the staged QTI charger against the pinned NX809J vendor_boot ELF."""
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata


def layout(path):
    result = {}
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")

        def symbol(name):
            sym, = table.get_symbol_by_name(name)
            return sym["st_shndx"], sym["st_value"], sym["st_size"]

        def data(name, size):
            section, offset, length = symbol(name)
            if length != size:
                raise ValueError(name)
            return elf.get_section(section).data()[offset:offset+size]

        def pointers(name):
            section, offset, length = symbol(name)
            relocs = elf.get_section_by_name(".rela" + elf.get_section(section).name)
            targets = {}
            for r in relocs.iter_relocations():
                field = r["r_offset"] - offset
                if 0 <= field < length:
                    sym = table.get_symbol(r["r_info_sym"])
                    targets[field] = sym["st_shndx"], sym["st_value"] + r["r_addend"]
            return targets

        def record(name, size, fields):
            raw = data(name, size)
            targets = pointers(name)
            section, offset = targets.pop(0)
            label = elf.get_section(section).data()[offset:].split(b"\0", 1)[0]
            if targets != {k: symbol(v)[:2] for k, v in fields.items()}:
                raise ValueError("Unexpected wiring in " + name)
            result[name] = label, raw
            for fn in fields.values():
                section, offset, length = symbol(fn)
                if fn.endswith("_props"):
                    result[fn] = data(fn, 8)
                else:
                    if offset < 4:
                        raise ValueError(fn)
                    result[fn] = elf.get_section(section).data()[offset-4:offset]

        for short, kind in (("batt", "battery"), ("usb", "usb")):
            prefix = "zte_" + kind
            record("zte_" + short + "_psy_desc", 96, {
                32: prefix + "_props", 48: prefix + "_psy_get_prop",
                56: prefix + "_psy_set_prop", 64: prefix + "_psy_prop_is_writeable"})
        record("screen_on_node", 40, {8: "battery_chg_set_screen_on", 16: "battery_chg_get_screen_on"})
        record("oem_charger_type_node", 40, {16: "battery_chg_get_oem_charger_type"})
        for watts, count in ((100, 40), (80, 20)):
            name = f"array_{watts}w"
            result[name] = data(name, count * 4)
    return result


if len(sys.argv) != 3:
    sys.exit("check-qti.py BOOT_MODULES QTI_STAGE")
stock, trial = [Path(d) / "qti_battery_charger.ko" for d in sys.argv[1:]]
ref = inspect(stock, "3d7b94c0de13511cf260290c1bb1fbf3e272e86aa5cf7f8a1718fa1f6b0e0bb2")
built = inspect(trial)
failed = False
for label, a, b in zip(("imports", "exports"), ref, built):
    print(label, "matching", len(a.items() & b.items()), "stock", len(a), "trial", len(b))
    print("missing", sorted(a.keys() - b.keys()), "extra", sorted(b.keys() - a.keys()),
          "changed", sorted(k for k in a.keys() & b.keys() if a[k] != b[k]))
    failed |= a != b
metadata = module_metadata(stock) == module_metadata(trial)
print("Selected metadata matches", metadata)
a, b = layout(stock), layout(trial)
for key in a:
    print(key, "matches", a[key] == b[key])
sys.exit(int(failed or not metadata or a != b))
