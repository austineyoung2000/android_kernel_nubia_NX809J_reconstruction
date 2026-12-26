"""Compare the July vendor files, pinned references and isolated build. No loading."""
import csv
import hashlib
import re
import sys
import subprocess
from pathlib import Path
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

if len(sys.argv) != 5:
    sys.exit("check-device.py DEVICE_DIR REFERENCE_DIR Module.symvers OBJECTS")
device, refs, symvers, obj = map(Path,sys.argv[1:])
here = Path(__file__).parent
with (here/"vendor.tsv").open() as f:
    stock = {r["file"]:r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
versions = {}
for line in symvers.read_text().splitlines():
    crc,name,*_ = line.split()
    add(versions,name,int(crc,16))
for cmd in obj.rglob("*.cmd"):
    for name,value in re.findall(r"^#SYMVER (\w+) (0x\w+)",cmd.read_text(),re.M):
        add(versions,name,int(value,16))
failed = False
for line in (here/"20260709.sha256").read_text().splitlines():
    digest,name = line.split()
    live = inspect(device/name,digest)
    old = inspect(refs/name,stock[name])
    req,exp,code = live
    common = req.keys() & versions.keys()
    bad = sorted(k for k in common if req[k] != versions[k])
    print(name,"required",len(req),"exports",len(exp),"same exports",exp==old[1],
          "same executable bytes",code==old[2],"resolved",len(common),"CRC conflicts",bad)
    if req != old[0]:
        print("  device only",sorted(req.keys()-old[0].keys()),"reference only",sorted(old[0].keys()-req.keys()),
              "changed CRCs",sorted(k for k in req.keys() & old[0].keys() if req[k]!=old[0][k]))
    if name == "synx-driver.ko":
        symbols = subprocess.check_output(["llvm-nm","--format=posix",str(obj/"synx-driver.o")],text=True)
        entries = [line.split()[:2] for line in symbols.splitlines() if line.strip()]
        imports = {n for n,t in entries if t=="U" and n!="__this_module"}
        exports = {n.removeprefix("__export_symbol_") for n,t in entries if n.startswith("__export_symbol_")}
        exact = (imports == req.keys()-{"module_layout"} and exports == exp.keys()
                 and all(versions.get(k)==v for k,v in exp.items()))
        print("  Synx object names and export versions", "PASS" if exact else "FAIL")
        failed |= not exact or live[:2] != old[:2] or len(common)!=len(req) or bool(bad)
    if name == "repeater-qti-pmic-eusb2.ko":
        failed |= live[:2] != inspect(obj/"usb"/name)[:2]
        core = "repeater.ko"
        failed |= inspect(refs/core,stock[core])[:2] != inspect(obj/"usb"/core)[:2]
        print("  USB pair version check", "FAIL" if failed else "PASS")
sys.exit(int(failed))
