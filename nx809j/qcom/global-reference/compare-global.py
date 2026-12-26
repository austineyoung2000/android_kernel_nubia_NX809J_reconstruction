#!/usr/bin/env python3
"""Offline comparison of extracted stock module trees. Never load modules."""
import argparse
import csv
import gzip
import hashlib
import lzma
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from module_versions import inspect, module_metadata


def module_bytes(path):
    if path.suffix == ".gz":
        return gzip.decompress(path.read_bytes())
    if path.suffix == ".xz":
        return lzma.decompress(path.read_bytes())
    if path.suffix == ".zst":
        return subprocess.check_output(["zstd", "-d", "-q", "-c", str(path)])
    return path.read_bytes()


def collect(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        name = p.name
        if p.suffix in (".gz", ".xz", ".zst"):
            name = p.stem
        if not name.endswith(".ko"):
            continue
        name = name[:-3].replace("-", "_")
        data = module_bytes(p)
        digest = hashlib.sha256(data).hexdigest()
        result.setdefault(name, {}).setdefault(digest, []).append(p)
    return result


def load(path, directory):
    p = directory / "module.ko"
    p.write_bytes(module_bytes(path))
    return (*inspect(p), module_metadata(p))


def compare(base, target, output):
    a, b = collect(base), collect(target)
    fields = ["module", "status", "reference_sha256", "target_sha256",
              "reference_imports", "target_imports", "matched_imports",
              "reference_exports", "target_exports", "matched_exports",
              "metadata_match", "executable_sections_match",
              "missing_imports", "extra_imports", "import_crc_differences",
              "missing_exports", "extra_exports", "export_crc_differences",
              "reference_paths", "target_paths"]
    counts = {}
    with tempfile.TemporaryDirectory() as td:
        for name in sorted(a.keys() | b.keys()):
            row = dict.fromkeys(fields, "")
            row["module"] = name
            x, y = a.get(name, {}), b.get(name, {})
            row["reference_paths"] = ";".join(str(p.relative_to(base)) for files in x.values() for p in files)
            row["target_paths"] = ";".join(str(p.relative_to(target)) for files in y.values() for p in files)
            if len(x) > 1 or len(y) > 1:
                status = "ambiguous_duplicate"
            elif not x:
                status = "target_only"
            elif not y:
                status = "reference_only"
            else:
                h1, h2 = next(iter(x)), next(iter(y))
                row.update(reference_sha256=h1, target_sha256=h2)
                try:
                    i1,e1,c1,m1 = load(x[h1][0], Path(td))
                    i2,e2,c2,m2 = load(y[h2][0], Path(td))
                    for label, t1, t2 in (("import", i1, i2), ("export", e1, e2)):
                        row["reference_"+label+"s"] = len(t1)
                        row["target_"+label+"s"] = len(t2)
                        row["matched_"+label+"s"] = sum(t2.get(k)==v for k,v in t1.items())
                        row["missing_"+label+"s"] = ",".join(sorted(t1.keys()-t2.keys()))
                        row["extra_"+label+"s"] = ",".join(sorted(t2.keys()-t1.keys()))
                        row[label+"_crc_differences"] = ";".join(f"{k}:reference={t1[k]:08x},target={t2[k]:08x}" for k in sorted(t1.keys()&t2.keys()) if t1[k]!=t2[k])
                    row.update(metadata_match=int(m1==m2), executable_sections_match=int(c1==c2))
                    status = ("byte_identical" if h1==h2 else "selected_abi_exact" if (i1,e1,m1)==(i2,e2,m2) else "selected_abi_differs")
                except (ValueError, KeyError, AttributeError, TypeError, OSError) as exc:
                    print(f"{name}: {exc}", file=sys.stderr)
                    status = "unreadable_module"
            row["status"] = status
            counts[status] = counts.get(status,0)+1
            output.writerow(row)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    for d in (args.reference,args.target):
        if not d.is_dir():
            parser.error(f"Not a directory: {d}")
    # Output is exclusive to avoid overwriting an existing report.
    with args.report.open("x",newline="") as stream:
        class Writer:
            writer = None
            def writerow(self,row):
                if self.writer is None:
                    self.writer = csv.DictWriter(stream,fieldnames=row.keys(),delimiter="\t",lineterminator="\n")
                    self.writer.writeheader()
                self.writer.writerow(row)
        counts = compare(args.reference, args.target, Writer())
    print(counts)
    if not counts:
        parser.error("No modules found")
    if counts.get("ambiguous_duplicate") or counts.get("unreadable_module"):
        sys.exit(1)


if __name__ == "__main__":
    main()
