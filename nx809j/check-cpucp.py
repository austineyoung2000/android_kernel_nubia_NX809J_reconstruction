"""Check the six ARM64 thermal and CPUCP drivers offline against vendor_boot."""
import csv
from pathlib import Path
import sys
from module_versions import inspect, module_metadata
from hashlib import sha256
from rproc_compare import by_object, snapshot
from elftools.elf.elffile import ELFFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


# Keep all three differences visible and reject unreviewed changes.
pending = {
    ('cpucp_log.ko', 'cpucp_log_probe'):
        "8d4e6369c8b9c465762014cfddba4b0863b015d639b53873ffe1ed044b697732",
    ('cpucp_log.ko', 'cpucp_log_work'):
        "e323963f70795337e2bd7f9b82b4306d5a1d6b05106269c2002a1e8812a43b07",
    ('qcom_cpucp.ko', 'qcom_cpucp_probe'):
        "37f3971e25759a27f1761cdd0905ced5d0b5869bbc3ad28773963e96e911abec",
}


def resolved(path):
    data, refs, code = by_object(path)
    if path.name == "cpucp_log.ko":
        key = ((".rodata", "cpucp_log_names"), 0)
        kind, section, pos = refs[key]
        require((kind, section) == (257, ".rodata"), "Unexpected CPUCP name pointer")
        raw = snapshot(path)[0][section]
        require(raw[pos:pos+6] == b"cpucp\0", "Unexpected CPUCP log name")
        refs[key] = kind, section, b"cpucp"
    if path.name == "qcom_cpucp.ko":
        # Trace addresses inside each accessor move with its function.
        with path.open("rb") as stream:
            tab = ELFFile(stream).get_section_by_name(".symtab")
            for name in ("readl", "readq", "writel", "writeq"):
                sym, = tab.get_symbol_by_name(name)
                start = sym["st_value"]
                for i, (word, ref) in enumerate(code[name]):
                    if ref and ref[1] == ".text" and isinstance(ref[2], int):
                        offset = ref[2] - start
                        require(0 <= offset < sym["st_size"], "Unexpected MMIO target")
                        code[name][i] = word, (ref[0], name, offset)
    return data, refs, code


def main(boot, stage, kernel, objects, perf):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {(line.split()[1], int(line.split()[0], 16))
                for table in (kernel, objects/"providers/Module.symvers", perf/"Module.symvers")
                for line in table.read_text().splitlines()}
    exact = 0
    for name in ("thermal_pause.ko", "qti_dynamic_hw_trip.ko", "qcom_cpucp.ko",
                 "cpucp_fast.ko", "cpucp_log.ko", "pmic-pon-log.ko"):
        stock, trial = boot/name, stage/name
        a, b = inspect(stock, hashes[name]), inspect(trial)
        require(a[:2] == b[:2] and b[0].items() <= versions, name + " version mismatch")
        require(module_metadata(stock) == module_metadata(trial), name + " metadata mismatch")
        x, y = resolved(stock), resolved(trial)
        require(x[:2] == y[:2], name + " data mismatch")
        changed = sorted(k for k in x[2].keys() | y[2].keys() if x[2].get(k) != y[2].get(k))
        require(x[2].keys() == y[2].keys(), name + " function set changed")
        for func in changed:
            digest = sha256(repr(y[2][func]).encode()).hexdigest()
            require(digest == pending.get((name, func)), "Unexpected change in " + func)
            for target in ("print_to_trace",):
                counts = [sum(w == 0x94000000 and ref[1] == target for w, ref in code[func])
                          for code in (x[2], y[2])]
                if any(counts):
                    print(name, func, target, "direct calls stock/trial", *counts)
        print(name, "matching imports", len(a[0]), "exports", len(a[1]), "selected metadata matches")
        print("Matching named objects", len(x[0]), "data relocations", len(x[1]))
        print("Matching executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Resolved .text differences", changed)
        exact += a[2] == b[2]
    return int(exact != 6)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit("check-cpucp.py BOOT STAGE KERNEL_SYMVERS OBJECTS PERF")
    try:
        sys.exit(main(*map(Path, sys.argv[1:])))
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
