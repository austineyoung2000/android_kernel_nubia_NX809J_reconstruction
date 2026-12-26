#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Report actual ARM64 objects and strong undefined symbols without bypassing modpost."""
import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from elftools.elf.elffile import ELFFile
from plan import NX, COMMON, key, rows
sys.path.insert(0, str(NX))
from module_versions import inspect, module_metadata

def symbols(path):
    with path.open("rb") as f:
        e = ELFFile(f)
        if e["e_machine"] != "EM_AARCH64" or e["e_type"] != "ET_REL" or not e.little_endian:
            raise ValueError(f"Not an ARM64 relocatable: {path}")
        syms = list(e.get_section_by_name(".symtab").iter_symbols())
        und = {s.name for s in syms if s.name and s["st_shndx"] == "SHN_UNDEF"
               and s["st_info"]["bind"] == "STB_GLOBAL" and s.name != "__this_module"}
        exports = {s.name.removeprefix("__export_symbol_") for s in syms if s.name.startswith("__export_symbol_")}
        return und, exports

def write(path, header, data):
    with path.open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(data)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("plan", type=Path)
    p.add_argument("stock", type=Path)
    p.add_argument("kernel_out", type=Path)
    p.add_argument("--objects",type=Path,help="Separate staged object directory, if different from plan")
    p.add_argument("--symvers",type=Path,nargs="*",default=[],help="Additional built provider symbol tables")
    a=p.parse_args()
    root=a.objects or a.plan
    ref={key(r["file"]):r for r in rows(NX/"vendor.tsv")}
    known=defaultdict(set)
    stock_tables={}
    for n,r in ref.items():
        tables=inspect(a.stock/r["file"],r["sha256"])
        stock_tables[n]=tables
        for s in tables[1]:
            known[s].add(n)
    common={l.split()[1] for path in [a.kernel_out/"Module.symvers",*a.symvers]
            for l in path.read_text().splitlines() if len(l.split())>=2}
    objects={}
    states={}
    linked=[]
    def compare(n,path):
        old=stock_tables[n]; new=inspect(path)
        imp_shared=old[0].keys()&new[0].keys(); exp_shared=old[1].keys()&new[1].keys()
        meta=module_metadata(path)==module_metadata(a.stock/ref[n]["file"])
        same=old[:2]==new[:2] and meta
        linked.append((n,len(old[0]),len(new[0]),len(imp_shared),
                       sum(old[0][k]==new[0][k] for k in imp_shared),
                       len(old[1]),len(new[1]),len(exp_shared),
                       sum(old[1][k]==new[1][k] for k in exp_shared),int(meta),int(old[2]==new[2]),int(same)))
        return same
    for row in rows(a.plan/"remaining.tsv"):
        n=row["module"]; stem=ref[n]["file"].removesuffix(".ko")
        group="platform" if row["status"]=="platform-candidate" else "secure" if row["status"]=="secure-source-mapped" else ""
        if n in COMMON:
            path=a.kernel_out/(COMMON[n][1]+".ko")
            states[n]="linked-common" if path.is_file() else "missing-common"
            if path.is_file():
                states[n]+="-stock-abi-match" if compare(n,path) else "-stock-abi-differs"
            continue
        if not group:
            states[n]=row["status"]; continue
        obj=root/group/(stem+".o"); ko=root/group/(stem+".ko")
        states[n]="linked-candidate" if ko.is_file() else "relocatable" if obj.is_file() else "compile-not-complete"
        if ko.is_file():
            states[n]+="-stock-abi-match" if compare(n,ko) else "-stock-abi-differs"
        if obj.is_file():
            objects[n]=symbols(obj)
    available=common | set().union(*(exp for _,exp in objects.values()))
    provider_queue=Counter(); unresolved=[]
    for n,(und,exp) in sorted(objects.items()):
        for s in sorted(und-available):
            providers=sorted(known.get(s,()))
            for prov in providers: provider_queue[prov]+=1
            unresolved.append((n,s,",".join(providers) or "-"))
    result=[]
    for n,state in sorted(states.items()):
        old=stock_tables[n]
        if n in objects:
            und,exp=objects[n]
            result.append((n,state,len(und),len(exp),len(old[0].keys()&und),len(old[1].keys()&exp),len(und-available)))
        else:
            result.append((n,state,"-","-","-","-","-"))
    write(a.plan/"object-results.tsv",("module","state","strong_undefined","candidate_exports",
        "stock_import_names_shared","stock_export_names_shared","unresolved_symbol_names"),result)
    write(a.plan/"unresolved.tsv",("consumer","symbol","stock_providers"),unresolved)
    write(a.plan/"provider-queue.tsv",("stock_provider","unresolved_consumer_symbol_links"),provider_queue.most_common())
    write(a.plan/"linked-abi.tsv",("module","stock_imports","built_imports","shared_imports","matching_import_crcs",
          "stock_exports","built_exports","shared_exports","matching_export_crcs","metadata_match","code_hash_match","abi_match"),linked)
    print("Module states:",dict(Counter(states.values())))
    print("Missing strong symbol references:",len(unresolved), "unique:",len({r[1] for r in unresolved}))
    print("Most frequent stock providers:",provider_queue.most_common(12))
    print("Symbol-name planning report only; no external CRC/linkage or runtime claims.")
if __name__=="__main__":
    main()
