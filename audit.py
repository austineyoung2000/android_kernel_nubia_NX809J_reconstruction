"""Read-only tree comparison. Usage: python3 audit.py STOCK_REPO CODING_BR_REPO"""
from collections import Counter
import subprocess, sys

STOCK = "0a989e2aeb3baa618d02b8787b70e398f41ccd9b"
COMMUNITY = "efee6f411184886b0fbdaf63fc9db36b3ed96036"
def inventory(repo, ref):
    output = subprocess.check_output(["git", "-C", repo, "ls-tree", "-rz", ref])
    return dict((p.decode("utf-8","surrogateescape"), meta)
                for entry in output.split(b"\0") if entry
                for meta,p in [entry.split(b"\t",1)])

a,b = inventory(sys.argv[1],STOCK), inventory(sys.argv[2],COMMUNITY)
summary=Counter()
for p in sorted(a.keys()|b.keys()):
    status = ("only-community" if p not in a else "only-zte" if p not in b else
              "same" if a[p]==b[p] else "modified")
    summary[status]+=1
    if status!="same":
        print(status,p,sep="\t")
print("ZTE",len(a),"Coding-BR",len(b),summary,file=sys.stderr)
for component in ["wlan/qcacld-3.0","wlan/qca-wifi-host-cmn","mmrm-driver","synx-kernel","zte-drivers"]:
    prefix="vendor/qcom/opensource/"+component+"/"
    print(prefix,*(sum(p.startswith(prefix) for p in t) for t in (a,b)),file=sys.stderr)
for name in "canoe.fragment nx809j_defconfig msm_mmrm.h synx_api.h synx_interop.h mem-buf.h msm_ion.h msm_dma_iommu_mapping.h qcom-iommu-util.h minidump.h hdcp_qseecom.h battery_charger.h qti-regmap-debugfs.h".split():
    print(name,*[sorted(p for p in t if p.endswith("/"+name)) for t in (a,b)],file=sys.stderr)
