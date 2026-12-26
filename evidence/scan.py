import os,re,collections
from pathlib import Path
names=["aw86320","aw9620x","fp_goodix","ftmmod","gpio_keys_nubia","haptic_86938","nubia_hw_version","rdbg","soc_fan","zlog_common","zlog_exception","zlog_test","zte_charger_policy","zte_fingerprint","zte_imem_info","zte_ir","zte_led","zte_misc","zte_power_supply","zte_ramdisk_reboot","zte_reboot_ext","zte_sensor_sensitivity","zte_stats_info","zte_tpd"]
headers='msm_mmrm.h synx_api.h synx_interop.h mem-buf.h msm_ion.h msm_dma_iommu_mapping.h qcom-iommu-util.h minidump.h hdcp_qseecom.h battery_charger.h qti-regmap-debugfs.h'.split()
dt='vendor/qcom/proprietary/zte-devicetree/qwjujube/zte-qwjujube-overlay.dtsi'
ids=[i for l in open(dt) if 'compatible =' in l for i in re.findall('"([^"]+)"',l)]
keys=names+headers+ids
rx=re.compile(b'|'.join(re.escape(i.encode()) for i in keys))
hits=collections.defaultdict(list)
for root,dirs,fs in os.walk('.'):
 if root=='.': dirs.remove('.git')
 for f in fs:
  p=Path(root)/f
  if p.is_symlink() or not (f.endswith(('.h','.c','.rs','.mk','.bzl','.S')) or f.startswith(('Kconfig','Kbuild','Makefile'))):continue
  data=p.read_bytes()
  for i in set(rx.findall(data)):
   key=i.decode()
   if key in ids and b'"'+i+b'"' not in data:continue
   hits[key].append(str(p))
for k in keys:print(k,len(hits[k]),*sorted(hits[k])[:1])
