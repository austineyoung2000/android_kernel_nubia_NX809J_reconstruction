import sys,ast,csv,hashlib,shutil
from pathlib import Path
sys.path.insert(0,'kernel/nx809j/qcom/remaining')
from plan import *
p=Path('normal49/platform'); cfg=read_config(Path('out/.config')); cfg.update(ast.literal_eval(ast.parse((p/'configs/canoe_perf.bzl').read_text()).body[0].value)); reg=registry(p,cfg)
targets={r['module'] for r in rows(Path('kernel/nx809j/qcom/integration/source-build-queue.tsv')) if r['priority']=='normal'}
assert len(targets)==49
lines=['# SPDX-License-Identifier: GPL-2.0-only','ccflags-y += -I$(srctree) -I$(src)/include -I$(src)/include/uapi -I$(src)/arch/arm64/include','ccflags-y += -include $(src)/nx-canoe-options.h']
manifest=[]
for n in sorted(targets):
 if n=='ifas_inner':
  source=Path('kernel/nx809j/qcom/display/ifas_inner.c')
  shutil.copyfile(source,p/source.name)
  lines.append('obj-m += ifas_inner.o')
  manifest.append((n,source.name,digest(source),'local callback storage reconstruction'))
  continue
 e=reg[n]; name=e['out'].removesuffix('.ko')
 objs=[str(Path(s).with_suffix('.o')) for s in e['srcs'] if s.endswith('.c')]
 lines += [f'obj-m += {name}.o',f'{name}-y := {" ".join(objs)}']
 for s in e['srcs']: manifest.append((n,s,digest(p/s),e['registry']))
 for o in objs:
  if e.get('copts'): lines.append(f'CFLAGS_{o} += {" ".join(e["copts"])}')
 if n=='llcc_qcom': lines.append('CFLAGS_drivers/soc/qcom/llcc-qcom.o += -include $(src)/include/linux/soc/qcom/llcc-qcom.h')
(p/'Kbuild').write_text('\n'.join(lines)+'\n')
Path('normal49/source-map.tsv').write_text('module\tsource\tsha256\trecipe\n'+'\n'.join('\t'.join(x) for x in manifest)+'\n')
core={l.split()[1]:int(l.split()[0],16) for l in Path('out/Module.symvers').read_text().splitlines()}
providers={}
for r in rows(Path('integration/audit-final/inventory.tsv')):
 if not r['path'] or r['module'] in targets:continue
 f=Path(r['path']); _,ex,_=inspect(f,r['sha256'])
 for parent in f.parents:
  t=parent/'Module.symvers'
  if not t.is_file():continue
  for l in t.read_text().splitlines():
   fields=l.split()
   if len(fields)<4:continue
   crc,s,mod=fields[:3]
   if key(Path(mod).name)!=r['module'] or ex.get(s)!=int(crc,16):continue
   if s in core:continue
   if s in providers and providers[s][0].split()[:2]!=fields[:2]:raise ValueError(s)
   providers[s]=(l,str(t),r['module'])
Path('normal49/providers.symvers').write_text('\n'.join(v[0] for k,v in sorted(providers.items()))+'\n')
Path('normal49/providers.tsv').write_text('symbol\tprovider_table\tmodule\n'+'\n'.join('\t'.join([k,*v[1:]]) for k,v in sorted(providers.items()))+'\n')
print('staged',len(targets),'verified provider records',len(providers))
