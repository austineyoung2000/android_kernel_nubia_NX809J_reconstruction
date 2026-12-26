# First ARM64 source build • December 25, 2026

Built from stock tree 0a989e2aeb3baa618d02b8787b70e398f41ccd9b in a Linux scratch workspace. No firmware or device changes. No ready-to-flash package. The kernel image and module binaries are local build outputs only. No keys, raw device dumps or third-party firmware are committed.

The common kernel linked as an ARM64 4 KiB Image (6.12.23-4k) with 103 in-tree modules. The final Module.symvers contains 9,124 records with zero unversioned CRCs. An interrupted V4L2 object was recompiled before the final link. The release config was reconstructed from GKI defaults and ZTE metadata. It has not been compared against a dump from the target firmware.

## Results against Coding-BR reference binaries

| Component | Build | Matching stock requirements | Export CRCs |
|---|---|---:|---:|
| zte_ir | Linked .ko | 28/28 | No exports |
| ipclite | Linked .ko | 50/50 | 22/22 |
| msm-mmrm | Combined .o | 42/44 | 7/7 |
| synx-driver | Combined .o | 104/105 | 28/28 |
| msm_hw_fence | Combined .o | 100/108 | 22/22 |

The requirements column compares each stock module’s version table against the generated kernel symbol table and candidate exports. All resolved checksums matched. The four Qualcomm objects also matched their respective reference import and export name sets. The infrared module matched 27 imported names and all eight measured callback type identifiers. Host tests passed with ASan and UBSan. LeakSanitizer was disabled because it could not run under the workspace tracer. The collector and comparison tool were tested with synthetic ADB responses. The real device provided a permission-denied transcript only.

## Remaining dependencies

The next source targets are Qualcomm clock, remote processor notification, SCM and Gunyah providers. No dummy success paths were introduced. The comparison command returns nonzero until the dependencies are resolved.

```text
zte_ir 28 of 28 unresolved [] mismatched []
msm-mmrm 42 of 44 unresolved ['qcom_clk_crm_set_rate', 'qcom_clk_get_voltage'] mismatched []
synx-driver 104 of 105 unresolved ['qcom_register_ssr_notifier'] mismatched []
ipclite 50 of 50 unresolved [] mismatched []
msm_hw_fence 100 of 108 unresolved ['gh_dbl_read_and_clean', 'gh_dbl_rx_register', 'gh_rm_register_notifier', 'ghd_rm_get_vmid', 'ghd_rm_mem_share', 'qcom_register_ssr_notifier', 'qcom_scm_assign_mem', 'qcom_unregister_ssr_notifier'] mismatched []
```

The counts cover only these five modules. WLAN, touch, charging, fan and other peripheral integration remain separate work. Differences in firmware, toolchain, module signatures and version strings require validation before attempting a boot. Local vermagic starts with 6.12.23-4k, while the reference starts with 6.12.23-maybe-dirty-4k.

## Environment and limitations

LLVM 19.1.7, Rust 1.85.1, bindgen 0.71.1 and pahole 1.30. This differs from the Android reference toolchain. Bindgen reported warnings including opaque types and layout uncertainty. BTF generation reported multiple IDs for eight types. The final link succeeded. No release equivalence, dynamic driver behavior or hardware validation is inferred. The local incremental build used Kbuild stable DWARF versioning for affected objects and normal modpost. No CRC overrides or forced module loads.

SHA-256 digests identify this run only. Local build keys, timestamps and paths may change hashes.

```text
11f17d2b22418e407187234cf1a5943b56a06e0b5635abb02c1c59104ce240f5  Image
3ed7005ce9624c0ac8e56a341e4529c3729158cd1b1f6492ad085e69c169cffe  Module.symvers
90f2ba447248927a2bfc32b155472ce56c6fd8fc7e7a20f48be138991d86f83a  zte_ir.ko
997ad2d9c57c530214025db04034f4e8670202e92fdd73dfcab6551df8f2b052  .config
e831dcad9c547469d50fe230ee9d510ac9629a190fcb8ca817df94de17dac656  ipclite.ko
```
