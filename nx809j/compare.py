"""Read-only comparison of collect.sh output with the published vendor_boot snapshot."""
import argparse
import csv
import gzip
import re
import sys
import tarfile
from collections import defaultdict, Counter
from pathlib import Path

def read_config(lines):
    return dict(line.strip().split("=", 1) for line in lines if line.startswith("CONFIG_") and "=" in line)

def clean(name):
    return name.replace("-", "_")

def capture(path):
    # Never extract tar paths. Read the three expected regular files only.
    data = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = member.name.removeprefix("./")
            if name not in {"build.txt", "modules.txt", "config.gz"}:
                continue
            if name in data or not member.isfile() or member.size > 8_000_000:
                raise ValueError("Invalid evidence file: " + name)
            with archive.extractfile(member) as f:
                if name == "config.gz":
                    with gzip.GzipFile(fileobj=f) as config:
                        raw = config.read(4_000_001)
                    if len(raw) > 4_000_000:
                        raise ValueError("Oversized config")
                else:
                    raw = f.read()
            data[name] = raw.decode().splitlines()
    return data

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--config", type=Path, help="Candidate kernel .config")
    args = parser.parse_args()
    data = capture(args.archive)
    print("Running kernel:",data["build.txt"][0],file=sys.stderr)
    loaded, hashes = set(), defaultdict(set)
    in_names = False
    for line in data["modules.txt"]:
        if line == "Loaded module names":
            in_names = True
        elif line.startswith("Directory ") or line == "IR binding":
            in_names = False
        elif in_names and re.fullmatch(r"[a-zA-Z0-9_-]+", line):
            loaded.add(clean(line))
        match = re.fullmatch(r"([a-fA-F0-9]{64})\s+.*?/([^/]+\.ko)",line)
        if match:
            hashes[clean(match[2])].add(match[1].lower())
    if not hashes:
        sys.exit("No uncompressed module hashes. Check access and compression before comparing.")
    counts = Counter()
    print("name\tstock_reference\tloaded_name_seen\tdependencies")
    with Path(__file__).with_name("vendor.tsv").open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            found = hashes[clean(row["file"])]
            status = ("unobserved" if not found else "multiple" if len(found)>1 else
                      "match" if row["sha256"] in found else "different")
            counts[status] += 1
            print(row["name"],status,int(clean(row["name"]) in loaded),row["depends"],sep="\t")
    print(dict(counts),file=sys.stderr)
    if args.config:
        if "config.gz" not in data:
            sys.exit("No live config.gz. Module-only results above.")
        actual = read_config(data["config.gz"])
        candidate = read_config(args.config.read_text().splitlines())
        if not actual or not candidate:
            sys.exit("Empty config")
        print("Option, running kernel, candidate",file=sys.stderr)
        for key in sorted(actual.keys() | candidate.keys()):
            if actual.get(key) != candidate.get(key):
                print(key,actual.get(key,"unset"),candidate.get(key,"unset"),sep="\t",file=sys.stderr)

if __name__ == "__main__":
    main()
