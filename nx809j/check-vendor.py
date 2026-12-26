"""Compare object imports/exports with verified stock .ko files, without loading them."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import re
from elftools.elf.elffile import ELFFile

def symbols(path, prefix):
    table = subprocess.check_output(["llvm-nm", "--format=posix", str(path)], text=True)
    entries = [line.split()[:2] for line in table.splitlines() if line.strip()]
    imports = {n for n,t in entries if t=="U" and n!="__this_module"}
    exports = {n[len(prefix):] for n,t in entries if n.startswith(prefix)}
    if not imports or not exports:
        raise ValueError(f"Missing symbol data in {path}")
    return imports,exports

reference, objects = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]:r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
mismatch=False
versions = {}
for command in objects.rglob('*.cmd'):
    for key, value in re.findall(r'^#SYMVER (\w+) (0x\w+)',command.read_text(),re.M):
        if versions.setdefault(key,int(value,16)) != int(value,16):
            sys.exit("Conflicting symbol versions for "+key)
names = ("msm-mmrm","ipclite","synx-driver","msm_hw_fence")
if (objects / "rproc").is_dir():
    names += ("rproc_qcom_common",)
for name in names:
    stock = reference / (name+".ko")
    if hashlib.sha256(stock.read_bytes()).hexdigest() != hashes[stock.name]:
        sys.exit(f"Unexpected stock hash for {name}")
    expected = symbols(stock,"__ksymtab_")
    folder = objects / "rproc" if name == "rproc_qcom_common" else objects
    built = symbols(folder / (name+".o"),"__export_symbol_")
    for group,a,b in zip(("imports","exports"),expected,built):
        print(name,group,len(a & b),"of",len(a),"missing",sorted(a-b),"added",sorted(b-a))
        mismatch |= a != b
    with stock.open('rb') as f:
        elf = ELFFile(f)
        crc = {}
        for sym in elf.get_section_by_name('.symtab').iter_symbols():
            if sym.name.startswith('__crc_'):
                offset = sym['st_value']
                data = elf.get_section(sym['st_shndx']).data()
                crc[sym.name[6:]] = int.from_bytes(data[offset:offset+4], 'little')
        if set(crc) != expected[1]:
            sys.exit("Unexpected reference version records for "+name)
        different = sorted(k for k,v in crc.items() if versions.get(k) != v)
        print(name, "export CRCs", len(crc)-len(different), "of",len(crc),"different",different)
        mismatch |= bool(different)
sys.exit(int(mismatch))
