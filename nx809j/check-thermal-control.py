"""Check the five ARM64 thermal drivers offline against vendor_boot."""
import csv
from pathlib import Path
import sys
from module_versions import inspect, module_metadata
from hashlib import sha256
from rproc_compare import by_object


def require(condition, message):
    if not condition:
        raise ValueError(message)


# Keep all three differences visible and reject unreviewed changes.
pending = {
    ("qcom-spmi-temp-alarm.ko", "qpnp_tm_update_critical_trip_temp"):
        "c428acc5035f9b24f387f426ac3567fe365cf41700dac651d8c13419d0442f6e",
    ("thermal_config.ko", "init_module"):
        "c976e15184e8e9e40db03a2f5c23b11279f045f5294b5d0adc57afb67e81dcc9",
    ("thermal_config.ko", "thermal_dbgfs_config_read"):
        "8633e5750ff1c920a90c70403928983429aa62d69de0466eee65f21e1c827b55",
}


def main(boot, stage, kernel):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {(line.split()[1], int(line.split()[0], 16))
                for line in kernel.read_text().splitlines()}
    exact = 0
    for name in ("cpu_hotplug.ko", "lmh_stats.ko", "qcom-spmi-temp-alarm.ko",
                 "qti_thermal_vendor_hooks.ko", "thermal_config.ko"):
        stock, trial = boot/name, stage/name
        a, b = inspect(stock, hashes[name]), inspect(trial)
        require(a[:2] == b[:2] and b[0].items() <= versions, name + " version mismatch")
        require(module_metadata(stock) == module_metadata(trial), name + " metadata mismatch")
        x, y = by_object(stock), by_object(trial)
        require(x[:2] == y[:2], name + " data mismatch")
        changed = sorted(k for k in x[2].keys() | y[2].keys() if x[2].get(k) != y[2].get(k))
        require(x[2].keys() == y[2].keys(), name + " function set changed")
        for func in changed:
            digest = sha256(repr(y[2][func]).encode()).hexdigest()
            require(digest == pending.get((name, func)), "Unexpected change in " + func)
            for target in ("__fortify_panic", "_printk", "regmap_write"):
                counts = [sum(w == 0x94000000 and ref[1] == target for w, ref in code[func])
                          for code in (x[2], y[2])]
                if any(counts):
                    print(name, func, target, "direct calls stock/trial", *counts)
        print(name, "matching imports", len(a[0]), "exports", len(a[1]), "selected metadata matches")
        print("Matching named objects", len(x[0]), "data relocations", len(x[1]))
        print("Matching executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Resolved .text differences", changed)
        exact += a[2] == b[2]
    return int(exact != 5)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("check-thermal-control.py BOOT STAGE KERNEL_SYMVERS")
    try:
        sys.exit(main(*map(Path, sys.argv[1:])))
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
