#!/usr/bin/env python3
"""Offline stock-order and full candidate closure audit. NEVER installs modules."""
import argparse
import collections
import csv
import hashlib
import heapq
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from module_versions import inspect, module_metadata
from elftools.elf.elffile import ELFFile


def name(value):
    return Path(value).name.removesuffix(".ko").replace("-", "_")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_mod(p):
    i,e,c = inspect(p)
    m = module_metadata(p)
    with p.open("rb") as f:
        items = ELFFile(f).get_section_by_name(".modinfo").data().split(b"\0")
    info = {}
    for item in items:
        if b"=" in item:
            k,v=item.split(b"=",1)
            info.setdefault(k.decode(),[]).append(v.decode(errors="replace"))
    return dict(path=p,sha=sha(p),imports=i,exports=e,code=c,metadata=m,info=info)


def dep_names(m):
    return {name(d) for d in m["metadata"]["depends"] if d}


def load_rows(p):
    with p.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write_rows(p, fields, rows):
    with p.open("w") as f:
        w=csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def manifest(p):
    return [name(s.split()[0]) for l in p.read_text().splitlines()
            if (s:=l.strip()) and not s.startswith("#")]


def closure(roots, edges):
    result=set()
    todo=list(roots)
    while todo:
        n=todo.pop()
        if n in result: continue
        result.add(n)
        todo.extend(edges.get(n,()))
    return result


