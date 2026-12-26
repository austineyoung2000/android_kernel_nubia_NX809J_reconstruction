"""Compare vendor references' required CRCs with a real generated Module.symvers."""
import csv
import hashlib
from pathlib import Path
import re
import sys
from elftools.elf.elffile import ELFFile

def add(table, key, value):
    if table.setdefault(key, value) != value:
        raise ValueError(f"Conflicting version records for {key}")

refs, symvers, objects = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
versions = {}
for line in symvers.read_text().splitlines():
    crc,name,*_ = line.split()
    add(versions,name,int(crc,16))
for cmd in objects.rglob("*.cmd"):
    for name,value in re.findall(r"^#SYMVER (\w+) (0x\w+)",cmd.read_text(),re.M):
        add(versions,name,int(value,16))
problem = False
names = ("zte_ir","msm-mmrm","synx-driver","ipclite","msm_hw_fence")
if (objects / "rproc").is_dir():
    names += ("rproc_qcom_common",)
for name in names:
    path = refs / (name+".ko")
    if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[path.name]:
        sys.exit(f"Unexpected stock hash for {name}")
    with path.open("rb") as f:
        elf = ELFFile(f)
        table = elf.get_section_by_name("__versions").data()
        if elf["e_machine"] != "EM_AARCH64" or not elf.little_endian or not table or len(table)%64:
            sys.exit("Unexpected version format")
        needed = {}
        for off in range(0,len(table),64):
            symbol = table[off+8:off+64].split(b"\x00")[0].decode("ascii")
            add(needed,symbol,int.from_bytes(table[off:off+8],"little"))
    missing = sorted(needed.keys()-versions.keys())
    different = sorted(k for k in needed.keys() & versions.keys() if needed[k] != versions[k])
    print(name,len(needed.items() & versions.items()),"of",len(needed),
          "unresolved",missing,"mismatched",different)
    problem |= bool(missing or different)
sys.exit(int(problem))
