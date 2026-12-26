# NX809J live comparison and remoteproc build

The running kernel identifies as 6.12.38-android16-OP-WILD on canoe with an Android 16 NX809J-UN vendor build dated 20260709.200831. Treat this as a mixed system. The source target stays at ZTE 6.12.23, arm64 4K. The 93 config differences include toolchain metadata and custom features. Keep signature protection, the protected module list, trimming, CFI and version checks in the reconstruction. The live config is unsuitable as a stock defconfig.

## Inventory

The capture lists 515 loaded names. The two vendor module paths give the same 305 filenames and digests. All 103 system module filenames match basenames from the local modules.order. That comparison covers names only. There are 406 distinct filenames across vendor and system.

Against the pinned Coding-BR Pro+ vendor_boot inventory in vendor.tsv, compare.py found the following.

| Files | SHA-256 result |
|---:|---|
| 213 | Exact match, including IR, IPCLite, MMRM, hardware fence and remoteproc common |
| 9 | Different, all nine names present in the loaded list |
| 2 | Multiple hashes across partitions for zram and zsmalloc |
| 111 | No file hash observed, all 111 names present in the loaded list |

The different files are msm_drm.ko, nubia_hw_version.ko, qcom_q6v5.ko, qcom_q6v5_pas.ko, repeater-qti-pmic-eusb2.ko, soc_fan.ko, synx-driver.ko, zte_led.ko and zte_misc.ko. Signing or packaging could also change a digest. A loaded name alone cannot identify which bytes were loaded. The capture shows /dev/zte_ir with mode 0660 and the ir_device label. No IR operation was tested.

The observed synx-driver.ko digest is 01b53b07f5f596a01482d5818bd7d203d6e4e388b85b140ff42548be8f084406. See [direct interface results](DEVICE-MODULES.md). Keep the pinned reference separate.

## Source build

Set NX_RPROC=1 for the optional Qualcomm build in the README. It stages qcom_common.c and qcom_tracepoints.c with their platform headers from the same pinned SM8850 mirror, using the ZTE common tree for remoteproc internals. The isolated Kbuild uses the platform Kconfig default of 10000 ms for the SSR warning timeout. The device value is unknown. Module flags select the real GLINK and SMD dependencies. Nothing is installed.

The resulting rproc_qcom_common.o matched 81 imported names, 22 exported names and 22 export CRCs against the verified reference. The phone file matches that reference by SHA-256. The object supplies both SSR notifier versions used by hardware fence and the registration version used by Synx.

| Reference consumer | Required versions matched | Outstanding providers |
|---|---:|---|
| zte_ir | 28/28 | None directly |
| ipclite | 50/50 | None directly |
| synx-driver | 105/105 | Hardware fence and remoteproc still need their own dependencies |
| msm-mmrm | 42/44 | Qualcomm clock |
| msm_hw_fence | 102/108 | Gunyah doorbell, resource manager and Qualcomm SCM |
| rproc_qcom_common | 74/82 | GLINK, GLINK SMEM, SMD and SMEM |

No resolved CRC differed. The aggregate imports.py check correctly fails with 16 outstanding requirements. These checks use the kernel symbol table and object version records. Only IR and IPCLite among these six have linked as modules. No boot, signature acceptance or functional equivalence has been demonstrated.
