from pathlib import Path
import sys,csv
sys.path.insert(0,'kernel/nx809j')
from module_versions import inspect,module_metadata
from collections import Counter
stock={p.stem.replace('-','_'):p for p in Path('stock').glob('*.ko')}
targets={r['module'] for r in csv.DictReader(open('normal49/audit-final/source-build-queue.tsv'),delimiter='\t')}
groups=Counter(); lines=['module\tgrade\tstock_imports\tstock_exports\tmissing_imports\twrong_imports\textra_imports\tmissing_exports\twrong_exports\textra_exports\tmetadata_differences']
found={}
for p in sorted(Path('recovery94').glob('*/*.ko')):
 n=p.stem.replace('-','_')
 if n not in targets:continue
 if n in found:raise ValueError(n)
 found[n]=p
 a,b,_=inspect(stock[n]); x,y,_=inspect(p)
 sets=[a.keys()-x.keys(),{s for s in a.keys()&x.keys() if a[s]!=x[s]},x.keys()-a.keys(),b.keys()-y.keys(),{s for s in b.keys()&y.keys() if b[s]!=y[s]},y.keys()-b.keys()]
 grade='exact' if not any(sets) else 'full-with-extras' if not any(sets[i] for i in [0,1,3,4]) else 'partial'
 groups[grade]+=1;md1=module_metadata(stock[n]);md2=module_metadata(p)
 lines.append('\t'.join([n,grade,str(len(a)),str(len(b)),*[';'.join(sorted(s)) for s in sets],';'.join(k for k in md1 if md1[k]!=md2[k])]))
 if grade!='exact':print(n,grade,*(len(s) for s in sets))
Path('recovery94/abi.tsv').write_text('\n'.join(lines)+'\n');print(groups,'missing',sorted(targets-found.keys()))
