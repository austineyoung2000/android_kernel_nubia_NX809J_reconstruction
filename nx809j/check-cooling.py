"""Check the three ARM64 cooling drivers offline against vendor_boot."""
import csv
from pathlib import Path
import sys
from module_versions import inspect, module_metadata
from q6_compare import branch
from rproc_compare import by_object


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compare_probe(name, stock, trial):
    """Account for the observed instruction scheduling and branch offsets only."""
    if stock == trial:
        return
    if name == "cpufreq_cdev_probe":
        # Stock uses 32 as the end sentinel. The trial branches on an empty mask.
        # The trial also hoists the address of the device list into x28.
        head = (275, (".data", "qti_cpufreq_cdev_list"), 0)
        load = (286, *head[1:])
        callback = (275, ".text", "cpufreq_cdev_register")
        add = (277, *callback[1:])
        require(len(stock) == 137 and len(trial) == 134, "CPU probe size changed")
        require(stock[30] == (0x5280041c, None) and trial[30] == (0x9000001c, head),
                "Unexpected CPU mask setup")
        require(stock[60:65] == [(w, None) for w in
                (0xdac00108, 0xdac01108, 0x9a880399, 0x71007f3f, 0x54fffe08)]
                and trial[60:63] == [(w, None) for w in
                (0x54fffe80, 0xdac00108, 0xdac01119)], "Unexpected CPU scan")
        require(stock[87:91] == [(0x90000008, head), (0xf9400102, load),
                                    (0x90000008, callback), (0x91000108, add)]
                and trial[85:88] == [(0x90000008, callback), (0x91000108, add),
                                       (0xf9400382, load)], "CPU work or list target changed")
        skip = {30, *range(60, 65), *range(87, 91)}

        def mapped(i):
            return i - 2 * (i >= 65) - (i >= 91)
    else:
        # Stock counts up from a negative pair count. The trial counts down.
        require(len(stock) == 197 and len(trial) == 192, "DDR probe size changed")
        require(stock[97:107] == [(w, None) for w in (
            0x9100054b, 0x5280004d, 0xf240016c, 0x9a8c01ac, 0xaa2a03ed,
            0xcb0c016a, 0x9100132b, 0x8b0c01ac, 0x297fb96d, 0xb100098c)]
            and trial[97:102] == [(w, None) for w in (
            0x927f714a, 0x9100132b, 0xaa0a03ec, 0x297fb96d, 0xf100098c)],
            "Unexpected DDR pair loop")
        skip = set(range(97, 107))

        def mapped(i):
            return i - 5 * (i >= 105)
    for i, (word, ref) in enumerate(stock):
        if i in skip:
            continue
        j = mapped(i)
        op, dest = branch(4*i, word)
        other, target = trial[j]
        expected = None if dest is None else 4*mapped(dest//4)
        require(ref == target and branch(4*j, other) == (op, expected),
                f"Unexpected {name} difference at offset {i*4:#x}")


def main(boot, stage, kernel):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {(line.split()[1], int(line.split()[0], 16))
                for line in kernel.read_text().splitlines()}
    exact = 0
    for name, probe in (("qti_cpufreq_cdev.ko", "cpufreq_cdev_probe"),
                        ("qti_devfreq_cdev.ko", None), ("ddr_cdev.ko", "ddr_cdev_probe")):
        stock, trial = boot/name, stage/name
        a, b = inspect(stock, hashes[name]), inspect(trial)
        require(a[:2] == b[:2] and b[0].items() <= versions, name + " version mismatch")
        require(module_metadata(stock) == module_metadata(trial), name + " metadata mismatch")
        x, y = by_object(stock), by_object(trial)
        require(x[:2] == y[:2], name + " data mismatch")
        changed = sorted(k for k in x[2].keys() | y[2].keys() if x[2].get(k) != y[2].get(k))
        require(not changed or changed == [probe], name + " unexpected function differences")
        if changed:
            compare_probe(probe, x[2][probe], y[2][probe])
        print(name, "matching imports", len(a[0]), "exports", len(a[1]), "selected metadata matches")
        print("Matching named objects", len(x[0]), "data relocations", len(x[1]))
        print("Matching executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Resolved .text differences", changed)
        exact += a[2] == b[2]
    return int(exact != 3)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("check-cooling.py BOOT COOLING KERNEL_SYMVERS")
    sys.exit(main(*map(Path, sys.argv[1:])))
