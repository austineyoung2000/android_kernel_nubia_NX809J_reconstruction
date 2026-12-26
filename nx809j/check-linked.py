"""Check all final module version tables against pinned originals."""
import csv
from pathlib import Path
import sys
from module_versions import inspect

if len(sys.argv) != 3:
    sys.exit("check-linked.py REFERENCE_DIR OBJECTS")
refs, obj = map(Path, sys.argv[1:])
with Path(__file__).with_name("vendor.tsv").open() as f:
    hashes = {r["file"]: r["sha256"] for r in csv.DictReader(f, delimiter="\t")}
providers = """smem qcom_smd qcom_glink qcom_glink_smem qcom_ipc_logging
clk-qcom crm-v2 icc-clk gh_arm_drv gh_dbl gh_msgq gh_rm_drv
debug-regulator proxy-consumer gdsc-regulator qcom-scm qcom_tzmem
minidump debug_symbol mem-prot gh_irq_lend gh_mem_notifier gh_rm_heap_manager
secure_buffer deferred-free-helper msm_dma_iommu_mapping mem_buf_dev qcom_dma_heaps"""
paths = [obj/"providers"/(n+".ko") for n in providers.split()]
paths.append(obj/"rproc"/"rproc_qcom_common.ko")
paths.extend(obj/(n+".ko") for n in ("ipclite","msm-mmrm","synx-driver","msm_hw_fence"))
exact = 0
failed = False
for path in paths:
    required, exported, _ = inspect(refs/path.name, hashes[path.name])
    actual, supplied, _ = inspect(path)
    missing = required.items()-actual.items()
    extra = actual.keys()-required.keys()
    print(path.name, len(required)-len(missing), "/", len(required), "required",
          len(supplied.items() & exported.items()), "/", len(exported), "exports")
    if not missing and not extra and supplied == exported:
        exact += 1
        continue
    if missing or supplied != exported:
        failed = True
        print("missing or changed", sorted(missing), "export differences", sorted(exported.items() ^ supplied.items()))
    if extra:
        print("additional imports", sorted(extra))
        # Preserve the secure heap's work cancellation during freeze.
        if path.name != "qcom_dma_heaps.ko" or extra != {"cancel_delayed_work_sync"}:
            failed = True
print(exact, "of", len(paths), "identical version tables")
sys.exit(int(failed))
