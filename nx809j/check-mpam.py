"""Compare the seven offline MPAM builds against pinned ARM64 vendor_boot modules."""
import csv
from pathlib import Path
import runpy
import sys

from module_versions import add, inspect, module_metadata
from rproc_compare import by_object
from q6_compare import branch

lifecycle = runpy.run_path(str(Path(__file__).with_name("check-pmic.py")))["lifecycle"]
MODULES = ("mpam", "cpu_mpam", "mpam_msc", "mpam_msc_slc", "platform_mpam",
           "slc_mpam", "qcom_cache_allocation")


def check_alloc(a, b):
    # The trial uses x8 for the list cursor and x9 for the callback.
    # Verify each changed register operand, including the CFI trap register.
    swaps = {
        6: (0x90000008, 0x90000009), 7: (0x91000108, 0x91000129),
        8: (0xaa0803e9, 0xaa0903e8), 9: (0xf9400129, 0xf9400108),
        10: (0xeb08013f, 0xeb09011f), 12: (0xb85b812a, 0xb85b810a),
        15: (0xf101213f, 0xf101211f), 17: (0x39404128, 0x39404109),
        18: (0x36080008, 0x36080009), 19: (0x785c6128, 0x785c6109),
        21: (0x6b0a011f, 0x6b0a013f), 24: (0x785c6128, 0x785c6109),
        25: (0x7100091f, 0x7100093f), 28: (0xf85d0128, 0xf85d0109),
        29: (0xf9401508, 0xf9401529), 30: (0xb4000008, 0xb4000009),
        31: (0xf85f0120, 0xf85f0100), 32: (0xb85fc110, 0xb85fc130),
        37: (0xd4304500, 0xd4304520), 38: (0xd63f0100, 0xd63f0120),
    }
    # Stock presets zero before the type test. Trial sets it in a separate
    # return block reached on type mismatch or a missing monitor callback.
    if (len(a) != 58 or len(b) != 59 or a[26] != (0x2a1f03e8, None)
            or b[40:42] != [a[26], (0x1400000e, None)]):
        raise ValueError("Unexpected monitor return block")

    def mapped(i):
        return i if i < 26 else i-1 if i <= 40 else i+1

    for i, (word, ref) in enumerate(a):
        if i == 26:
            continue
        j = mapped(i)
        op, dest = branch(i*4, word)
        old, new = swaps.get(i, (op, op))
        target = None if dest is None else 4*mapped(dest//4)
        if i in (27, 30):
            if dest != 54*4:
                raise ValueError("Unexpected stock zero return")
            target = 40*4
        if op != old or ref != b[j][1] or branch(j*4, b[j][0]) != (new, target):
            raise ValueError(f"Unexpected monitor instruction at {i*4:#x}")


def main(boot, stage, kernel, perf):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {}
    for table in (kernel, stage/"Module.symvers", perf/"Module.symvers"):
        for line in table.read_text().splitlines():
            crc, name, *_ = line.split()
            add(versions, name, int(crc, 16))
    exact = 0
    for module in MODULES:
        name = module + ".ko"
        stock, trial = boot/name, stage/name
        a = inspect(stock, hashes[name])
        b = inspect(trial)
        if a[:2] != b[:2] or not (b[0].items() | b[1].items()) <= versions.items():
            sys.exit(name + " symbol version mismatch")
        if module_metadata(stock) != module_metadata(trial):
            sys.exit(name + " module metadata mismatch")
        if lifecycle(stock) != lifecycle(trial):
            sys.exit(name + " init or exit relocation mismatch")
        x, y = by_object(stock), by_object(trial)
        if x[:2] != y[:2] or x[2].keys() != y[2].keys():
            sys.exit(name + " data, relocation or function set mismatch")
        changed = sorted(k for k in x[2] if x[2][k] != y[2][k])
        for k in changed:
            if (name, k) != ("mpam_msc.ko", "msc_system_mon_alloc_info"):
                raise ValueError("Unexpected change in " + k)
            check_alloc(x[2][k], y[2][k])
        print(name, "matching imports", len(a[0]), "exports", len(a[1]),
              "executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Matching data relocations", len(x[1]), "resolved .text differences", changed)
        exact += a[2] == b[2] and not changed
    return int(exact != len(MODULES))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("check-mpam.py BOOT STAGE KERNEL_SYMVERS PERF")
    try:
        status = main(*map(Path, sys.argv[1:]))
    except (ValueError, SystemExit) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    sys.exit(status)
