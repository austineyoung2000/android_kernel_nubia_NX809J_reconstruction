# NX809J battery limits and thermal sensors

These three ARM64 trials use the [pinned Qualcomm sources](https://github.com/LineageOS/android_kernel_qcom_sm8850/tree/4012e6925ca71bc6de5897c94d2dd68eb31c5553/drivers/thermal/qcom) without changing driver code. The external Kbuild keeps the TSENS object order from modules.bzl. It uses the existing IPC logging provider and the common kernel thermal headers. No installation, module load, trip point change or hardware write is part of the trial.

## Results against vendor_boot

| Module | Matching imports | Executable sections matching | Named data objects matching | Data relocations matching |
| --- | ---: | ---: | ---: | ---: |
| bcl_soc | 20/20 | 3/3 | 2 | 4 |
| bcl_pmic5 | 39/39 | 2/3 | 8 | 10 |
| qcom_tsens | 58/58 | 1/3 | 48 | 124 |

All three have zero exports and match the selected metadata fields. The [strict report](thermal-results.txt) returns 1 for remaining executable differences. It checks hashes from vendor.tsv before comparing ELF files. The shared comparison helper resolves named data references to initialization and exit functions as well as ordinary text. The previous sleep and remote processor reports were unchanged on retest.

### Battery depletion

The thermal input is 100 minus the battery supply capacity. The trial preserves that interpretation, including the original missing-supply and read-error behavior. Host tests cover all 101 capacity values and 520,251 combinations of depletion, threshold and hysteresis. No displayed percentage, charging policy or battery gauge code changed.

### PMIC current limits

After resolving call destinations the only different function is bcl_set_ibat. The stock instructions shift the low byte into the top byte of a signed word. The trial sign-extends it before comparing. The checker verifies the two instruction sequences, their destinations and the surrounding instructions against the pinned build. Both comparisons agree for every byte at each of the two caps. The staged C helper was tested separately for 512 signed codes. These are register conversion tests, not measurements of current on the device.

### TSENS

Ten functions in .text still differ after resolving calls. See the report for the full list. The trial includes additional bounds checks in calibration and IRQ handling. No checks were removed to force a byte match. The staged v2 conversion was exercised with every 12-bit sample valid on the first, second or third read, 16 synthetic two-point calibrations, adjacent repeated samples, three inconsistent samples and injected register errors. The low-level conversion returns zero when none of three invalid samples agree. The trial preserves this behavior. Real calibration data, sensor selection, interrupt handling and thermal mitigation remain unverified.

## Reproduction

Use the prepared kernel output and platform objects from [QUALCOMM.md](QUALCOMM.md). The default repository cache is the one populated by [the SYSMON build](ZLOG.md). Alternatively set NX_SYSMON_REPO to a local Git repository containing the pinned revision. Set THERMAL to the fresh path printed by the build and BOOT_MODULES to the flat reference directory.

```bash
bash nx809j/qcom/thermal/build.sh "$OBJECTS"
bash nx809j/qcom/thermal/test.sh "$THERMAL"
python3 nx809j/check-thermal.py "$BOOT_MODULES" "$THERMAL" "$NX_OUT/Module.symvers" "$OBJECTS"
```

Two clean builds produced identical reports. The host test extracts actual functions from the staged sources and uses GCC with undefined behavior sanitization and mock services. It does not exercise kernel concurrency or physical devices.

The [CPU, GPU and DDR cooling builds](COOLING.md) cover the frequency and bandwidth controls separately.

## Stock callback comparison

The [comparison](qcom/thermal/compare.py) checks 39 callbacks in 12 stock modules against extracted C compiled on the host with GCC and UBSan. The [report](thermal-callbacks.txt) records 7,736 matching cases. The ARM64 emulator checks module hashes against vendor.tsv and runs stock instructions with simulated kernel services. The tests compare return values, state changes and selected calls under synthetic inputs. They do not establish full module equivalence, concurrent behavior or physical mitigation.

The battery trend mock now follows the ZTE header order of stable (0), raising (1) and dropping (2). Symbolic checks previously missed the wrong numeric values. Restoring the old order causes the first bcl_soc_get_trend comparison to fail.

Across 800 QMI cooling cases, stock rejects levels above the configured maximum and caches valid changes even when offline or when transaction setup, send, wait or the remote response fails. A repeated request for the cached state skips transmission. Readback alone cannot establish that firmware applied a vote. Both tested QMI server callbacks queue work even after a simulated connection error.

Use the flat stock module directory and the four staged source roots, each containing drivers/thermal/qcom. The same root can supply all four if it contains all the pinned sources. Tested with Python packages unicorn 2.1.4 and pyelftools 0.33.

```bash
bash nx809j/qcom/thermal/compare.sh "$BOOT_MODULES" "$COOLING" "$THERMAL" "$THERMAL_CONTROL" "$QMI_THERMAL"
```

### Readback and sensor boundaries

The 914 additional cases exercise 12 current and maximum state getters, battery trip programming, PMIC interrupt notification and two QMI sensor callbacks. Getter checks cover full 64-bit output and missing private data where the driver explicitly handles it. An unchanged battery threshold leaves the enable flag untouched. Changing to INT_MAX disables evaluation, while a changed finite threshold queues work under the lock. The simulated PMIC interrupt issues one zone update and returns IRQ_HANDLED.

The sensor tests intercept qmi_ts_request in both implementations. A connected, awake read requests a refresh and returns the cached temperature even on request failure. Suspend and disconnect skip refresh. Changed thresholds are stored before submission and retained on failure. An identical pair skips submission. These tests cover the caller's decisions only. They do not simulate asynchronous sensor reports or prove wakeup timing. Removing the suspend guard in a scratch source copy caused the comparison to fail.

### Power transitions, trip programming and disconnects

The next ten callbacks add 1,598 cases. The tests compare the extracted C with the pinned ARM64 modules and assert the following outcomes independently.

- Freeze frees a positive IRQ. Restore requests a positive IRQ before initialization, selects both edges for subtype 9 and rising only otherwise, and skips initialization if registration fails. Suspend and resume perform those operations only for suspend-to-RAM. These 384 cases intercept IRQ services and chip initialization.
- Both DAC and Lite trip callbacks store the original index, call the threshold helper under the lock and increment the index even on failure. The 150 cases inject helper results and compare the forwarded temperature, index and return code. They do not access PMIC registers.
- Only the exact supply name `battery` queues evaluation across the 24 battery notifier cases. The 18 QMI power notifier cases check both initial suspend states across prepare, post and unrelated events.
- The cooling and sensor disconnect callbacks clear every connection flag for all 511 initial patterns per module across lists of zero to eight entries. These synthetic lists exercise forward traversal only. A scratch change that forced sensor flags on after disconnect failed the comparison.

Hardware IRQ delivery, asynchronous work, concurrent list changes and actual suspend cycles remain untested.

### Register writes, battery evaluation and QMI requests

The [I/O report](thermal-io.txt) adds 16,544 cases across ten functions. Together the two suites cover 49 entry points and 24,280 cases. Run the second suite with the same staged source directories and Python dependencies.

```bash
bash nx809j/qcom/thermal/compare-io.sh "$BOOT_MODULES" "$THERMAL" "$THERMAL_CONTROL" "$QMI_THERMAL"
```

The three PMIC trip setters execute their underlying helpers in both the compiled C and stock ARM64 paths. Separate direct calls exercise the helpers with a simulated held lock. The comparison includes register offsets, bytes, read/write order, cached thresholds and error results. The Lite lookup tables require the stock module's .rodata.cst32 section.

- DAC rounds down in 625 millidegree steps. A scratch mutation adding one millidegree before conversion failed at 80,624 m°C. Lite preserves bits outside the threshold field and skips hardware writes for the middle software trip.
- Gen2 revisions 1, 2, 0x100 and 0x101 retain stage 2 shutdown in the tested cases.
- Battery evaluation notifies after releasing the lock when depletion reaches or exceeds the configured threshold with monitoring enabled and a successful read. The tests include an absent zone and read errors.
- The QMI tests check trip notification, current versus threshold requests, sentinel handling, transaction setup, cancellation on send error, timeout and remote failure. The message uses a fixed synthetic sensor name.

Register access, battery services, zone notifications and QMI transport are simulated. These checks do not verify physical temperatures, firmware responses, workqueue timing or an assembled kernel.

### Battery voltage, low-battery interrupts and CPU cooling

The [limits report](thermal-limits.txt) adds 101,392 matching cases across ten functions. All three comparisons now cover 59 entry points in 125,672 cases. Run this suite with the same Python dependencies, Python 3.10 or later, and the staged source roots.

```bash
bash nx809j/qcom/thermal/compare-limits.sh "$BOOT_MODULES" "$THERMAL" "$THERMAL_CONTROL" "$COOLING"
```

The test compares the source descriptors pmih010x_data and pmh0101_data with their named counterparts in the stock module. It checks the three voltage registers, conversion steps, minimum threshold enforcement, write failures and notifier dispatch. It exercises every 8-bit status value with optional current and voltage telemetry zones absent. The CPU cases check removal and addition outside the mutex, failure handling, online vetoes and registration work. With two synthetic entries for the same CPU, the hotplug callback stops at the first match and the frequency callback queues every unregistered match.

#### Voltage conversion needs hardware confirmation

For simulated digital revisions 4 and 5, the tests cover every 8-bit and 15-bit reading respectively, with successful and failed register reads. The no-reading codes 127 and 32767 reuse the cached value on their respective paths. In the revision 5 path, the product of the raw code and 194637 wraps at 32 bits before division by 1000000. Code 22066 returns 4294 mV and 22067 returns 0 mV. Widening the multiplication in a scratch copy first diverged at 22067, returning 4295 mV.

The production conversion is unchanged. Establish the active PMIC revision and correlate raw readings with reported voltage before drawing conclusions about the device. The simulator cannot establish whether this code is reachable on NX809J hardware. No physical CPU, voltage threshold or IRQ state was changed.

### Battery current, thermal zones, QMI resets and frequency reports

The [state report](thermal-state.txt) adds 158,695 cases across ten module entry points, including three compiled copies of the shared mode helper. The four comparison reports cover 69 module entry points and 284,367 cases. Run with the same dependencies and staged sources as above.

```bash
bash nx809j/qcom/thermal/compare-state.sh "$BOOT_MODULES" "$THERMAL" "$THERMAL_CONTROL" "$QMI_THERMAL"
```

- Current reads cover every 8-bit input on simulated revisions 3 and 4 in six scaling configurations and every 16-bit input on revision 5 in the standard path. Read errors and successful reads are separate cases. Zero reuses the last reading. Changing that condition in a scratch copy failed the comparison. Revision 5 passes the sign-extended value through unsigned multiplication. For example, 0xffff returns 4294 mA in both implementations. Whether the device supplies such values is unknown.
- With IRQ 7 and the cached threshold set to 2000, an unchanged request leaves the state alone. A failed write for a changed finite threshold leaves the old threshold cached and the interrupt disabled. A successful write enables it. These are simulated register and interrupt operations with range factor 10.
- Mode changes clear initialization and reset the zone temperature and trip bounds. Disabling a zone also clears cooling targets and requests an update. The QMI trend helper reports stable strictly inside the hysteresis band when the matching instances all have equal lower and upper bounds.
- After network reset, connected cooling devices replay their stored levels. Connected sensors request a current report followed by thresholds even when the first request fails. Requests are intercepted at the helper boundary. The tests compare order and arguments for up to five list entries.
- The two LMH frequency reports match byte for byte for one to four entries. The tests simulate the clock and time conversion, using 10 ms ticks. They do not validate real CPU residency or firmware delivery.

The tests execute host-compiled C and emulated stock instructions. They do not establish the active PMIC revision or a physical battery fault.
