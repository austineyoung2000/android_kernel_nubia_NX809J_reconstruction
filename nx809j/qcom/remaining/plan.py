#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Map and stage all previously unassigned stock modules; never load anything."""
import argparse
import ast
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NX = HERE.parents[1]
ROOT = NX.parent
REV = "4012e6925ca71bc6de5897c94d2dd68eb31c5553"
sys.path.insert(0, str(NX))
from module_versions import inspect, module_metadata

def key(n):
    return n.removesuffix(".ko").replace("-", "_")

def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

def registry(platform, cfg):
    entries = {}
    for path in sorted(platform.rglob("modules.bzl")):
        for node in ast.walk(ast.parse(path.read_text())):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "register"):
                continue
            kw = {x.arg: x.value for x in node.keywords}
            if not {"out", "config", "srcs"} <= kw.keys():
                continue
            vals = {k: ast.literal_eval(kw[k]) for k in
                    ("out", "config", "srcs", "conditional_srcs", "copts", "deps") if k in kw}
            name = key(vals["out"])
            # Some registry output names can occur in different mutually exclusive targets.
            if cfg.get(vals["config"]) not in ("m", "y"):
                continue
            srcs = list(vals["srcs"])
            for opt, choices in vals.get("conditional_srcs", {}).items():
                srcs.extend(choices.get(cfg.get(opt) in ("m", "y"), []))
            vals["srcs"] = list(dict.fromkeys(srcs))
            vals["registry"] = str(path.relative_to(platform))
            if name in entries and entries[name] != vals:
                raise ValueError(f"Ambiguous selected registry target: {name}")
            entries[name] = vals
    return entries

def read_config(path):
    cfg = {}
    for line in path.read_text().splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k] = v
    return cfg

