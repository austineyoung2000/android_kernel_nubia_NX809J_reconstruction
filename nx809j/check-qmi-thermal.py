"""Check the three ARM64 cooling drivers offline against vendor_boot."""
import csv
from pathlib import Path
import sys
from module_versions import inspect, module_metadata
from hashlib import sha256
from rproc_compare import by_object


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_server(stock, trial):
    # Stock stores family and padding in one word. Trial zeroes the word
    # before overwriting the low half with AF_QIPCRTR. Both copy node/port.
    a = [0x9104c000, 0xf9438908, 0xf81f83a8, 0x52800548, 0x2941a829, 0x2901a7e8]
    b = [0x52800549, 0xf9438908, 0x9104c000, 0xf81f83a8, 0x2941a828, 0x2901a3ff, 0x79001be9]
    require(stock[:7] == trial[:7] and stock[13:] == trial[14:]
            and stock[7:13] == [(w, None) for w in a]
            and trial[7:14] == [(w, None) for w in b], "Unexpected QRTR address setup")


# Pin observed builds for regression detection. These two remain open.
pending = {
    "qmi_device_probe": "8476b7399896c63e6e003dd1e045d203030eda66b5be7c30dadd93a95fb3f942",
    "qmi_tmd_send_state_request": "d73c1dc7ff67b479805b324e86ed711306a589b105337890accbb95ed8a1221c",
}


def main(boot, stage, kernel, transport):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {(line.split()[1], int(line.split()[0], 16))
                for table in (kernel, transport) for line in table.read_text().splitlines()}
    exact = 0
    for name in ("qti_qmi_cdev.ko", "qti_qmi_sensor_v2.ko", "qti_userspace_cdev.ko"):
        stock, trial = boot/name, stage/name
        a, b = inspect(stock, hashes[name]), inspect(trial)
        require(a[:2] == b[:2] and b[0].items() <= versions, name + " version mismatch")
        require(module_metadata(stock) == module_metadata(trial), name + " metadata mismatch")
        x, y = by_object(stock), by_object(trial)
        require(x[:2] == y[:2], name + " data mismatch")
        changed = sorted(k for k in x[2].keys() | y[2].keys() if x[2].get(k) != y[2].get(k))
        require(x[2].keys() == y[2].keys(), name + " function set changed")
        for func in changed:
            if func == "thermal_qmi_new_server":
                check_server(x[2][func], y[2][func])
            else:
                digest = sha256(repr(y[2][func]).encode()).hexdigest()
                require(name == "qti_qmi_cdev.ko" and digest == pending.get(func),
                        "Unexpected change in " + func)
        print(name, "matching imports", len(a[0]), "exports", len(a[1]), "selected metadata matches")
        print("Matching named objects", len(x[0]), "data relocations", len(x[1]))
        print("Matching executable sections", len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Resolved .text differences", changed)
        exact += a[2] == b[2]
    return int(exact != 3)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("check-qmi-thermal.py BOOT STAGE KERNEL_SYMVERS TRANSPORT_SYMVERS")
    sys.exit(main(*map(Path, sys.argv[1:])))
