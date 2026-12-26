"""Require linked providers and compare both device references with the DRM build."""
from collections import Counter
from pathlib import Path
import sys

from module_versions import add, inspect, module_metadata

if len(sys.argv) < 5:
    sys.exit("check-display.py VENDOR_DLKM_KO VENDOR_BOOT_KO DRM_BUILD Module.symvers ...")
vendor, boot, drm = map(Path, sys.argv[1:4])
module = drm / "msm_drm.ko"
candidate = inspect(module)
tables = {}
providers = Counter()
for table in map(Path, sys.argv[4:]):
    for line in table.read_text().splitlines():
        crc, name, source, *_ = line.split()
        add(tables, name, int(crc, 16))
        if name in candidate[0]:
            providers[Path(source).name] += 1
print("Providers", dict(sorted(providers.items())))
failed = False
for path, digest in [
    (vendor, "0b8be6098d2ef6c18173e2a0133a443e3e49e219d146c22f37fef6a0bcabd214"),
    (boot, "24cac2b908db86bfc37648409900dc17a38d2532811fd7462a19b56899c58ffc"),
]:
    stock = inspect(path, digest)
    unresolved = sorted(k for k, crc in stock[0].items() if tables.get(k) != crc)
    print(path.name, "unresolved or conflicting", unresolved)
    failed |= bool(unresolved)
    for field, expected, built in zip(("required", "exported"), stock, candidate):
        print(field, len(expected), "missing", sorted(expected.keys() - built.keys()),
              "extra", sorted(built.keys() - expected.keys()),
              "changed", sorted(k for k in expected.keys() & built.keys() if expected[k] != built[k]))
        failed |= expected != built
    meta, actual = module_metadata(path), module_metadata(module)
    for key, values in meta.items():
        print(key, len(values), "missing", sorted(set(values) - set(actual[key])),
              "extra", sorted(set(actual[key]) - set(values)))
        failed |= values != actual[key]
sys.exit(int(failed))