SECURE = {
    "smmu_proxy_dlkm": ["smmu-proxy/qti-smmu-proxy-pvm.c", "smmu-proxy/qti-smmu-proxy-common.c"],
    "tmecom_intf_dlkm": ["tmecom/tmelog.c", "tmecom/tmecom.c"],
    "tz_log_dlkm": ["tz_log/tz_log.c"],
}
COMMON = {
    "zram": ("CONFIG_ZRAM", "drivers/block/zram/zram"),
    "zsmalloc": ("CONFIG_ZSMALLOC", "mm/zsmalloc"),
}
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("platform", type=Path)
    p.add_argument("stock", type=Path)
    p.add_argument("kernel_out", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    a.platform = a.platform.resolve()
    # Pin every staged file to the published source snapshot; discard local modifications.
    actual = subprocess.check_output(["git", "-C", str(a.platform), "rev-parse", "HEAD"], text=True).strip()
    if actual != REV or subprocess.check_output(["git", "-C", str(a.platform), "status", "--porcelain"], text=True).strip():
        raise SystemExit("Expected clean pinned SM8850 checkout")
    a.dest.mkdir(parents=True, exist_ok=False)
    platform = a.dest / "platform"
    platform.mkdir()
    with subprocess.Popen(["git", "-C", str(a.platform), "archive", REV], stdout=subprocess.PIPE) as proc:
        subprocess.run(["tar", "-xf", "-", "-C", str(platform)], stdin=proc.stdout, check=True)
        proc.stdout.close()
        if proc.wait():
            raise SystemExit("Source archive failed")
    cfg = read_config(a.kernel_out / ".config")
    perf = ast.literal_eval(ast.parse((platform/"configs/canoe_perf.bzl").read_text()).body[0].value)
    effective = dict(cfg)
    effective.update(perf)
    reg = registry(platform, effective)
    inventory = {r["module"]:r for r in rows(NX/"qcom/bulk/inventory.tsv")}
    stock_rows = {key(r["file"]):r for r in rows(NX/"vendor.tsv")}
    assert len(inventory) == len(stock_rows) == 335 and inventory.keys() == stock_rows.keys()
    missing = {n for n,r in inventory.items() if r["stage"] == "-"}
    assert len(missing) == 133
    secroot = ROOT/"vendor/qcom/opensource/securemsm-kernel"
    stock = {}
    for n,r in sorted(stock_rows.items()):
        path = a.stock/r["file"]
        stock[n] = inspect(path, r["sha256"])
        declared = {key(x) for x in r["depends"].split(",") if x}
        observed = {key(x) for x in module_metadata(path)["depends"] if x}
        if declared != observed:
            raise ValueError(f"Stock metadata mismatch {n}")
    edges = comparisons = 0
    issues = []
    outside = set()
    for n,r in stock_rows.items():
        for dep in filter(None, map(key,r["depends"].split(","))):
            if dep not in stock:
                outside.add(dep)
                continue
            edges += 1
            symbols = stock[n][0].keys() & stock[dep][1].keys()
            comparisons += len(symbols)
            if not symbols or any(stock[n][0][s] != stock[dep][1][s] for s in symbols):
                issues.append((n, dep, len(symbols)))
    # Candidate-only config overlay. Never modify the configured common kernel.
    overlay = ["/* Qualcomm Canoe perf candidate options, not a stock config dump. */"]
    for opt,value in sorted(perf.items()):
        if opt in cfg or value == "n":
            continue
        if value in ("m", "y"):
            suffix = "_MODULE" if value == "m" else ""
            overlay.append(f"#define {opt}{suffix} 1")
        elif re.fullmatch(r'-?\d+|0x[0-9a-fA-F]+|".*"', value):
            overlay.append(f"#define {opt} {value}")
    # The pinned QRTR Kconfig defaults apply when Canoe perf does not override them.
    for opt, value in {"CONFIG_QRTR_NODE_ID":"1", "CONFIG_QRTR_WAKEUP_MS":"0"}.items():
        if opt not in effective:
            overlay.append(f"#define {opt} {value}")
    (platform/"nx-canoe-options.h").write_text("\n".join(overlay)+"\n")
    kbuild = ["# SPDX-License-Identifier: GPL-2.0-only",
              "ccflags-y += -I$(srctree) -I$(src)/include -I$(src)/include/uapi -I$(src)/arch/arm64/include",
              "ccflags-y += -include $(src)/nx-canoe-options.h"]
    # Force only the published interface headers needed by these specific drivers;
    # common-header include order otherwise silently selects the incompatible GKI declaration.
    force = {
        "arm_smmu": ["include/linux/adreno-smmu-priv.h"],
        "coresight_tpdm": ["include/linux/firmware/qcom/qcom_scm.h"],
        "gic_intr_routing": ["include/linux/firmware/qcom/qcom_scm.h"],
        "glink_probe": ["include/linux/rpmsg/qcom_glink.h"],
        "memory_dump_v2": ["include/linux/firmware/qcom/qcom_scm.h"],
        "mhi": ["include/linux/mhi.h"],
        "mhi_dev_satellite": ["include/linux/mhi.h"],
        "mhi_dev_uci": ["include/linux/mhi.h"],
        "msm_memshare": ["include/linux/rpmsg/qcom_glink.h"],
        "pci_msm_drv": ["include/linux/remoteproc/qcom_rproc.h"],
        "qcom_dload_mode": ["include/linux/firmware/qcom/qcom_scm.h"],
        "qcom_ice": ["include/soc/qcom/ice.h", "include/linux/firmware/qcom/qcom_scm.h"],
        "qcom_spss": ["include/linux/rpmsg/qcom_glink.h"],
        "qcom_wdt_core": ["include/linux/firmware/qcom/qcom_scm.h"],
        "qrtr": ["include/uapi/linux/qrtr.h"],
        "qrtr_smd": ["include/linux/rpmsg/qcom_glink.h"],
        "sdhci_msm": ["drivers/mmc/host/cqhci.h"],
        "ufshcd_crypto_qti": ["include/soc/qcom/ice.h"],
    }
    include_dirs = {"cfg80211":["net/wireless"],"mac80211":["net/mac80211"],"slim_qcom_ngd_ctrl":["drivers/slimbus"],
                    "gh_vcpu_mgr":["drivers/virt/gunyah"]}
    (platform/"nx-pr-fmt.h").write_text("/* Let the translation unit define its original log format. */\n#undef pr_fmt\n")
    manifest = []
    reports = []
    for n in sorted(missing):
        r = stock_rows[n]
        entry = reg.get(n)
        status, config, location, source_list = "source-not-located", "-", "-", []
        if n in COMMON:
            status, (config, location) = "common-configured", COMMON[n]
            source_list = [location+".o"]
            if cfg.get(config) != "m":
                status = "common-config-not-module"
        elif n in SECURE:
            status, location = "secure-source-mapped", "securemsm_modules.bzl"
            source_list = SECURE[n]
            for path in source_list:
                manifest.append(("secure", n, path, digest(secroot/path)))
        elif entry:
            config, location = entry["config"], entry["registry"]
            source_list = list(entry["srcs"])
            common = ROOT/"kernel_platform/common"
            # The upstream registry deliberately generates these two inputs.
            # Follow common_sources.bzl and the common wireless Makefile rather
            # than dropping certificate checking or replacing a regulator.
            if n == "qti_fixed_regulator":
                original = common/"drivers/regulator/fixed.c"
                delta = platform/"drivers/regulator/fixed.diff"
                generated = platform/"drivers/regulator/qti_fixed_regulator.c"
                subprocess.run(["patch","--batch","--fuzz=0","-o",str(generated),
                                "-i",str(delta),str(original)],check=True)
                manifest += [("common",n,"drivers/regulator/fixed.c",digest(original)),
                             ("platform",n,"drivers/regulator/fixed.diff",digest(delta))]
            if n == "cfg80211":
                if effective.get("CONFIG_CFG80211_USE_KERNEL_REGDB_KEYS") != "y":
                    raise ValueError("Expected Canoe regulatory certificate configuration")
                certs = sorted((common/"net/wireless/certs").glob("*.hex"))
                if not certs:
                    raise ValueError("No common regulatory certificates")
                generated = platform/"net/wireless/shipped-certs.c"
                generated.write_text('#include "reg.h"\nconst u8 shipped_regdb_certs[] = {\n' +
                    "\n".join(c.read_text() for c in certs) +
                    '\n};\nunsigned int shipped_regdb_certs_len = sizeof(shipped_regdb_certs);\n')
                source_list = ["net/wireless/shipped-certs.c" if f == "net/wireless/shipped-certs" else f
                               for f in source_list]
                manifest.extend(("common", n, str(c.relative_to(common)), digest(c)) for c in certs)
            unavailable = []
            for path in source_list:
                source = platform/path
                if source.is_file():
                    manifest.append(("platform", n, path, digest(source)))
                elif (ROOT/"kernel_platform/common"/path).is_file():
                    common_source = ROOT/"kernel_platform/common"/path
                    manifest.append(("common", n, path, digest(common_source)))
                    source.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(common_source, source)
                else:
                    unavailable.append(path)
            status = "platform-candidate"
            if n == "qti_battery_charger":
                status = "hold-oem-charger"
            elif unavailable:
                status = "hold-missing-registry-input"
            else:
                name = r["file"].removesuffix(".ko")
                objs = [str(Path(x).with_suffix(".o")) for x in source_list if x.endswith(".c")]
                if not objs:
                    raise ValueError(name)
                kbuild += [f"obj-m += {name}.o", f"{name}-y := {' '.join(objs)}"]
                for obj in objs:
                    opts = list(entry.get("copts", []))
                    if n.startswith("coresight_"):
                        opts = opts + ["-include $(src)/include/linux/coresight.h"]
                    for header in force.get(n, []):
                        assert (platform/header).is_file(), header
                        opts += ["-include $(src)/"+header]
                    if force.get(n) and re.search(r"^#define\s+pr_fmt\(", (platform/Path(obj).with_suffix(".c")).read_text(), re.M):
                        opts += ["-include $(src)/nx-pr-fmt.h"]
                    for directory in include_dirs.get(n, []):
                        opts += ["-I$(src)/"+directory]
                    if opts:
                        kbuild.append(f"CFLAGS_{obj} += {' '.join(opts)}")
        want = set(filter(None,r["compatible"].split("|")))
        text = "\n".join((platform/x).read_text(errors="replace") for x in source_list
                         if status.startswith(("platform","hold")) and x.endswith((".c",".h"))
                         and (platform/x).is_file())
        matched = sorted(v for v in want if ('"'+v+'"') in text)
        reports.append((n, status, config, cfg.get(config,"n"), location,
                        len(source_list), len(want), len(matched), "|".join(sorted(want-set(matched))),
                        len(stock[n][0]), len(stock[n][1]), r["depends"]))
    (platform/"Kbuild").write_text("\n".join(kbuild)+"\n")
    secure = a.dest/"secure"
    shutil.copytree(secroot, secure)
    secure_kbuild = [
        "# SPDX-License-Identifier: GPL-2.0-only",
        "ccflags-y += -I$(src) -I$(src)/include -I$(src)/include/linux -I$(src)/include/uapi -I$(src)/linux",
        "ccflags-y += -I$(src)/../platform/include -I$(src)/../platform/include/uapi",
        "ccflags-y += -include $(src)/../platform/nx-canoe-options.h",
        "ccflags-y += -DCONFIG_MSM_TMECOM_QMP=1 -DCONFIG_TZLOG_TIME_CONSOLIDATE=1",
        "ccflags-y += -I$(src)/smmu-proxy/include -I$(src)/smmu-proxy/linux",
        "CFLAGS_tz_log/tz_log.o += -include $(src)/../platform/include/linux/firmware/qcom/qcom_scm.h -include $(src)/../platform/nx-pr-fmt.h",
    ]
    for n, files in SECURE.items():
        stem = stock_rows[n]["file"].removesuffix(".ko")
        secure_kbuild += [f"obj-m += {stem}.o", f"{stem}-y := " + " ".join(str(Path(f).with_suffix(".o")) for f in files)]
    (secure/"Kbuild").write_text("\n".join(secure_kbuild)+"\n")
    def write_tsv(name, header, data):
        with (a.dest/name).open("w") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(header)
            w.writerows(data)
    write_tsv("remaining.tsv", ("module","status","config","common_config","recipe","source_files",
              "stock_compatibles","literal_matches","unmatched_compatibles","imports","exports","depends"),reports)
    write_tsv("sources.tsv", ("tree","module","path","sha256"),manifest)
    write_tsv("stock-dependency-issues.tsv", ("consumer","provider","shared_symbols"),issues)
    from collections import Counter
    summary = {"stock_modules_verified":len(stock), "stock_provider_edges":edges,
               "stock_shared_versions":comparisons, "stock_edge_issues":len(issues),
               "outside_providers":sorted(outside),"remaining":dict(Counter(r[1] for r in reports)),
               "platform_rev":REV}
    (a.dest/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
    if issues:
        print("Stock edge discrepancies recorded; investigate before linkage.",file=sys.stderr)

if __name__ == "__main__":
    main()
