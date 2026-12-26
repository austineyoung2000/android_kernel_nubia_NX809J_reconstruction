"""Read module versions offline without loading kernel code."""
import hashlib
import sys
from elftools.elf.elffile import ELFFile

def inspect(path, digest=None):
    if digest and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        sys.exit(f"Unexpected SHA-256 for {path}")
    with path.open("rb") as f:
        elf = ELFFile(f)
        if elf["e_machine"] != "EM_AARCH64" or not elf.little_endian:
            raise ValueError(path)
        data = elf.get_section_by_name("__versions").data()
        if not data or len(data) % 64:
            raise ValueError(path)
        required = {data[i+8:i+64].split(b"\0")[0].decode(): int.from_bytes(data[i:i+8],"little")
                    for i in range(0,len(data),64)}
        ext = elf.get_section_by_name("__version_ext_names")
        if ext:
            names = ext.data().rstrip(b"\0").decode().split("\0")
            crcs = elf.get_section_by_name("__version_ext_crcs").data()
            if len(crcs) != 4*len(names):
                raise ValueError(path)
            for i,name in enumerate(names):
                add(required,name,int.from_bytes(crcs[4*i:4*i+4],"little"))
        exports = {}
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            if sym.name.startswith("__crc_"):
                off = sym["st_value"]
                raw = elf.get_section(sym["st_shndx"]).data()
                add(exports,sym.name[6:],int.from_bytes(raw[off:off+4],"little"))
        code = {s.name:hashlib.sha256(s.data()).digest() for s in elf.iter_sections()
                if s["sh_flags"] & 4 and s["sh_size"]}
        return required,exports,code

def add(table,key,value):
    if table.setdefault(key,value) != value:
        raise ValueError("Conflicting versions for "+key)


def module_metadata(path):
    with path.open("rb") as f:
        entries = ELFFile(f).get_section_by_name(".modinfo").data().split(b"\0")
    result = {}
    for field in ("alias", "parm", "parmtype", "firmware", "depends"):
        values = [e.split(b"=", 1)[1].decode() for e in entries if e.startswith((field+"=").encode())]
        if field == "depends":
            if len(values) != 1:
                raise ValueError("Expected one dependency list")
            values = values[0].split(",")
        result[field] = sorted(values)
    return result
