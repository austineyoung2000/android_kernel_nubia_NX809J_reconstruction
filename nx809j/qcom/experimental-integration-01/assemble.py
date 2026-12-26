#!/usr/bin/env python3
"""Make a separate static-audit bundle; never installs or signs modules."""
import csv,hashlib,shutil,sys,subprocess
from pathlib import Path
base=Path.cwd()
exp=base/'experimental-global-01'
sys.path.insert(0,str(base/'kernel/nx809j'))
from module_versions import inspect,module_metadata
def rows(p):
 return list(csv.DictReader(p.open(),delimiter='\t'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
prior=rows(base/'abi22/audit/inventory.tsv')
rebuild={r['module']:r for r in rows(exp/'rebuild-results.tsv')}
assert len(rebuild)==22 and set(rebuild)=={r['module'] for r in prior if r['abi_grade']!='exact'}
assert all(r['returncode']=='0' and r['metadata_equal_prior']=='True' for r in rebuild.values())
bundle=exp/'candidate-set'
bundle.mkdir()
mods=bundle/'modules'; mods.mkdir()
stock={p.stem.replace('-','_'):p for p in (base/'stock').glob('*.ko')}
fields=['module','baseline_grade','selection','prior_sha256','experimental_sha256','prior_missing_imports','experimental_missing_imports','prior_wrong_imports','experimental_wrong_imports','prior_missing_exports','experimental_missing_exports','prior_wrong_exports','experimental_wrong_exports','metadata_equal_prior','new_matching_imports','new_matching_exports','new_extra_imports','removed_extra_imports']
with (exp/'comparison.tsv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n');w.writeheader()
 for r in prior:
  n=r['module']; old=base/r['path']; p=old
  if n in rebuild:
   b=rebuild[n]; p=base/b['candidate'];assert sha(p)==b['sha256']
   si,se,_=inspect(stock[n]); oi,oe,_=inspect(old); ni,ne,_=inspect(p)
   def matched(ref,got):return {k for k,v in ref.items() if got.get(k)==v}
   def wrong(ref,got):return {k for k in ref.keys()&got.keys() if ref[k]!=got[k]}
   # Do not accept even a same-grade candidate that loses any previously correct CRC.
   assert matched(si,oi)<=matched(si,ni) and matched(se,oe)<=matched(se,ne)
   assert module_metadata(old)==module_metadata(p)
   if n!='soc_fan':assert (oi,oe)==(ni,ne)
   else:assert matched(si,ni)-matched(si,oi)=={'of_get_property','regulator_is_enabled'} and oe==ne
   w.writerow(dict(module=n,baseline_grade=r['abi_grade'],selection='isolated-rebuild' if n!='soc_fan' else 'isolated-source-improvement',prior_sha256=sha(old),experimental_sha256=sha(p),prior_missing_imports=len(si.keys()-oi.keys()),experimental_missing_imports=len(si.keys()-ni.keys()),prior_wrong_imports=len(wrong(si,oi)),experimental_wrong_imports=len(wrong(si,ni)),prior_missing_exports=len(se.keys()-oe.keys()),experimental_missing_exports=len(se.keys()-ne.keys()),prior_wrong_exports=len(wrong(se,oe)),experimental_wrong_exports=len(wrong(se,ne)),metadata_equal_prior=True,new_matching_imports=';'.join(sorted(matched(si,ni)-matched(si,oi))),new_matching_exports=';'.join(sorted(matched(se,ne)-matched(se,oe))),new_extra_imports=';'.join(sorted((ni.keys()-si.keys())-(oi.keys()-si.keys()))),removed_extra_imports=';'.join(sorted((oi.keys()-si.keys())-(ni.keys()-si.keys())))))
  else:assert sha(p)==r['sha256']
  dest=mods/p.name; assert not dest.exists(); shutil.copy2(p,dest)
  r['path']=str(dest.relative_to(base));r['sha256']=sha(dest)
with (exp/'candidate-pins.tsv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(prior[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(prior)
for rel,out in [('arch/arm64/boot/Image','Image'),('.config','kernel.config'),('Module.symvers','Module.symvers')]:
 shutil.copy2(exp/'core'/rel,bundle/out)
assert len(list(mods.glob('*.ko')))==335
subprocess.run([sys.executable,str(base/'kernel/nx809j/qcom/integration/audit.py'),'--base',str(base),'--stock',str(base/'stock'),'--manifest',str(base/'integration/reference-manifests'),'--kernel-output',str(exp/'core'),'--report',str(exp/'audit'),'--prior-inventory',str(exp/'candidate-pins.tsv'),'--common-provider',str(exp/'core/net/rfkill/rfkill.ko'),'--common-provider',str(exp/'core/lib/crypto/libarc4.ko'),str(mods)],check=True)
for rel in ['net/rfkill/rfkill.ko','lib/crypto/libarc4.ko']:
 shutil.copy2(exp/'core'/rel,mods/Path(rel).name)
