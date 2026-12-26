"""Compare seven offline ARM64 PMIC and restart builds to pinned vendor_boot."""
import csv
from pathlib import Path
import sys

from elftools.elf.elffile import ELFFile
from module_versions import add, inspect, module_metadata
from rproc_compare import by_object, snapshot

MODULES = ("qcom-i2c-pmic", "qcom-spmi-pmic", "nvmem_qcom-spmi-sdam",
           "qcom-pmic-ecid", "reboot-mode", "qcom-pon", "qcom-reboot-reason")


def lifecycle(path):
    refs = {}
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        for section in (".rela.init.text", ".rela.exit.text"):
            rel = elf.get_section_by_name(section)
            if rel is None:
                continue
            table = elf.get_section(rel["sh_link"])
            for r in rel.iter_relocations():
                sym = table.get_symbol(r["r_info_sym"])
                key = sym.name or elf.get_section(sym["st_shndx"]).name
                offset = r["r_addend"]
                if key in (".data", ".rodata", ".bss", ".text"):
                    for obj in table.iter_symbols():
                        if (obj["st_shndx"] == sym["st_shndx"] and
                                obj["st_value"] <= offset < obj["st_value"] + obj["st_size"]):
                            key, offset = obj.name, offset - obj["st_value"]
                            break
                refs[section, r["r_offset"]] = r["r_info_type"], key, offset
    return refs


def main(boot, stage, kernel, transport):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {}
    for table in (kernel, transport/"Module.symvers", stage/"Module.symvers"):
        for line in table.read_text().splitlines():
            crc, name, *_ = line.split()
            add(versions, name, int(crc, 16))
    for module in MODULES:
        name = module + ".ko"
        stock, trial = boot/name, stage/name
        a = inspect(stock, hashes[name])
        b = inspect(trial)
        if a != b or not (b[0].items() | b[1].items()) <= versions.items():
            sys.exit(name + " symbol version or executable section mismatch")
        if module_metadata(stock) != module_metadata(trial):
            sys.exit(name + " module metadata mismatch")
        if lifecycle(stock) != lifecycle(trial):
            sys.exit(name + " init or exit relocation mismatch")
        # ECID data objects are emitted in a different order. For the other
        # drivers keep section offsets, including the I2C local rate limiter.
        compare = by_object if module == "qcom-pmic-ecid" else snapshot
        x, y = compare(stock), compare(trial)
        if x != y:
            sys.exit(name + " data, relocation or resolved code mismatch")
        print(name, "matching imports", len(a[0]), "exports", len(a[1]),
              "executable sections", len(a[2]), "resolved .text functions", len(x[2]),
              "data relocations", len(x[1]), "selected metadata matches")
        if module == "qcom-reboot-reason":
            data, refs, _ = by_object(trial)
            key = ".data", "reasons"
            for i in range(0, len(data[key])-16, 16):
                print(refs[key, i][2].decode(), hex(data[key][i+8]))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("check-pmic.py BOOT STAGE KERNEL_SYMVERS TRANSPORT")
    main(*map(Path, sys.argv[1:]))
