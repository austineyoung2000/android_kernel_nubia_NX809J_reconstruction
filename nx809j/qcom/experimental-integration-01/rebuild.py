#!/usr/bin/env python3
"""Offline, separate-output compile of precisely the 22 non-exact selections."""
import csv, hashlib, re, shutil, subprocess, sys, os
from pathlib import Path
from collections import defaultdict
base=Path.cwd()
exp=base/'experimental-global-01'
sys.path.insert(0,str(base/'kernel/nx809j'))
from module_versions import inspect, module_metadata
core=exp/'core'
rows=list(csv.DictReader((base/'abi22/audit/inventory.tsv').open(),delimiter='\t'))
core_exports={l.split()[1] for l in (core/'Module.symvers').read_text().splitlines()}
assert (core/'.config').read_bytes()==(base/'out/.config').read_bytes()
assert (core/'Module.symvers').read_bytes()==(base/'out/Module.symvers').read_bytes()
fallback=(base/'recovery94/providers.symvers').read_text().splitlines()
records={}
groups=defaultdict(list)
for r in rows:
 p=base/r['path']
 assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256'],p
 if r['abi_grade']!='exact':groups[p.parent].append(r)
 _,ex,_=inspect(p)
 s=p.parent/'Module.symvers'
 lines=s.read_text().splitlines() if s.exists() else []
 matches={}
 for l in lines+fallback:
  cols=l.split()
  if len(cols)>=4 and Path(cols[2]).name.replace('-','_')==r['module']:
   matches.setdefault(cols[1],[]).append(l)
 for k,v in ex.items():
  if k in core_exports:continue
  found=[l for l in matches.get(k,[]) if int(l.split()[0],16)==v]
  if not found:raise RuntimeError((r['module'],k))
  if k in records:raise RuntimeError(('duplicate export',k))
  records[k]=(r['module'],found[0])
# The tables are copied from real linked .ko records corroborated by compiler symvers.
# No CRCs are replaced or invented.
(exp/'selected-providers.symvers').write_text(''.join(l+'\n' for _,l in records.values()))
def ignore(directory,names):
 return [n for n in names if n.startswith('.') or n in {'Module.symvers','modules.order','build.log','Makefile.old'} or n.endswith(('.ko','.o','.mod','.mod.c','.a','.symtypes','.symvers','.d','.log','.exit'))]
plan=[]
for idx,(src,targets) in enumerate(groups.items(),1):
 d=exp/'stages'/f'{idx:02d}-{src.name}'
 if d.exists():raise RuntimeError(f'fresh stage required: {d}')
 shutil.copytree(src,d,ignore=ignore,symlinks=True)
 k=d/'Kbuild' if (d/'Kbuild').exists() else d/'Makefile'
 content=k.read_text()
 names={r['module'] for r in targets}
 requested={r['module'] for r in targets}
 def filt(m):
  parts=m.group(2).split()
  keep=[v for v in parts if v.removesuffix('.o').replace('-','_') in names]
  for v in keep:requested.discard(v.removesuffix('.o').replace('-','_'))
  return m.group(1)+' '.join(keep) if keep else ''
 content=re.sub(r'^(obj-m\s*\+=\s*)([^\n]*)$',filt,content,flags=re.M)
 if requested:raise RuntimeError((str(k),requested))
 k.write_text(content)
 if src==base/'recovery94/fan':
  subprocess.run(['patch','--batch','--fuzz=0','-d',str(d),'-p1','-i',str(Path(__file__).resolve().with_name('fan.patch'))],check=True)
 table=d/'providers.symvers'
 table.write_text(''.join(l+'\n' for owner,l in records.values() if owner not in names))
 plan.append((src,d,targets))
with (exp/'stage-plan.tsv').open('w') as f:
 f.write('source\tstage\tmodules\n')
 for s,d,t in plan:f.write(f'{s.relative_to(base)}\t{d.relative_to(base)}\t{",".join(r["module"] for r in t)}\n')
# Compile sequential groups; make itself is parallel. Continue on individual
# failure so that all 22 receive an explicit result.
with (exp/'rebuild-results.tsv').open('w',buffering=1) as f:
 w=csv.writer(f,delimiter='\t',lineterminator='\n')
 w.writerow(['module','baseline_grade','returncode','candidate','records_equal_prior','metadata_equal_prior','sha256'])
 for src,d,targets in plan:
  cmd=['make','-C',str(base/'kernel/kernel_platform/common'),f'O={core}',f'M={d}','ARCH=arm64','LLVM=1','KBUILD_GENDWARFKSYMS_STABLE=1',f'KBUILD_EXTRA_SYMBOLS={d/"providers.symvers"}',f'-j{os.environ.get("JOBS", "9")}']
  if src==base/'next17/qti':cmd += [f'TRANSPORT={base/"restored-transport"}']
  if src==base/'out/last-eight.krCjSPFZ/tpd':
   cmd += [f'ZLOG_INCLUDE={base/"out/zlog.zjcnPg6g"}']
  cmd+=['modules']
  print('BUILD',d.name,','.join(r['module'] for r in targets),flush=True)
  with (exp/'logs'/f'{d.name}.log').open('w') as log:
   rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
  for r in targets:
   p=d/Path(r['path']).name; prior=base/r['path']
   if rc or not p.exists():w.writerow([r['module'],r['abi_grade'],rc or 1,'','','','']);continue
   a,b=inspect(prior),inspect(p)
   w.writerow([r['module'],r['abi_grade'],0,str(p.relative_to(base)),a[:2]==b[:2],module_metadata(prior)==module_metadata(p),hashlib.sha256(p.read_bytes()).hexdigest()])
