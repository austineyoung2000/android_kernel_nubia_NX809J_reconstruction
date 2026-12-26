"""Compare the July vendor files, pinned references and isolated build. No loading."""
import csv
import re
import sys
import subprocess
from pathlib import Path
from module_versions import add, inspect

if len(sys.argv) < 5:
    sys.exit("check-device.py DEVICE_DIR REFERENCE_DIR Module.symvers OBJECTS [EXTRA_SYMVERS ...]")
device, refs, symvers, obj = map(Path,sys.argv[1:5])
here = Path(__file__).parent
with (here/"vendor.tsv").open() as f:
    stock = {r["file"]:r["sha256"] for r in csv.DictReader(f,delimiter="\t")}
versions = {}
for table in [symvers, *map(Path,sys.argv[5:])]:
    for line in table.read_text().splitlines():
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
