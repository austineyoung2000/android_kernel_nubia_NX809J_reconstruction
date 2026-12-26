# NX809J thermal pause, CPUCP and PMIC reporting

The offline ARM64 build uses [pinned platform sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers) with the existing WALT, SCMI and IPC logging providers. The only driver edits are in [pause.patch](qcom/cpucp/pause.patch). Stock contains two info-level CPU mask messages for pause and resume. Restoring the two log levels brought thermal_pause from two matching executable sections to three. The retry diagnostic stays at debug level. No scheduler policy, thermal limit, firmware setting or security configuration changed.

| Module | Matching stock imports | Matching executable sections |
| --- | ---: | ---: |
| thermal_pause | 34/34 | 3/3 |
| qti_dynamic_hw_trip | 16/16 | 3/3 |
| qcom_cpucp | 22/22 | 2/3 |
| cpucp_fast | 15/15 | 3/3 |
| cpucp_log | 60/60 | 1/2 |
| pmic-pon-log | 16/16 | 3/3 |

The [comparison](cpucp-results.txt) checks stock hashes, symbol versions including all three thermal_pause exports, selected module metadata, 51 named data objects and 165 data relocations. Two clean builds produced identical reports. The checker rejected the original debug-level build.

## Remaining differences

The mailbox probe initializes channel locks in pairs. Stock subtracts one from odd counts or two from even counts. The trial rounds the last index down to an even number. An arithmetic model agrees for counts 1 through 256, including both channel tables with 2 and 8 entries. Four MMIO accessors match after resolving internal addresses relative to their containing functions.

The CPUCP log name resolves to the same string at different read-only data offsets. The logging probe differs in register use. The worker has two direct calls to print_to_trace in stock and one in the trial. Host checks cover both a split message and a full buffer. Full control flow equivalence remains open. The checker pins the three differing functions for regression detection and returns 1 while executable sections differ.

## Reproduce

Use the prepared kernel and source cache described in [ZLOG.md](ZLOG.md). NX_SYSMON_REPO can point at a checkout containing the pinned commit. OBJECTS is the platform build with providers/Module.symvers. PERF is the performance directory printed by qcom/gpu.sh. Set STAGE to the directory printed below and BOOT_MODULES to the flat stock module directory.

```bash
bash nx809j/qcom/cpucp/build.sh "$OBJECTS" "$PERF"
bash nx809j/qcom/cpucp/test.sh "$STAGE"
python3 nx809j/check-cpucp.py "$BOOT_MODULES" "$STAGE" "$NX_OUT/Module.symvers" "$OBJECTS" "$PERF"
```

GCC tests compile extracted driver functions with undefined behavior sanitization. They exercise pause retry exhaustion and request reversal, SCMI success and failure, both mailbox send formats, FAST CPU filtering, log reassembly and all 256 PMIC event codes. The host uses mocked services and synthetic inputs. No real mailbox, PMIC, thermal or WALT operation was performed. These builds are for offline comparison only.

Continue with [PMIC and restart drivers](PMIC.md).
