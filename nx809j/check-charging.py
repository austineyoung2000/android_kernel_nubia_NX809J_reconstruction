"""Check an isolated Coding-BR charging build. Fail on unresolved ABI differences."""
import csv
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata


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


def misc_layout(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        section = elf.get_section_by_name("__param").data()
        params = {}
        for sym in table.iter_symbols():
            if sym["st_shndx"] == elf.get_section_index("__param") and sym.name.startswith("__param_"):
                if sym["st_size"] != 40:
                    raise ValueError("Unexpected kernel_param layout")
                off = sym["st_value"] + 24
                params[sym.name[8:]] = int.from_bytes(section[off:off+2], "little")
        nodes, = table.get_symbol_by_name("node_ops_list")
        if nodes["st_size"] != 36 * 40:
            raise ValueError("Unexpected node table size")
        relocs = {r["r_offset"]: r for r in elf.get_section_by_name(".rela.data").iter_relocations()}
        names = []
        for i in range(36):
            r = relocs[nodes["st_value"] + i * 40]
            sym = table.get_symbol(r["r_info_sym"])
            start = sym["st_value"] + r["r_addend"]
            names.append(elf.get_section(sym["st_shndx"]).data()[start:].split(b"\0")[0])
        return params, names


def callback_types(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        result = {}
        for sym in table.iter_symbols():
            if (sym["st_info"]["type"] != "STT_FUNC" or
                    not sym.name.startswith("charger_policy_") or
                    not sym.name.endswith(("_get", "_set"))):
                continue
            offset = sym["st_value"]
            if offset < 4:
                raise ValueError(sym.name)
            result[sym.name] = elf.get_section(sym["st_shndx"]).data()[offset-4:offset]
        return result


def properties(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        attr, = table.get_symbol_by_name("zte_power_supply_attrs")
        data = elf.get_section(attr["st_shndx"]).data()
        stride = 88
        if attr["st_size"] != 19 * stride:
            raise ValueError("Unexpected property table layout")
        relocs = {r["r_offset"]: r for r in elf.get_section_by_name(".rela.data").iter_relocations()}
        result = []
        for i in range(19):
            off = attr["st_value"] + i * stride
            name = data[off+8:off+40].split(b"\0")[0]
            r = relocs[off]
            sym = table.get_symbol(r["r_info_sym"])
            start = sym["st_value"] + r["r_addend"]
            prop = elf.get_section(sym["st_shndx"]).data()[start:].split(b"\0")[0]
            result.append((i, name, prop, data[off+80:off+84]))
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
    # LLVM can branch directly to a shared BL after loading a different delay.
    calls = {int(line.strip().split(":")[0], 16) for line in lines
             if "R_AARCH64_CALL26" in line and line.endswith("queue_delayed_work_on")}
    delays = []
    for i, line in enumerate(lines):
        if match := re.match(r"^[0-9a-f]+ <(.+)>:$", line):
            fn = match[1]
        jump = re.search(r"\bb\s+0x([0-9a-f]+) ", line)
        if ((jump and int(jump[1], 16) in calls) or
                ("R_AARCH64_CALL26" in line and line.endswith("queue_delayed_work_on"))):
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
# Same NX809J vendor_boot reference as check-glink.py, distinct from vendor.tsv.
hashes["qti_battery_charger.ko"] = "3d7b94c0de13511cf260290c1bb1fbf3e272e86aa5cf7f8a1718fa1f6b0e0bb2"
failed = False
providers = {}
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
    metadata = module_metadata(boot / name) == module_metadata(stage / name)
    print("Selected metadata matches", metadata)
    failed |= not metadata
    if name == "zte_misc.ko":
        a, b = misc_layout(boot / name), misc_layout(stage / name)
        print("Parameter modes matching", len(a[0].items() & b[0].items()), "of", len(a[0]))
        print("Callback node order matches", a[1] == b[1], "nodes", len(a[1]))
        failed |= a != b or len(a[0]) != 39
    if name == "zte_charger_policy.ko":
        a, b = callback_types(boot / name), callback_types(stage / name)
        print("Policy callback KCFI matching", len(a.items() & b.items()), "of", len(a))
        failed |= a != b or len(a) != 13
    else:
        providers.update(trial[1])
    if name == "zte_power_supply.ko":
        a, b = properties(boot / name), properties(stage / name)
        print("Vendor property names and IDs matching", sum(x == y for x, y in zip(a, b)), "of 19")
        failed |= a != b
    if name == "zte_charger_policy.ko":
        a, b = policy_data(boot / name, True), policy_data(stage / name, False)
        print("Policy property order matches", a[0] == b[0])
        print("Work delays match", a[1] == b[1], "trial ticks", b[1])
        failed |= a != b or len(a[1]) != 7
for name, count in (("zte_charger_policy.ko", 5), ("qti_battery_charger.ko", 3)):
    needed = inspect(boot / name, hashes[name])[0]
    shared = sorted(k for k in needed if k.startswith(("zte_power_supply_", "zte_devm_power_supply_", "zte_misc_")))
    if len(shared) != count:
        raise ValueError("Unexpected stock dependencies for " + name)
    print(name, "stock consumer versus staged providers")
    for k in shared:
        match = needed[k] == providers.get(k)
        print(k, f"stock 0x{needed[k]:08x}", "version matches", match)
        failed |= not match
raise SystemExit(int(failed))
