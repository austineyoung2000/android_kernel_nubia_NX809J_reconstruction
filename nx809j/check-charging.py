"""Check an isolated Coding-BR charging build. Fail on unresolved ABI differences."""
import csv
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from module_versions import inspect


def status_signature(path):
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        table = elf.get_section_by_name(".symtab")
        name = "charger_policy_get_status"
        fn, = table.get_symbol_by_name(name)
        export, = table.get_symbol_by_name("__ksymtab_" + name)
        offset = fn["st_value"]
        if offset < 4:
            raise ValueError(name)
        word = elf.get_section(fn["st_shndx"]).data()[offset-4:offset]
        return elf.get_section(export["st_shndx"]).name, word.hex()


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
    if name == "zte_charger_policy.ko":
        match = status_signature(boot / name) == status_signature(stage / name)
        print("Status export section and KCFI match", match)
        failed |= not match
raise SystemExit(int(failed))
