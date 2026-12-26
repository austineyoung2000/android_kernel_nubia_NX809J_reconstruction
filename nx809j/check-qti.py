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
        result["battery_chg_match_table"] = data("battery_chg_match_table", 400)
        for worker in ("battery_chg_update_prop_work", "battery_chg_report_fast_capacity_work"):
            section, offset, _ = symbol(worker)
            if offset < 4:
                raise ValueError(worker)
            result[worker] = elf.get_section(section).data()[offset-4:offset]

        # Decode the class group actually registered, ignoring unreferenced symbols.
        names = {(s["st_shndx"], s["st_value"]): s.name for s in table.iter_symbols()
                 if s.name.startswith("class_attr_")}
        slots = pointers("battery_class_attrs")
        if sorted(slots) != list(range(0, symbol("battery_class_attrs")[2] - 8, 8)):
            raise ValueError("unexpected class group")
        attrs = {}
        for i in sorted(slots):
            name = names[slots[i]]
            raw = data(name, symbol(name)[2])[:32]
            fields = pointers(name)
            section, offset = fields.pop(0)
            label = elf.get_section(section).data()[offset:].split(b"\0", 1)[0].decode()
            if name != "class_attr_" + label or label in attrs:
                raise ValueError(name)
            modes = int.from_bytes(raw[8:10], "little")
            callbacks = {}
            for field, (section, offset) in fields.items():
                if field not in (16, 24) or offset < 4:
                    raise ValueError(name)
                callbacks[field] = elf.get_section(section).data()[offset-4:offset]
            attrs[label] = modes, callbacks
    return result, attrs


def check_routes(stock, trial):
    # The pinned stock compiler packs the property ID in the upper half
    # of the 64-bit immediate stored across battery_id and property_id.
    import re
    import struct
    import subprocess

    asm = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", str(stock)],
                                  text=True)
    functions = {}
    for block in asm.split("\n\n"):
        if match := re.search(r"^[0-9a-f]+ <(\w+)>:", block, re.M):
            functions[match[1]] = block
    checked = 0
    with trial.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        for sym in table.iter_symbols():
            if not sym.name.startswith("class_attr_") or sym["st_size"] != 40:
                continue
            name = sym.name[len("class_attr_"):]
            section = elf.get_section(sym["st_shndx"]).data()
            start = sym["st_value"]
            mode = int.from_bytes(section[start+8:start+10], "little")
            supply, prop = struct.unpack_from("<iI", section, start + 32)
            if supply == -1:
                if (name, prop) not in (("resistance_id", 0), ("adsp_debug", 256)):
                    raise ValueError(name)
                continue
            for op, access in (("show", 0o444), ("store", 0o200)):
                if not mode & access:
                    continue
                code = functions[name + "_" + op]
                # Stock battery_class sits eight bytes into the driver state.
                base = {0: 0x17c, 2: 0x1dc}[supply] + (4 if op == "store" else 0)
                expected = prop << 32
                if not (re.search(rf"\bmov\s+x\d+, #0x{expected:x}\b", code) and
                        re.search(rf"\bldr\s+w\d+, \[x\d+, #0x{base:x}\]", code) and
                        "<battery_chg_write>" in code):
                    raise ValueError("Inspect firmware property route " + name + "_" + op)
                checked += 1
    print("Stock property ID and opcode offset patterns matched", checked)
    return checked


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
(a, attrs), (b, trial_attrs) = layout(stock), layout(trial)
different = [k for k in attrs if k in trial_attrs and attrs[k] != trial_attrs[k]]
print("Class names, modes and callback types matching",
      len(attrs.keys() & trial_attrs.keys()) - len(different), "stock", len(attrs), "trial", len(trial_attrs))
print("Missing class entries", sorted(attrs.keys() - trial_attrs.keys()))
print("Extra class entries", sorted(trial_attrs.keys() - attrs.keys()), "different", different)
print("Relative class order matches", [k for k in attrs if k in trial_attrs] == list(trial_attrs))
failed |= list(attrs.items()) != list(trial_attrs.items())
for key in a:
    print(key, "matches", a[key] == b[key])
failed |= check_routes(stock, trial) != 40
sys.exit(int(failed or not metadata or a != b))
