"""Offline regression checks for staged transport drivers. Does not certify the full ABI."""
import argparse
import csv
from pathlib import Path
from elftools.elf.elffile import ELFFile
from module_versions import inspect


def require(condition, message):
    if not condition:
        raise ValueError(message)


def field(elf, name, offset, size):
    symbols = elf.get_section_by_name(".symtab").get_symbol_by_name(name)
    require(symbols and len(symbols) == 1, name)
    sym = symbols[0]
    section = elf.get_section(sym["st_shndx"])
    pos = sym["st_value"] + offset
    require(pos >= 0 and offset + size <= sym["st_size"], name)
    value = section.data()[pos:pos + size]
    require(len(value) == size, name)
    return int.from_bytes(value, "little")


def check(name):
    stock, candidate = args.references / name, args.transport / name
    expected, exports, _ = inspect(stock, hashes[name])
    actual, built, _ = inspect(candidate)
    require(exports == built, name + " exports")
    require(all(expected[k] == actual[k] for k in expected.keys() & actual.keys()), name)
    with stock.open("rb") as a, candidate.open("rb") as b:
        pair = (ELFFile(a), ELFFile(b))
        if name == "pinctrl-msm.ko":
            for elf in pair:
                require(field(elf, "__param_gpio_debug_mask", 24, 2) == 0o664, "GPIO permissions")
                require(field(elf, "gpio_debug_mask", 0, 4) == 0, "GPIO startup")
            for symbol in ("vendor_print_gpio_buffer", "vendor_free_gpio_buffer",
                           "zte_pm_vendor_before_powercollapse"):
                # KCFI type word immediately before each function in this ARM64 build.
                original, result = (field(e, symbol, -4, 4) for e in pair)
                require(original and original == result, symbol)
            require({"tracepoint_probe_unregister", "__tracepoint_suspend_resume",
                     "debugfs_remove", "synchronize_srcu"} <= actual.keys(), "GPIO lifecycle")
            require(len(expected.keys() - actual.keys()) <= 7, "GPIO imports")
        elif name == "dwc3-msm.ko":
            for elf in pair:
                require(field(elf, "dev_attr_set_usb_online", 8, 2) == 0o200, "USB permissions")
                data = elf.get_section_by_name(".rodata.str1.1").data()
                for token in (b"USB_STATE=ONLINE\0", b"USB_STATE=OFFLINE\0"):
                    require(token in data, "USB event")
            require(actual.keys() == expected.keys() | {"device_remove_file", "class_destroy"},
                    "USB dependencies")
        else:
            require("regmap_write" in expected and "regmap_write" not in actual,
                    "Expected read-only debug data in normal build")
            require(not pair[1].get_section_by_name(".symtab").get_symbol_by_name(
                "regmap_data_write_file"), "Unexpected register write handler")
    print(name, "shared imports", len(actual.keys() & expected.keys()), "of", len(expected),
          "exports", len(exports), "targeted checks passed")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("references", type=Path)
parser.add_argument("transport", type=Path)
args = parser.parse_args()
with Path(__file__).with_name("vendor.tsv").open() as stream:
    hashes = {row["file"]: row["sha256"] for row in csv.DictReader(stream, delimiter="\t")}
for filename in ("pinctrl-msm.ko", "dwc3-msm.ko", "qti-regmap-debugfs.ko"):
    check(filename)
