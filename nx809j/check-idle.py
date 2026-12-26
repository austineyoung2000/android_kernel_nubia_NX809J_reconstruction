"""Compare the seven offline idle and performance builds against pinned ARM64 vendor_boot modules."""
import csv
from pathlib import Path
import runpy
import sys

from idle_evidence import check_resume, check_widths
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
    ('msm_show_resume_irq.ko', 'sendevent_handler'):
        "cc14178657802cc57cb80f34df93a033f66849d420670dab1e9a827960f536ad",
    ('msm_show_resume_irq.ko', 'msm_show_resume_probe'):
        "2e783cfb5402e6cac11c12c45cc4ba3d0e2a2a81818e7b522e16c4c3b13f20c1",
    ('msm_show_resume_irq.ko', 'signal_catch_for_freeze'):
        "d53bbb9c213d9c75f7ef385934456a087eddeb81687970e01bb51b5314a15964",
    ('msm_show_resume_irq.ko', 'binder_catch_for_freeze_notify'):
        "b672006c539fab750fccf4ceef3d1344d3d563b13e56cdcf839288f2fa742a68",
    ('msm_show_resume_irq.ko', 'binder_trans_for_freeze_notify'):
        "fecd2d342f3c48d7a9f815e50d1288babc94de2d7a7adc348303d8b1aa04fd8d",
    ('msm_show_resume_irq.ko', 'gic_s2idle_enter'):
        "0b3985e0f34a41ea8be2d6667b33d46feec487f34600eceea6a3157ebaa17b45",
    ('msm_show_resume_irq.ko', 'gic_s2idle_exit'):
        "81713d201ce392f02638a93fab5f73aa39a9a852fe826222df3fe5533d81b68a",
    ('msm_show_resume_irq.ko', 'msm_show_resume_remove'):
        "e5d150935854d418f81e9557ae3d3f54a59e2a60d57301e5680796e0972a89bd",
    ('msm_show_resume_irq.ko', 'msm_show_resume_irqs'):
        "a6680c337e070262e9c8171fd6c3b621b1fe89713988c4f241fa7649d5849a3b",
    ('msm_show_resume_irq.ko', 'send'):
        "1be5ea31b4b6f556b8e3dca2972510b54675a97d8c98150b9fb081b4ace372dd",
    ('msm_show_resume_irq.ko', 'unfreeze_show_state'):
        "7142ac616e594bd95ea720ca7f03feed053b3e6202440bc464ee5773cb92536f",
    ('msm_show_resume_irq.ko', 'unfreeze_set_state'):
        "629fcc9483c756eea69dd484c24e9dcbe22d0d80d8b03ca9d39994991ad1e2a9",
    ('msm_show_resume_irq.ko', 'readl_relaxed'):
        "9d5285d6a48fc90875110684ec213d1e11052a13722f2299c7caec3cfa62503c",
    ('msm_show_resume_irq.ko', 'send_unfreeze_event_withpid'):
        "9251b177f7ceaece3e9f1f2fbba87bee05971ac86f417508305fbf40db63b25b",
    ('msm_show_resume_irq.ko', 'send_unfreeze_event'):
        "41bd9f82e57ad96d9fad63df11f333d4f455bc06fcbb4a77ee0b8df51666b2d5",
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
        expected = {"tracepoint_srcu", "synchronize_srcu", "synchronize_rcu",
                    "destroy_workqueue", "sysfs_remove_group"} if irq else set()
        if (extra != expected or missing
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
        if x[2].keys() != y[2].keys() or x[:2] != y[:2]:
            raise ValueError(name + " data, relocation or function set mismatch")
        changed = sorted(k for k in y[2] if x[2][k] != y[2][k])
        for k in changed:
            if sha256(repr(y[2][k]).encode()).hexdigest() != pending.get((name,k)):
                raise ValueError("Unexpected change in " + k)
        check_widths(module, x[2], y[2])
        if irq:
            check_resume(stock, trial, x[2], y[2])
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
