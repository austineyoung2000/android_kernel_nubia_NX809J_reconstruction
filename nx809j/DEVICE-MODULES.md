# NX809J-UN vendor 20260709.200831

All nine files match the earlier vendor_dlkm inventory by SHA-256. All report 6.12.23-maybe-dirty-4k. These results describe files on disk. The running OP-WILD kernel and the original ZTE build remain separate.

| Module | Required versions supplied by this build | Export count on device | Version tables vs Coding-BR |
|---|---:|---:|---|
| msm_drm | 645/766 | 35 | Same |
| nubia_hw_version | 25/25 | 5 | Same |
| qcom_q6v5 | 39/47 | 13 | Same |
| qcom_q6v5_pas | 116/142 | 1 | Same |
| repeater-qti-pmic-eusb2 | 24/24 | 0 | 20 fewer requirements and 3 fewer exports |
| soc_fan | 41/41 | 0 | Same |
| synx-driver | 105/105 | 28 | Same |
| zte_led | 59/62 | 0 | Same |
| zte_misc | 24/24 | 3 | Three fewer requirements |

The counts include module_layout. No resolved version disagreed. Coverage measures dependencies only. It does not mean the listed drivers were built. Only nubia_hw_version and qcom_q6v5_pas had identical executable section bytes to the reference. Data and relocations can still differ.

## Build changes

The optional USB build uses the same pinned Qualcomm platform mirror as remoteproc. It omits one newer optional lookup helper absent from the verified repeater.ko. The first build with the extra export failed the comparison. Both modules now link through modpost. The core matches all 18 required versions and seven exports against the reference whose digest matched the phone. The PMIC module matches the phone directly. The older reference has three tuning exports absent from this firmware. No extra controls were added.

The source Synx object matches the phone's 104 imported function/data names and 28 export names and CRCs. Its executable sections differ between phone and reference. Hardware fence and remoteproc dependencies still block a fully linked stack. zte_misc on the phone omits of_find_node_opts_by_path, of_property_read_string and strstr. Avoid assuming equivalent board selection logic.

## Reproduction

Use the full build and reference setup in README.md. DEVICE_DIR contains the nine local files named in 20260709.sha256. NX_REFERENCES must include their pinned counterparts plus repeater.ko and the earlier Qualcomm references. Keep both directories outside the repository.

```bash
NX_USB=1 NX_RPROC=1 bash nx809j/qcom/build.sh
# Use the Objects path printed above for OBJECTS.
python3 nx809j/check-device.py "$DEVICE_DIR" "$NX_REFERENCES" "$NX_OUT/Module.symvers" "$OBJECTS"
```

The command checks the input hashes, Synx interface and both USB modules. Other rows are diagnostic. An intentionally substituted reference file failed the digest check. No module was loaded. Local keys do not prove OEM signature acceptance. USB operation, charging, suspend and recovery remain untested.
