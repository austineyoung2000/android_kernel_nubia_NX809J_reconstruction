"""Compare GLINK clients offline with the extracted NX809J vendor_boot set."""
import argparse
import csv
from pathlib import Path
from elftools.elf.elffile import ELFFile
from module_versions import inspect, module_metadata

PROVIDER = "qti_pmic_glink.ko"
ALTMODE = "altmode-glink.ko"
LOGGER = "charger-ulog-glink.ko"
CHARGER = "qti_battery_charger.ko"
NAMES = (PROVIDER, ALTMODE, "ucsi_qti_glink.ko", "qti-glink-adc.ko",
         "pmic-glink-debug.ko", "qti_battery_debug.ko", LOGGER, CHARGER)


def relocations(path):
    """Resolve reordered string literals but keep all other addends and types."""
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name(".rela.text")
        symbols = list(elf.get_section(section["sh_link"]).iter_symbols())
        result = []
        for r in section.iter_relocations():
            sym = symbols[r["r_info_sym"]]
            target, add = sym.name, r["r_addend"]
            if not target:
                dest = elf.get_section(sym["st_shndx"])
                target = dest.name
                if target == ".rodata.str1.1":
                    data = dest.data()
                    if not 0 <= add < len(data):
                        raise ValueError("Invalid literal offset")
                    add = data[add:data.index(b"\0", add)]
            result.append((r["r_offset"], r["r_info_type"], target, add))
        return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("boot", type=Path)
parser.add_argument("transport", type=Path)
parser.add_argument("clients", type=Path)
parser.add_argument("--strict", action="store_true", help="Fail on every observed difference")
args = parser.parse_args()
with Path(__file__).with_name("vendor.tsv").open() as stream:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
# This phone's battery driver differs from the repository inventory.
hashes[CHARGER] = "3d7b94c0de13511cf260290c1bb1fbf3e272e86aa5cf7f8a1718fa1f6b0e0bb2"
failed = False
for name in NAMES:
    ref = args.boot / name
    path = (args.transport if name in (PROVIDER, ALTMODE) else args.clients) / name
    req, exp, code = inspect(ref, hashes[name])
    actual, built, executable = inspect(path)
    if name == PROVIDER:
        api = exp
        if len(api) != 3 or api != built:
            raise ValueError("PMIC provider API mismatch")
    elif not (api.items() <= req.items() and api.items() <= actual.items()):
        raise ValueError("PMIC client API mismatch in " + name)
    reference, candidate = relocations(ref), relocations(path)
    metadata = module_metadata(ref) == module_metadata(path)
    print(name, "imports", len(req.items() & actual.items()), "of", len(req),
          "exports", len(exp.items() & built.items()), "of", len(exp),
          "metadata", metadata, "executable", executable == code,
          "text relocations", len(candidate), "match", candidate == reference)
    if req != actual or exp != built or not metadata:
        for field, a, b in (("imports", req, actual), ("exports", exp, built)):
            if a != b:
                print(field, "missing", sorted(a.keys() - b.keys()), "extra",
                      sorted(b.keys() - a.keys()), "changed",
                      sorted(k for k in a.keys() & b.keys() if a[k] != b[k]))
        failed = True
    if executable != code or candidate != reference:
        failed |= args.strict or name not in (CHARGER, LOGGER)
print("Three PMIC API versions verified for seven clients")
raise SystemExit(int(failed))
