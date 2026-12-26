"""Compare ARM64 callback type identifiers and imported symbol names, offline."""
import hashlib
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile

reference = "b7a70d47bbdad67e184f968808b2c448172fc1ff16bb22e80b9beaa08d9641a1"
callbacks = {"init_module", "cleanup_module"} | {
    "zte_ir_" + name for name in ("write","ioctl","open","release","probe","remove")
}

def read(path):
    with open(path, "rb") as f:
        elf = ELFFile(f)
        if elf["e_machine"] != "EM_AARCH64" or elf["e_type"] != "ET_REL" or not elf.little_endian:
            raise ValueError("Expected little-endian ARM64 relocatable ELF")
        types, imports = {}, set()
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            if sym.name and sym["st_shndx"] == "SHN_UNDEF" and sym.name != "__this_module":
                imports.add(sym.name)
            if sym.name in callbacks and sym["st_info"]["type"] == "STT_FUNC":
                section = elf.get_section(sym["st_shndx"])
                off = sym["st_value"] - section["sh_addr"]
                if off < 4 or off > section.data_size or sym.name in types:
                    raise ValueError(sym.name)
                types[sym.name] = int.from_bytes(section.data()[off-4:off], "little")
        return types, imports

ref, obj = sys.argv[1:]
if hashlib.sha256(Path(ref).read_bytes()).hexdigest() != reference:
    sys.exit("Unknown reference. Re-evaluate the firmware target first.")
expected, names = read(ref)
actual, used = read(obj)
for name in sorted(callbacks):
    print(name, hex(expected.get(name,0)), hex(actual.get(name,0)))
print("Imports", len(names), "missing", sorted(names-used), "extra", sorted(used-names))
if set(expected) != callbacks or not all(expected.values()) or actual != expected or used != names:
    sys.exit("Interface mismatch")
print("PASS for these interfaces only. CRCs, full ABI and hardware behavior are unverified.")