def topo(nodes, edges, priority):
    # edges[consumer] = prerequisites.
    nodes=set(nodes)
    need={n:set(edges.get(n,()))&nodes for n in nodes}
    users=collections.defaultdict(set)
    for n,ds in need.items():
        for d in ds: users[d].add(n)
    ready=[(priority.get(n,10**9),n) for n in nodes if not need[n]]
    heapq.heapify(ready)
    order=[]
    while ready:
        _,n=heapq.heappop(ready)
        order.append(n)
        for c in users[n]:
            need[c].discard(n)
            if not need[c]: heapq.heappush(ready,(priority.get(c,10**9),c))
    return order,sorted(nodes-set(order))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--stock",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--kernel-output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--pin",action="append",default=[],type=Path,help="Explicit exact candidate, verified against reference")
    p.add_argument("--prior-inventory",type=Path,help="Pin every previously selected artifact from a complete audited inventory")
    p.add_argument("--improve",action="append",default=[],type=Path,help="Explicit strictly improved ABI candidate relative to prior inventory")
    p.add_argument("--refresh-exact",action="append",default=[],type=Path,help="Rebuild a previously exact candidate for an explicitly audited source-consumer change")
    p.add_argument("--common-provider",action="append",default=[],type=Path,help="Explicit existing in-tree .ko outside vendor reference")
    p.add_argument("roots",nargs="+",type=Path)
    a=p.parse_args()
    base=a.base.resolve(); out=a.kernel_output.resolve()
    report=a.report; report.mkdir(parents=True,exist_ok=False)
    manifest_pins={
        "modules.load":"6d4da64e220693463a034e1d6984052303e7ce80",
        "modules.dep":"edf1bde47c38d8762e1ed7c444dde92095333267",
        "modules.load.recovery":"8a5ba1285472190478558a0f11b54bcf8f2c80b7",
        "modules.softdep":"188bc8dacea2ec0ba9971a4402428c4f063dfc36",
        "modules.blocklist":"311310ab73926a1a20f2c0b685186d830b633db9",
    }
    for n,pin in manifest_pins.items():
        data=(a.manifest/n).read_bytes()
        if hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()!=pin:
            raise SystemExit(f"Reference manifest does not match pinned Pro+ blob: {n}")
    stock={name(f.name):read_mod(f) for f in sorted(a.stock.glob("*.ko"))}
    if len(stock)!=335: raise SystemExit("Expected pinned 335 stock modules")
    qcom=Path(__file__).resolve().parent.parent
    targets={r["module"]:r for r in load_rows(qcom/"abi-three/results.tsv")}
    pins={}
    for rel in ("followup/target-33.tsv","next17/target-17.tsv","final-nine/target-nine.tsv","abi-three/target-eight.tsv"):
        for r in load_rows(qcom/rel):
            d=r.get("candidate_sha256","")
            if len(d)==64: pins[r["module"]]=d
    # Reference source hashes are pinned by vendor.tsv.
    expected={r["name"]:r["sha256"] for r in load_rows(qcom.parent/"vendor.tsv")}
    assert all(expected[n]==s["sha"] for n,s in stock.items())
    stock_hashes={s["sha"] for s in stock.values()}
    order_paths={str((out/line.strip()).with_suffix(".ko")) for line in (out/"modules.order").read_text().splitlines() if line.strip()}
    candidates=collections.defaultdict(dict)
    rejected=[]
    for root in a.roots:
        for f in sorted(root.rglob("*.ko")):
            n=name(f.name)
            if n not in stock or f.is_symlink(): continue
            digest=sha(f)
            if digest in stock_hashes: continue
            try:
                c=read_mod(f)
                if c["info"].get("name",[])!=[n]: raise ValueError("modinfo name mismatch")
                if not c["info"].get("vermagic"): raise ValueError("vermagic unavailable")
            except (ValueError,AttributeError,KeyError,TypeError,OSError) as e:
                rejected.append((str(f),str(e)));continue
            if digest in candidates[n]:
                old=candidates[n][digest]
                if str(f.resolve()) in order_paths and str(old["path"].resolve()) not in order_paths:
                    candidates[n][digest]=c
            else: candidates[n][digest]=c
    if a.prior_inventory:
        prior=load_rows(a.prior_inventory)
        if len(prior)!=len(stock) or {r["module"] for r in prior}!=stock.keys():
            raise SystemExit("Prior inventory must cover every reference module")
        for r in prior:
            n=r["module"]
            digest=r.get("sha256","")
            if not digest or digest not in candidates[n]:
                raise SystemExit(f"Prior selected artifact unavailable: {n}")
            pins[n]=digest
    elif a.improve or a.refresh_exact:
        raise SystemExit("--improve and --refresh-exact require --prior-inventory")
    improvements={}
    def grade_rank(c,s):
        if (c["imports"],c["exports"],c["metadata"])==(s["imports"],s["exports"],s["metadata"]):
            return 2
        if all(c["imports"].get(k)==v for k,v in s["imports"].items()) and all(c["exports"].get(k)==v for k,v in s["exports"].items()):
            return 1
        return 0
    for f in a.improve:
        n=name(f.name); digest=sha(f)
        if n not in stock or digest not in candidates[n] or n in improvements:
            raise SystemExit(f"Invalid or duplicate improvement: {f}")
        old=candidates[n][pins[n]]
        new=candidates[n][digest]
        st=stock[n]
        if grade_rank(new,st)<=grade_rank(old,st) or new["metadata"]!=st["metadata"]:
            raise SystemExit(f"Not a strict reference ABI improvement: {f}")
        improvements[n]=digest
    refreshed={}
    for f in a.refresh_exact:
        n=name(f.name); digest=sha(f)
        if n not in stock or digest not in candidates[n] or n in improvements or n in refreshed:
            raise SystemExit(f"Invalid or duplicate exact refresh: {f}")
        if grade_rank(candidates[n][pins[n]],stock[n])!=2 or grade_rank(candidates[n][digest],stock[n])!=2:
            raise SystemExit(f"Exact refresh must preserve all stock ABI and metadata: {f}")
        refreshed[n]=digest
    explicit={}
    for f in a.pin:
        n=name(f.name); digest=sha(f)
        if n not in stock or digest not in candidates[n]:
            raise SystemExit(f"Pin not in scanned candidate set: {f}")
        if n in pins and pins[n]!=digest:
            raise SystemExit(f"Pin conflicts with previous targeted artifact: {f}")
        c=candidates[n][digest]; st=stock[n]
        if (c["imports"],c["exports"],c["metadata"])!=(st["imports"],st["exports"],st["metadata"]):
            raise SystemExit(f"Explicit integration pin must be exact: {f}")
        explicit[n]=digest
    chosen={}; inventory=[]
    for n,s in stock.items():
        opts=list(candidates[n].values())
        def exact(c): return (c["imports"],c["exports"],c["metadata"])==(s["imports"],s["exports"],s["metadata"])
        def covered(c): return all(c["imports"].get(k)==v for k,v in s["imports"].items()) and all(c["exports"].get(k)==v for k,v in s["exports"].items())
        match=[c for c in opts if exact(c)]; cover=[c for c in opts if covered(c)]
        pinned=[c for c in opts if c["sha"]==pins.get(n)]
        reason="missing"; selected=None
        if n in improvements: selected=candidates[n][improvements[n]];reason="explicit-abi-improvement"
        elif n in refreshed: selected=candidates[n][refreshed[n]];reason="explicit-exact-consumer-rebuild"
        elif n in explicit: selected=candidates[n][explicit[n]];reason="explicit-exact-provider-pin"
        elif pinned: selected=pinned[0];reason="pinned-prior-candidate"
        elif n in pins: reason="pinned-artifact-unavailable"
        elif len(match)==1: selected=match[0];reason="unique-exact"
        elif len(match)>1:
            own=[c for c in match if str(c["path"].resolve()) in order_paths]
            if len(own)==1: selected=own[0];reason="in-tree-exact-candidate"
            else: reason="ambiguous-exact-builds"
        elif len(cover)==1: selected=cover[0];reason="unique-full-coverage"
        elif len(cover)>1: reason="ambiguous-full-coverage"
        elif len(opts)==1: selected=opts[0];reason="unique-partial"
        elif opts: reason="ambiguous-partial-builds"
        grade="unselected"
        if selected:
            chosen[n]=selected
            grade="exact" if exact(selected) else "full-with-extras" if covered(selected) else "partial"
        inventory.append(dict(module=n,scope_133=int(n in targets),selection=reason,abi_grade=grade,
            candidate_count=len(opts),exact_count=len(match),full_coverage_count=len(cover),
            path=str(selected["path"].resolve().relative_to(base)) if selected else "",
            signature_trailer=int(selected["path"].read_bytes().endswith(b"~Module signature appended~\n")) if selected else "",
            sha256=selected["sha"] if selected else "",vermagic=";".join(selected["info"].get("vermagic",[])) if selected else "",
            stock_sha256=s["sha"],all_candidate_hashes=";".join(sorted(c["sha"] for c in opts))))
    write_rows(report/"inventory.tsv",list(inventory[0]),inventory)
    write_rows(report/"rejected.tsv",["path","reason"],[dict(path=x,reason=y) for x,y in rejected])
    # Only vmlinux symbols are immediately available. In-tree module symbols
    # must come from their chosen .ko, not from a stale build symbol table.
    core=collections.defaultdict(list)
    core_module_exports=collections.defaultdict(dict)
    for l in (out/"Module.symvers").read_text().splitlines():
        crc,sym,provider,*_=l.split("\t")
        if provider=="vmlinux": core[sym].append(("vmlinux",int(crc,16)))
        else: core_module_exports[provider][sym]=int(crc,16)
    extras={}
    for f in a.common_provider:
        path=f.resolve()
        if str(path) not in order_paths:
            raise SystemExit(f"Common provider not in modules.order: {f}")
        n=name(path.name)
        if n in stock or n in extras: raise SystemExit(f"Common provider conflicts: {f}")
        c=read_mod(path)
        provider=str(path.relative_to(out).with_suffix(""))
        if c["exports"]!=core_module_exports[provider]:
            raise SystemExit(f"Common provider exports differ from common Module.symvers: {f}")
        extras[n]=c
    write_rows(report/"common-providers.tsv",["module","path","sha256","imports","exports","vermagic"],
       [dict(module=n,path=str(c["path"].resolve().relative_to(base)),sha256=c["sha"],imports=len(c["imports"]),exports=len(c["exports"]),vermagic=";".join(c["info"].get("vermagic",[]))) for n,c in extras.items()])
    def check_edges(modules, tag):
        providers=collections.defaultdict(list, {k:list(v) for k,v in core.items()})
        for n,c in modules.items():
            for k,v in c["exports"].items(): providers[k].append((n,v))
        issues=[]; edges={n:set() for n in modules}
        for n,c in modules.items():
            for sym,crc in sorted(c["imports"].items()):
                ps=providers.get(sym,[])
                same=[x for x in ps if x[1]==crc and x[0]!=n]
                if len(ps)>1:
                    issue="multiple-provider-owners"
                elif len(same)==1:
                    provider=same[0][0]
                    if provider!="vmlinux": edges[n].add(provider)
                    continue
                elif ps: issue="crc-mismatch-or-self"
                else: issue="missing-provider"
                issues.append(dict(module=n,symbol=sym,required_crc=f"{crc:08x}",issue=issue,providers=";".join(f"{x}={v:08x}" for x,v in ps)))
            for d in sorted(dep_names(c)):
                if d in modules: edges[n].add(d)
                else: issues.append(dict(module=n,symbol="(depends)",required_crc="",issue="dependency-module-unselected",providers=d))
        write_rows(report/f"{tag}-issues.tsv",["module","symbol","required_crc","issue","providers"],issues)
        return issues,edges
    ref_issues,ref_edges=check_edges(stock|extras,"reference-on-local-core")
    issues,edges=check_edges(chosen|extras,"candidate")
    # Parse exact pinned stock dependency and softdep manifests without
    # assuming the explicit modules.load list is a topological order.
    stockdep={}
    for l in (a.manifest/"modules.dep").read_text().splitlines():
        if not l.strip():continue
        left,right=l.split(":",1);stockdep[name(left)]={name(x) for x in right.split()}
    soft_pre=collections.defaultdict(set);soft_post=collections.defaultdict(set)
    for l in (a.manifest/"modules.softdep").read_text().splitlines():
        t=l.split()
        if not t or t[0]!="softdep":continue
        mode=None
        for x in t[2:]:
            if x in ("pre:","post:"): mode=x
            elif mode=="pre:":soft_pre[name(t[1])].add(name(x))
            elif mode=="post:":soft_post[name(t[1])].add(name(x))
    blocked={name(l.split()[1]) for l in (a.manifest/"modules.blocklist").read_text().splitlines() if l.startswith("blocklist ")}
    missing_dep_rows=[]
    for n,s in stock.items():
        missing=dep_names(s)-stockdep.get(n,set())
        if missing:missing_dep_rows.append(dict(module=n,missing_from_manifest=";".join(sorted(missing))))
    write_rows(report/"reference-manifest-differences.tsv",["module","missing_from_manifest"],missing_dep_rows)
    bootrows=[]
    for typ,file in (("normal","modules.load"),("recovery","modules.load.recovery")):
        explicit=manifest(a.manifest/file); rank={}
        for idx,n in enumerate(explicit):rank.setdefault(n,idx)
        # Expand both pre and post soft dependencies as requested by modprobe.
        ref_modules=stock|extras
        all_dep={n:stockdep.get(n,set())|dep_names(ref_modules[n])|soft_pre[n]|soft_post[n] for n in ref_modules}
        required=closure(explicit,all_dep)
        prereq={n:set(stockdep.get(n,set()))|dep_names(ref_modules[n])|soft_pre[n] if n in ref_modules else set() for n in required}
        for n in required:
            for later in soft_post[n]:
                if later in required:prereq[later].add(n)
        plan,unresolved=topo(required,prereq,rank)
        violations=[(n,d) for n in rank for d in prereq[n] if d in rank and rank[d]>rank[n]]
        write_rows(report/f"{typ}-reference-order.tsv",["position","module","explicit_rank","blocklisted","candidate_selected","all_prerequisites"],
                   [dict(position=i+1,module=n,explicit_rank=rank.get(n,""),blocklisted=int(n in blocked),candidate_selected=int(n in chosen or n in extras),all_prerequisites=";".join(sorted(prereq[n]))) for i,n in enumerate(plan)])
        write_rows(report/f"{typ}-explicit-order-inversions.tsv",["consumer","prerequisite"],[dict(consumer=n,prerequisite=d) for n,d in sorted(violations)])
        bootrows.append(dict(mode=typ,explicit_entries=len(explicit),unique_explicit=len(rank),closure=len(required),stock_missing=sorted(required-ref_modules.keys()),
            repeated_entries=len(explicit)-len(rank),blocked_explicit=sorted(set(rank)&blocked),ordering_inversions=len(violations),topological_count=len(plan),cycle_or_dependent=unresolved,
            candidate_selected_in_closure=len(required&(chosen.keys()|extras.keys())),unselected_in_closure=sorted(required-(chosen.keys()|extras.keys()))))
    # A candidate that has an unresolved symbol or a partial ABI is held;
    # propagate through the actual dependency graph. No module is promoted.
    bad={r["module"] for r in issues}|{r["module"] for r in inventory if r["abi_grade"] in ("partial","unselected")}
    while True:
        more={n for n,ds in edges.items() if ds&bad}
        if more<=bad:break
        bad|=more
    clean=(set(chosen)|set(extras))-bad
    plan,unresolved=topo(clean,edges,{})
    # Check soft dependencies independently; they are ordering requirements,
    # not proof of symbol linkage. Absent targets must not be auto-invented.
    all_selected=chosen|extras
    combined={n:set(ds) for n,ds in edges.items()}
    soft_issues=[]
    for n in all_selected:
        for d in soft_pre[n]:
            if d in all_selected: combined[n].add(d)
            else: soft_issues.append(dict(module=n,relation="pre",target=d))
        for d in soft_post[n]:
            if d in all_selected: combined[d].add(n)
            else: soft_issues.append(dict(module=n,relation="post",target=d))
    common_priority={}
    for fn in ("normal","recovery"):
        for row in load_rows(report/f"{fn}-reference-order.tsv"):
            common_priority.setdefault(row["module"],len(common_priority))
    ordered,soft_cycle=topo(all_selected,combined,common_priority)
    write_rows(report/"candidate-static-order.tsv",["position","module","classification","prerequisites"],
       [dict(position=i+1,module=n,classification="hard-edge-clear" if n in clean else "held",prerequisites=";".join(sorted(combined[n]))) for i,n in enumerate(ordered)])
    write_rows(report/"candidate-softdep-issues.tsv",["module","relation","target"],soft_issues)
    softbad=bad|{r["module"] for r in soft_issues}|set(soft_cycle)
    while True:
        more={n for n,ds in combined.items() if ds&softbad}
        if more<=softbad:break
        softbad|=more
    softclean=set(all_selected)-softbad
    for row in bootrows:
        required=set(row["unselected_in_closure"])|set(
            r["module"] for r in load_rows(report/f"{row['mode']}-reference-order.tsv"))
        row["static_clean_in_closure"]=len(required&clean)
        row["softdep_clean_in_closure"]=len(required&softclean)
        row["held_in_closure"]=sorted(required-clean)
    # Only a hypothesis: keep unchanged reference binaries for all stock
    # modules with no exact selected candidate, and compare symbols. No
    # stock binaries are copied or considered trusted by this audit.
    hypothetical={n:chosen[n] if n in chosen and next(r for r in inventory if r["module"]==n)["abi_grade"]=="exact" else st for n,st in stock.items()}
    hypot_issues,_=check_edges(hypothetical|extras,"hypothetical-exact-plus-reference")
    missing={r["module"] for r in inventory if r["abi_grade"]=="unselected"}
    stage={r["module"]:r["stage"] for r in load_rows(qcom/"bulk/inventory.tsv")}
    priority={}
    for mode in ("normal","recovery"):
        for row in load_rows(report/f"{mode}-reference-order.tsv"):
            if row["module"] not in priority:priority[row["module"]]=(mode,int(row["position"]))
    write_rows(report/"source-build-queue.tsv",["module","priority","stock_dependency_order","prior_recipe","direct_stock_dependencies"],
        [dict(module=n,priority=priority.get(n,("not-listed",0))[0],stock_dependency_order=priority.get(n,("",0))[1],prior_recipe=stage.get(n,"-"),direct_stock_dependencies=";".join(sorted(dep_names(stock[n]))))
         for n in sorted(missing,key=lambda n:({"normal":0,"recovery":1,"not-listed":2}[priority.get(n,("not-listed",0))[0]],priority.get(n,("",0))[1],n))])
    write_rows(report/"candidate-closure.tsv",["module","offline_state","prerequisites"],
        [dict(module=n,offline_state="no-unresolved-static-edge" if n in clean else "held",prerequisites=";".join(sorted(edges.get(n,set())))) for n in sorted(stock.keys()|extras.keys())])
    stats=dict(stock_modules=len(stock),scope_133=len(targets),scope_selected=sum(n in chosen for n in targets),candidate_available=sum(bool(v) for v in candidates.values()),selected=len(chosen),selection_counts=dict(collections.Counter(r["selection"] for r in inventory)),selected_abi_grades=dict(collections.Counter(r["abi_grade"] for r in inventory)),
               common_providers=len(extras),unsigned_selected=sum(not c["path"].read_bytes().endswith(b"~Module signature appended~\n") for c in chosen.values()),candidate_issues=len(issues),candidate_issue_modules=len({r["module"] for r in issues}),reference_on_local_core_issues=len(ref_issues),hypothetical_exact_plus_reference_issues=len(hypot_issues),static_no_unresolved_edge=len(clean),static_stock_candidates_no_unresolved_edge=len(clean&stock.keys()),static_cycle_or_dependents=unresolved,softdep_issues=len(soft_issues),softdep_cycle_or_dependents=soft_cycle,softdep_clean_stock_candidates=len(softclean&stock.keys()),boot=bootrows,
               note="Offline planning only. Not a load list, not Global certification, not hardware/boot validation.")
    (report/"summary.json").write_text(json.dumps(stats,indent=2)+"\n")
    print(json.dumps({k:v for k,v in stats.items() if k!="boot"},indent=2))
    for b in bootrows: print({k:v for k,v in b.items() if not isinstance(v,list)})
if __name__=="__main__": main()
