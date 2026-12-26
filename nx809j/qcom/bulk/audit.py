# SPDX-License-Identifier: GPL-2.0-only
"""Offline source selection, dependency inventory and stock version checks."""
import argparse
import csv
import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

here = Path(__file__).resolve().parent
nx = here.parents[1]
sys.path.insert(0, str(nx))
from module_versions import inspect, module_metadata


def key(s):
    return s.removesuffix(".ko").replace("-", "_")


def closure(names, deps):
    seen = set()
    pending = list(names)
    while pending:
        n = pending.pop()
        if n not in seen:
            seen.add(n)
            pending.extend(deps.get(n, ()))
    return seen


def targets():
    result = defaultdict(set)
    for stage in ("providers usb rproc display transport drm perf power pmic pmic-io "
                  "sleep telemetry cooling thermal thermal-control qmi-thermal cpucp idle mpam").split()+["."]:
        kbuild = nx/"qcom"/stage/"Kbuild"
        for line in kbuild.read_text().replace("\\\n", " ").splitlines():
            if re.match(r"^obj-m\s*[:+]?=", line):
                for obj in line.split("=", 1)[1].split():
                    if obj.endswith(".o"):
                        result[key(obj[:-2])].add(stage if stage != "." else "base")
    for stage, script in (("zlog","zlog/build.sh"), ("sysmon","rproc/sysmon.sh")):
        for line in (nx/"qcom"/script).read_text().splitlines():
            if line.startswith("obj-m +="):
                for obj in line.split()[2:]:
                    result[key(obj[:-2])].add(stage)
    for module, stage in (("msm_kgsl","gpu"), ("soc_fan","fan"), ("zte_ir","ir")):
        result[module].add(stage)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("platform", type=Path)
    p.add_argument("stock", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--built", type=Path)
    args = p.parse_args()
    with (nx/"vendor.tsv").open() as f:
        inventory = list(csv.DictReader(f, delimiter="\t"))
    rows = {key(r["file"]): r for r in inventory}
    if len(rows) != len(inventory):
        raise ValueError("duplicate module key")
    deps = {n: {key(d) for d in r["depends"].split(",") if d} for n, r in rows.items()}
    existing = targets()
    sources = {}
    for line in (here/"sources.tsv").read_text().splitlines():
        group, module, src, digest = line.split()
        n = key(module)
        if n in sources or n in existing or rows[n]["file"] != module+".ko":
            raise ValueError(module)
        raw = (args.platform/src).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Source digest mismatch "+src)
        sources[n] = (group, raw.decode())
    names = closure(map(key, (here/"roots.txt").read_text().split()), deps)
    if not sources.keys() <= names:
        raise ValueError("Missing bulk references")
    stock = {}
    errors = []
    for n in sorted(names):
        path = args.stock/rows[n]["file"]
        stock[n] = inspect(path, rows[n]["sha256"])
        if {key(d) for d in module_metadata(path)["depends"] if d} != deps[n]:
            errors.append("metadata "+n)
    edges, versions = 0, 0
    for n, (imports, _, _) in stock.items():
        for provider in sorted(deps[n]):
            exports = stock[provider][1]
            shared = exports.keys() & imports.keys()
            if not shared or any(exports[s] != imports[s] for s in shared):
                errors.append("stock dependency "+n+" "+provider)
            edges += 1
            versions += len(shared)
    args.output.mkdir(parents=True, exist_ok=True)
    selected = set(existing) | sources.keys()
    outside = set().union(*deps.values()) - rows.keys()
    unresolved = rows.keys()-selected
    reverse = Counter(d for needs in deps.values() for d in needs)
    with (args.output/"inventory.tsv").open("w") as f:
        print("module", "stage", "direct_users", "unstaged_dependencies", "stock_checked", sep="\t", file=f)
        for n in sorted(rows, key=lambda x: (-reverse[x], x)):
            stage = "bulk/"+sources[n][0] if n in sources else ",".join(sorted(existing.get(n, []))) or "-"
            missing = (closure([n], deps)-{n}) & (unresolved | outside)
            print(n, stage, reverse[n], ",".join(sorted(missing)) or "-", int(n in stock), sep="\t", file=f)
    with (args.output/"interfaces.tsv").open("w") as f:
        print("module", "imports", "exports", "stock_compatibles", "literal_matches", "source_extra", sep="\t", file=f)
        for n, (group, text) in sorted(sources.items()):
            imp, exp, code = stock[n]
            want = set(filter(None, rows[n]["compatible"].split("|")))
            found = set(re.findall(r'(?:\.compatible\s*=|IRQCHIP_MATCH\()\s*"([^"]+)"', text))
            if want-found:
                errors.append(n+" missing "+",".join(sorted(want-found)))
            print(n,len(imp),len(exp),len(want),len(want & found),",".join(sorted(found-want)) or "-",sep="\t",file=f)
            if args.built:
                built = args.built/group/rows[n]["file"]
                if not built.is_file():
                    errors.append("missing build "+n)
                    continue
                new = inspect(built)
                for label, old, current in zip(("imports","exports","executable sections"),stock[n],new):
                    for s in sorted(old.keys() | current.keys()):
                        if old.get(s) != current.get(s):
                            errors.append(f"{n} {label} {s} {('extra' if s not in old else 'missing' if s not in current else 'different')}")
                if module_metadata(built) != module_metadata(args.stock/rows[n]["file"]):
                    errors.append("metadata differs "+n)
    print("Inventory", len(rows), "prior target names", len(rows.keys() & existing.keys()),
          "bulk candidates", len(sources), "without selected target", len(unresolved))
    print("Outside inventory", sorted(outside))
    print("Stock modules", len(names), "provider edges", edges, "shared symbol version comparisons", versions)
    print("Source-built comparison", "requested" if args.built else "not run")
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
