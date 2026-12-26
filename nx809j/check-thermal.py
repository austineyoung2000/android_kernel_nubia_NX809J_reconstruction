"""Offline verification for the three pinned BCL and TSENS trials."""
import csv
from pathlib import Path
import sys
from module_versions import add, inspect, module_metadata
from q6_compare import branch
from rproc_compare import by_object


def check_ibat(a, b):
    """Translate only the two known compiler forms of the signed byte cap."""
    if a == b:
        return
    def mapped(pc):
        return pc - 4 * ((pc >= 113*4) + (pc >= 127*4))

    if len(a) != 198 or len(b) != 196:
        raise ValueError("Unexpected bcl_set_ibat layout")
    for start, limit in [(109, 14), (123, 16)]:
        dst = mapped(start*4)//4
        # Stock compares (limit << 24) + 1 with the byte shifted into bits 31:24.
        # Trial sign-extends the byte and compares it with limit + 1.
        old = [0x52800029, 0x72a00009 | (limit << 13), 0x6b17613f]
        new = [0x13001ee9, 0x7100013f | ((limit+1) << 10)]
        if a[start:start+3] != [(w, None) for w in old] or b[dst:dst+2] != [(w, None) for w in new]:
            raise ValueError("Unexpected current limit comparison")
        op, target = branch((start+3)*4, a[start+3][0])
        if (op != 0x5400000d or branch((dst+2)*4, b[dst+2][0]) != (0x5400000a, mapped(target))
                or a[start+3][1] or b[dst+2][1]):
            raise ValueError("Unexpected current limit branch")
        for raw in range(256):
            signed = raw if raw < 128 else raw - 256
            if (((limit << 24) + 1) <= (signed << 24)) != (signed >= limit + 1):
                raise ValueError("Signed current limit mismatch")
    for i, (w, ref) in enumerate(a):
        if 109 <= i <= 112 or 123 <= i <= 126:
            continue
        pc = mapped(i*4)
        other, other_ref = b[pc//4]
        op, dest = branch(i*4, w)
        if ref != other_ref or branch(pc, other) != (op, None if dest is None else mapped(dest)):
            raise ValueError(f"Unexpected bcl_set_ibat change at {i*4:#x}")


if len(sys.argv) != 5:
    sys.exit("check-thermal.py BOOT STAGE KERNEL_SYMVERS OBJECTS")
boot, stage, kernel, objects = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
versions = {}
for table in (kernel, objects/"providers/Module.symvers"):
    for line in table.read_text().splitlines():
        value, name, *_ = line.split()
        add(versions, name, int(value, 16))
different = False
for name in ("bcl_soc.ko", "bcl_pmic5.ko", "qcom_tsens.ko"):
    stock, trial = boot/name, stage/name
    a, b = inspect(stock, hashes[name]), inspect(trial)
    if a[:2] != b[:2] or not b[0].items() <= versions.items():
        raise ValueError("Symbol version mismatch in " + name)
    if module_metadata(stock) != module_metadata(trial):
        raise ValueError("Metadata mismatch in " + name)
    left, right = by_object(stock), by_object(trial)
    if left[:2] != right[:2]:
        raise ValueError("Named data or relocation mismatch in " + name)
    changes = sorted(k for k in left[2].keys() | right[2].keys()
                     if left[2].get(k) != right[2].get(k))
    print(name, "imports", len(a[0]), "exports", len(a[1]), "selected metadata matches")
    print("Matching named objects", len(left[0]), "and data relocations", len(left[1]))
    print("Matching executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
    print("Differences in resolved .text", changes)
    if name == "bcl_pmic5.ko":
        check_ibat(left[2]["bcl_set_ibat"], right[2]["bcl_set_ibat"])
        print("Current limit branches verified")
    different |= a[2] != b[2] or bool(changes)
sys.exit(int(different))
