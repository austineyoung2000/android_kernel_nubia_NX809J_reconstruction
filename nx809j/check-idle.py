"""Compare the seven offline idle and performance builds against pinned ARM64 vendor_boot modules."""
import csv
from pathlib import Path
import runpy
import sys

from module_versions import add, inspect, module_metadata
from rproc_compare import by_object
from hashlib import sha256

lifecycle = runpy.run_path(str(Path(__file__).with_name("check-pmic.py")))["lifecycle"]
MODULES = ("bwmon", "memlat", "msm_show_epoch", "msm_show_resume_irq",
           "qcom_lpm", "qcom_lpm_monitor", "slc_perfmon")
# Pin remaining trial differences without treating them as stock matches.
pending = {
    ('bwmon.ko', 'bwmon_jiffies_update_cb'):
        "4334e89894235da6a8118ac16818ec655425e19bb02dda1acfbb38974398a624",
    ('bwmon.ko', 'bwmon_update_cur_freq'):
        "ef7aa810100bcc52e5c53118e9d9a670ee0ca1e5518a38c8de345964d65b2120",
    ('bwmon.ko', 'store_max_low_power_cluster_freqs'):
        "a6f4faad8f084a373262d24f724f4f8caf5cc6a63ba15e9ec822683310d42ea4",
    ('memlat.ko', 'qcom_memlat_probe'):
        "cc11d57749ef36830ff01dc5cba57971dd23ff25f83e90784017b17ce293b1d7",
    ('memlat.ko', 'memlat_update_work'):
        "4519f01e6f0029c00132fe0fd3331837ce173e5aeb2e814a8310c0ec94d4768f",
    ('memlat.ko', 'memlat_hrtimer_handler'):
        "a207d11530b5998c0c8fa69bdf1699752ca1c7a56832b988709f3c48ba0ec06c",
    ('msm_show_resume_irq.ko', 'msm_show_resume_probe'):
        "5bbf850fe861c81acc8eefd8906cff810c896e2c54eba12d34e568b5524d3d1c",
    ('msm_show_resume_irq.ko', 'gic_s2idle_enter'):
        "d741b4f642f64f9ab312e6e71ec7bd80a8c51fc8ce12ac36ec532b16b94778c6",
    ('msm_show_resume_irq.ko', 'gic_s2idle_exit'):
        "d5d578d3731dd16b5c8bb359686c461f20dd98484830c606c603101cf9c44268",
    ('msm_show_resume_irq.ko', 'msm_show_resume_remove'):
        "fa17c039e7e6d733e48368b3827e4865a44233b7703f3ee9752c4eda725831da",
    ('msm_show_resume_irq.ko', 'msm_show_resume_irqs'):
        "c24c5cc102ce02973fb677299db5fb4e5c2aa9ac4490f082ddd196a17d24b5b7",
    ('msm_show_resume_irq.ko', 'readl_relaxed'):
        "bf888fd0fc0f55136dce918d8f19548221780d1d4d2b4f60b8050183ad781933",
    ('qcom_lpm.ko', 'cluster_power_down'):
        "a2d89734c54fc1ba64dec9cb8fbe275fd9650e5a40c870f28d2c855c3efa323c",
    ('qcom_lpm.ko', 'lpm_select'):
        "1464007556e91b9dacac36b3c3d8a7dae60bd4417073e388621223063bcad2c7",
    ('slc_perfmon.ko', 'perfmon_counter_dump_show'):
        "38e5b10bd423ad501c1c1b30fd13f7f310b2c13ef55aad1c38966a16cac99a5c",
}


def main(boot, stage, kernel, perf, power, transport):
    with Path(__file__).with_name("vendor.tsv").open() as stream:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(stream, delimiter="\t")}
    versions = {}
    for table in (kernel, stage/"Module.symvers", perf/"Module.symvers",
                  power/"Module.symvers", transport/"Module.symvers"):
        for line in table.read_text().splitlines():
            crc, name, *_ = line.split()
            add(versions, name, int(crc, 16))
    exact = 0
    for module in MODULES:
        name = module + ".ko"
        stock, trial = boot/name, stage/name
        a = inspect(stock, hashes[name])
        b = inspect(trial)
        irq = module == "msm_show_resume_irq"
        extra = b[0].keys() - a[0].keys()
        missing = sorted(a[0].keys() - b[0].keys())
        expected = {"tracepoint_srcu", "synchronize_srcu", "synchronize_rcu"} if irq else set()
        if (extra != expected or len(missing) != (19 if irq else 0)
                or a[1] != b[1] or not (b[0].items() | b[1].items()) <= versions.items()
                or any(a[0][k] != b[0][k] for k in a[0].keys() & b[0].keys())):
            raise ValueError(name + " symbol version mismatch")
        if module_metadata(stock) != module_metadata(trial):
            raise ValueError(name + " module metadata mismatch")
        def targets(path):
            return [v for k, v in sorted(lifecycle(path).items())]
        if targets(stock) != targets(trial):
            raise ValueError(name + " init or exit target mismatch")
        x, y = by_object(stock), by_object(trial)
        absent = sorted(x[2].keys() - y[2].keys())
        if (len(absent) != (11 if irq else 0) or not y[2].keys() <= x[2].keys()
                or any(not y[i].items() <= x[i].items() for i in (0, 1))
                or (not irq and x[:2] != y[:2])):
            raise ValueError(name + " data, relocation or function set mismatch")
        changed = sorted(k for k in y[2] if x[2][k] != y[2][k])
        for k in changed:
            if sha256(repr(y[2][k]).encode()).hexdigest() != pending.get((name,k)):
                raise ValueError("Unexpected change in " + k)
        if irq:
            callback = "zte_thermal_pm_notify_suspend"
            if callback not in y[2] or callback in changed:
                raise ValueError("Thermal suspend callback differs")
            print("Missing stock imports", missing)
            print("Additional teardown imports", sorted(extra))
            print("Missing stock functions", absent)
        if module == "memlat":
            attrs = [k for k in y[2] if k.startswith(("show_", "store_"))]
            if len(attrs) != 39 or any(k in changed for k in attrs):
                raise ValueError("Memory latency attribute mismatch")
            print("Matching memory latency attribute callbacks", len(attrs))
        print(name, "matching imports", len(a[0])-len(missing), "of", len(a[0]),
              "exports", len(a[1]), "executable sections",
              len(a[2].items() & b[2].items()), "of", len(a[2]))
        print("Matching data relocations", len(y[1]), "of", len(x[1]),
              "changed shared .text functions", changed)
        exact += a == b and x == y and lifecycle(stock) == lifecycle(trial)
    return int(exact != len(MODULES))


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit("check-idle.py BOOT STAGE KERNEL_SYMVERS PERF POWER TRANSPORT")
    try:
        status = main(*map(Path, sys.argv[1:]))
    except (ValueError, SystemExit) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    sys.exit(status)
