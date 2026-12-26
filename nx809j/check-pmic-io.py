"""Check offline PMIC I/O and telemetry builds against stock vendor_boot."""
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import runpy
import struct
import sys

from module_versions import add, inspect, module_metadata
from rproc_compare import by_object, snapshot

lifecycle = runpy.run_path(str(Path(__file__).with_name("check-pmic.py")))["lifecycle"]
MODULES = ("pinctrl-spmi-gpio", "pinctrl-spmi-mpp", "qcom-spmi-adc5-gen3",
           "qcom-vadc-common", "qptf", "qti-ocp-notifier", "spmi-pmic-arb-debug")

# Fingerprints detect regression in open cases. They never count as stock matches.
pending = {
    ('pinctrl-spmi-gpio.ko', 'pmic_gpio_probe'):
        "46fa015801935b516720dd3fad17b985f1ab24ceb4071b2cfea5bf292f19601d",
    ('pinctrl-spmi-mpp.ko', 'pmic_mpp_probe'):
        "78543c53ff71f849c1cf9a892a8b45ef08f7f73f9025dc9ad29a5bca0f3132a5",
    ('qcom-spmi-adc5-gen3.ko', 'adc5_gen3_isr'):
        "a0d20827f0c7e752b942052871966a9c59320026016aca0f53dcfd05cfabd627",
    ('qcom-spmi-adc5-gen3.ko', 'adc5_gen3_exit'):
        "9112fd6fa891d01e401bacc1cf8600e7fab5fc3372e77ab12ac9a7ad3bd2c0b0",
    ('qcom-vadc-common.ko', 'qcom_adc5_prescaling_from_dt'):
        "e455608726f87f57b0524331f6360b4cc9124cf93eed59f8dfc3ae18e8c5c895",
    ('qti-ocp-notifier.ko', 'ocp_notifier_probe'):
        "32b5e772bd1bce87eeab2c5e0314be5f9fcd7d41e2f2cd9a59cb7cc73c551e75",
}


def resolved(path):
    if path.name == "qti-ocp-notifier.ko":
        # Compiler-generated rate limiter suffix differs. Keep section offsets.
        return snapshot(path)[:3]
    data, refs, code = by_object(path)
    if path.name == "qcom-spmi-adc5-gen3.ko":
        # Use the two Gen4 descriptor fields to name their anonymous arrays.
        fields = {refs[((".rodata", "adc5_gen4_data_pmic"), off)][1]: off
                  for off in (40, 48)}

        def key(k):
            if k in fields:
                return ".data", "gen4 array", fields[k]
            return k

        named = {key(k): v for k, v in data.items()}
        if len(named) != len(data):
            raise ValueError("Ambiguous anonymous arrays")
        refs = {k: (typ, key(target), off) for k, (typ, target, off) in refs.items()}
        data = named
    if path.name == "pinctrl-spmi-mpp.ko":
        raw = snapshot(path)[0][".rodata"]
        if len(raw) == 3684 and raw[-40:-12] != struct.pack("<7I", 0,0,0,1,1,1,2):
            raise ValueError("MPP mode table changed")
        if len(raw) not in (3656, 3684) or raw[-12:] != struct.pack("<3I", 600,10000,30000):
            raise ValueError("MPP pull-up table changed")
        ops = code["pmic_mpp_config_get"]
        for i, (word, ref) in enumerate(ops):
            if ref and ref[1:] == (".rodata", len(raw)-12):
                ops[i] = word, (ref[0], "pull-up table", 0)
    return data, refs, code


def main(boot, stage, kernel, objects):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {}
    for table in (kernel, objects/"providers/Module.symvers", stage/"Module.symvers"):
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
    if len(sys.argv) != 5:
        sys.exit("check-pmic-io.py BOOT STAGE KERNEL_SYMVERS OBJECTS")
    try:
        status = main(*map(Path, sys.argv[1:]))
    except (ValueError, SystemExit) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    sys.exit(status)
