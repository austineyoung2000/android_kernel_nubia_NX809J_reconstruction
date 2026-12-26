#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Select the maximal mutually satisfiable object set for normal modpost.
The complete Kbuild is retained separately. Never synthesize symbol versions.
"""
import argparse
from pathlib import Path
from check_objects import symbols

def main():
    p=argparse.ArgumentParser()
    p.add_argument("group",type=Path)
    p.add_argument("symvers",type=Path,nargs="+")
    a=p.parse_args()
    group=a.group
    original=group/"Kbuild.full"
    kbuild=group/"Kbuild"
    if not original.exists():
        original.write_bytes(kbuild.read_bytes())
    lines=original.read_text().splitlines()
    targets={l.split()[-1] for l in lines if l.startswith("obj-m += ")}
    if not targets or any(len(l.split())!=3 for l in lines if l.startswith("obj-m += ")):
        raise ValueError("Expected one target per obj-m line")
    base={line.split()[1] for path in a.symvers for line in path.read_text().splitlines() if len(line.split())>=2}
    obj={n:symbols(group/n) for n in targets if (group/n).is_file()}
    active=set(obj)
    while True:
        available=base|set().union(*(obj[n][1] for n in active))
        reduced={n for n in active if obj[n][0]<=available and not (obj[n][1]&base)}
        if reduced==active: break
        active=reduced
    kbuild.write_text("\n".join(l for l in lines if not l.startswith("obj-m += ") or l.split()[-1] in active)+"\n")
    (group/"selected-link-targets.txt").write_text("\n".join(sorted(active))+"\n")
    print(f"{group.name}: selected {len(active)} of {len(targets)} objects for strict modpost")
    if not active:
        raise SystemExit(1)
if __name__=="__main__":
    main()
