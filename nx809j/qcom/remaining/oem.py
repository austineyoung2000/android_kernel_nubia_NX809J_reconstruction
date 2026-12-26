#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Isolated assessment of the newer, explicitly experimental OEM reconstruction."""
import argparse,csv,hashlib,re,subprocess,sys
from pathlib import Path
from plan import NX, key, rows
from check_objects import symbols
sys.path.insert(0,str(NX))
from module_versions import inspect,module_metadata
REV="fddb80c06ad6b9d1b972026d1d0711d82030f191"
TREE="kernel_development/drivers/reconstructed"
HOLD={"zte_tpd"}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["stage","select","report"])
    p.add_argument("root",type=Path)
    p.add_argument("--repo",type=Path)
    p.add_argument("--panel",type=Path)
    p.add_argument("--stock",type=Path)
    p.add_argument("--symvers",type=Path,nargs="*",default=[])
    a=p.parse_args()
    root=a.root.resolve()
    incomplete={r["module"] for r in rows(NX/"qcom/bulk/inventory.tsv") if r["stage"]=="-"}
    refs={key(r["file"]):r for r in rows(NX/"vendor.tsv")}
    if a.mode=="stage":
        if a.repo is None or a.panel is None or a.stock is None:
            p.error("Stage needs the pinned Git repository, panel provider source and stock reference")
        root.mkdir()
        source=REV+":"+TREE
        paths=subprocess.check_output(["git","-C",str(a.repo),"ls-tree","-r","--name-only",source],text=True).splitlines()
        selected=[f for f in paths if f.split("/")[0] in incomplete|{"zlog_common","zlog_exception"}
                  and (f.endswith((".c",".h","/Makefile","/STATUS.md","/README.md")) or Path(f).name=="COPYING")
                  and "/tests/" not in f]
        with subprocess.Popen(["git","-C",str(a.repo),"archive",source,*selected],stdout=subprocess.PIPE) as proc:
            subprocess.run(["tar","-xf","-","-C",str(root)],stdin=proc.stdout,check=True)
            proc.stdout.close()
            if proc.wait(): raise SystemExit("OEM source archive failed")
        with (root/"source-hashes.tsv").open("w") as f:
            for path in sorted(selected):
                f.write(hashlib.sha256((root/path).read_bytes()).hexdigest()+"\t"+path+"\n")
        dirs=sorted(d.name for d in root.iterdir() if d.is_dir() and d.name not in HOLD)
        (root/"Kbuild").write_text("".join(f"obj-m += {n}/\n" for n in dirs))
        for n in ("fp_goodix","zte_fingerprint"):
            with (root/n/"Makefile").open("a") as f:
                f.write(f"\nccflags-y += -I{a.panel.resolve()}/include -DCONFIG_QCOM_PANEL_EVENT_NOTIFIER_MODULE=1\n")
        # The published source names an enum member absent in the pinned header.
        # Stock .text at 0x13a8 supplies w1=3 to panel_event_notifier_register.
        fp=refs["zte_fingerprint"]
        if hashlib.sha256((a.stock/fp["file"]).read_bytes()).hexdigest()!=fp["sha256"]:
            raise SystemExit("Unexpected fingerprint reference")
        source=root/"zte_fingerprint/zte_fingerprint.c"
        original=source.read_text()
        token="PANEL_EVENT_NOTIFIER_CLIENT_OTHER"
        if original.count(token)!=1:raise SystemExit("Unexpected fingerprint source")
        source.write_text(original.replace(token,"(enum panel_event_notifier_client)3 /* stock AArch64 call: w1 = 3 */"))
        print("OEM source candidates:",len(dirs)+len(HOLD), "with held TPD and no prebuilt objects or reference symvers imported")
    elif a.mode=="select":
        if not a.symvers:p.error("Built provider symbol tables required")
        original=root/"Kbuild.full"
        if not original.exists():original.write_bytes((root/"Kbuild").read_bytes())
        names={l.split()[-1].rstrip("/") for l in original.read_text().splitlines() if l.startswith("obj-m += ")}
        base={l.split()[1] for path in a.symvers for l in path.read_text().splitlines() if len(l.split())>=2}
        obj={n:symbols(root/n/(n+".o")) for n in names if (root/n/(n+".o")).is_file()}
        active=set(obj)
        while True:
            available=base|set().union(*(obj[n][1] for n in active))
            new={n for n in active if obj[n][0]<=available and not(obj[n][1]&base)}
            if new==active:break
            active=new
        (root/"Kbuild").write_text("".join(f"obj-m += {n}/\n" for n in sorted(active)))
        print("Strict-link OEM subset:",len(active),"Blocked compiled:",sorted(set(obj)-active))
        if not active:raise SystemExit(1)
    else:
        if a.stock is None:p.error("Stock reference modules required")
        with (root/"oem-results.tsv").open("w") as f:
            w=csv.writer(f,delimiter="\t",lineterminator="\n")
            w.writerow(["module","classification","state","stock_imports","built_imports","import_crc_match","stock_exports","built_exports","export_crc_match","metadata_match","code_hash_match","abi_match","upstream_status"])
            for d in sorted(root.iterdir()):
                n=d.name
                if not d.is_dir() or n not in refs or not (d/"STATUS.md").exists():continue
                r=refs[n];ko=d/(n+".ko");obj=d/(n+".o")
                state="linked-reconstruction" if ko.is_file() else "relocatable-reconstruction" if obj.is_file() else "held-compiler-flags" if n in HOLD else "compile-not-complete"
                status=next((l.strip() for l in (d/"STATUS.md").read_text().splitlines() if re.match(r'(Estado:|Status:)',l.strip(),re.I)),"see source STATUS.md")
                counts=["-"]*9
                if ko.is_file():
                    old=inspect(a.stock/r["file"],r["sha256"]);new=inspect(ko);meta=module_metadata(a.stock/r["file"])==module_metadata(ko)
                    counts=[len(old[0]),len(new[0]),int(old[0]==new[0]),len(old[1]),len(new[1]),int(old[1]==new[1]),int(meta),int(old[2]==new[2]),int(old[:2]==new[:2] and meta)]
                w.writerow([n,"remaining" if n in incomplete else "earlier-provider",state,*counts,status])
if __name__=="__main__":main()
