"""Check offline power telemetry and hardware monitoring builds against stock vendor_boot."""
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import runpy
from elftools.elf.elffile import ELFFile
import sys

from module_versions import add, inspect, module_metadata
from rproc_compare import by_object
from q6_compare import branch

raw_lifecycle = runpy.run_path(str(Path(__file__).with_name("check-pmic.py")))["lifecycle"]
MODULES = ("hwmon", "qti_btl", "qti_amoled_ecm", "qcom_voltage_adj",
           "qcom_fdcvs", "qti_power_telemetry", "qti_ptd_share")

# Only regression fingerprints. Neither is counted as an exact match.
pending = {
    ("hwmon.ko", "hwmon_thermal_set_trips"):
        "6a58b27265f8d2a8e26bc027c220863ee1cc7db104448bf738c7c6270a0260c7",
    ("qti_ptd_share.ko", "qptm_share_node_info_cb"):
        "bebcac81a97c72c19ccdcdfd59efb6b32f483df2749fd3304bc71b57957e0fe9",
}


def lifecycle(path):
    refs = raw_lifecycle(path)
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        for key, (kind, section, offset) in refs.items():
            if section == ".rodata.str1.1":
                raw = elf.get_section_by_name(section).data()
                refs[key] = kind, section, raw[offset:raw.index(b"\0", offset)]
    return refs


def resolved(path):
    data, refs, code = by_object(path)
    # Only the second ECM rate limiter has a different compiler suffix.
    old = ".data", "handle_ecm_abort._rs.31"
    new = ".data", "handle_ecm_abort._rs.32"
    if path.name == "qti_amoled_ecm.ko" and old in data:
        if new in data:
            raise ValueError("Ambiguous rate limiter")
        data[new] = data.pop(old)
        ops = code["sdam_full_irq_handler"]
        for i, (word, ref) in enumerate(ops):
            if ref and ref[1] == old:
                ops[i] = word, (ref[0], new, ref[2])
    return data, refs, code


def check_abort(a, b):
    # Both paths reject unsigned mode > 1 before testing the abort bit.
    # For 0 and 1, TBZ bit zero and CMP 1 / B.NE take the same path.
    if (len(a) != 329 or len(b) != 331 or
            [w for w, _ in a[40:46]] != [0xb9402668, 0x7100051f, 0x54001e68,
                                          0x385ec3a9, 0x36100529, 0x36000248] or
            b[45] != (0x7100051f, None) or b[46][1] is not None or
            branch(46*4, b[46][0]) != (0x54000001, 256)):
        raise ValueError("Changed ECM mode check")
    # Stock branches to the shared error log and unlock at 282..284.
    # Index read failed before locking. Expect a separate log and direct exit.
    if (a[259] != (0x14000017, None) or a[284][1] != (283, "mutex_unlock", 0)
            or b[260] != (0x94000000, (283, "_dev_err", 0))
            or b[261] != (0x1400001a, None)):
        raise ValueError("Unexpected SDAM index failure path")
    for i, (word, ref) in enumerate(a):
        if i in (45, 259):
            continue
        j = i + (i > 45) + (i >= 259)
        op, dest = branch(i*4, word)
        if dest is not None:
            dest += 4 * (dest >= 46*4) + 4 * (dest >= 259*4)
        if ref != b[j][1] or branch(j*4, b[j][0]) != (op, dest):
            raise ValueError(f"Unexpected ECM instruction at {i*4:#x}")


def check_threshold(a, b):
    # Both zero the high half of x11 while preserving the low 32 bits.
    if (a[104] != (0x92407d6b, None) or b[104] != (0x2a0b03eb, None)
            or a[:104] != b[:104] or a[105:] != b[105:]):
        raise ValueError("Unexpected BTL instruction difference")


def main(boot, stage, kernel, objects, io, display, power):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {}
    for table in (kernel, objects/"providers/Module.symvers", stage/"Module.symvers",
                  io/"Module.symvers", display/"Module.symvers", power/"Module.symvers"):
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
        x, y = resolved(stock), resolved(trial)
        if x[:2] != y[:2] or x[2].keys() != y[2].keys():
            sys.exit(name + " data, relocation or function set mismatch")
        changed = sorted(k for k in x[2] if x[2][k] != y[2][k])
        for k in changed:
            if (name, k) == ("qti_amoled_ecm.ko", "sdam_full_irq_handler"):
                check_abort(x[2][k], y[2][k])
                print("SDAM index failure verified to log and return before unlock")
                continue
            if (name, k) == ("qti_btl.ko", "btl_set_temp_thresholds"):
                check_threshold(x[2][k], y[2][k])
                continue
            digest = sha256(repr(y[2][k]).encode()).hexdigest()
            if digest != pending.get((name, k)):
                raise ValueError("Unexpected difference in " + k)
            calls = [Counter(r for w,r in obj[2][k] if w == 0x94000000) for obj in (x,y)]
            if calls[0] != calls[1]:
                raise ValueError("Direct calls changed in " + k)
        print(name, "matching imports", len(a[0]), "exports", len(a[1]),
              "executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Matching data relocations", len(x[1]), "resolved .text differences", changed)
        exact += a[2] == b[2] and not changed
    return int(exact != len(MODULES))


if __name__ == "__main__":
    if len(sys.argv) != 8:
        sys.exit("check-telemetry.py BOOT STAGE KERNEL_SYMVERS OBJECTS PMIC_IO DISPLAY POWER")
    try:
        status = main(*map(Path, sys.argv[1:]))
    except (ValueError, SystemExit) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    sys.exit(status)
