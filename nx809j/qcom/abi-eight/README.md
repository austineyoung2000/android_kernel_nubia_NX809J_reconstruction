# Eight remaining ABI candidates — comparison only

Reference: existing 335-module Pro+ stock dump; exact NX809J Global
11.0.18 GB provenance is not established. Do not interpret this as a
Global certification. This directory adds two source patches, not
production module replacements or flash images.

- pm8941_pwrkey: restore normal long-press timer/work and FTM timing
  (750/2500 ticks at HZ=250), using the source-built kmparam provider.
  Disabled by default; explicit experimental DT property required.
  Normal power key, not resin; valid volume-up GPIO, release/deadline
  checks, hardware key-state reread and warm-reset gate; sleepable GPIO
  read; synchronized teardown. Retains existing normal driver behavior
  by default. No reset-register writes or crash path introduced.
  Stock import CRC coverage 30/48 -> 45/48, selected metadata now matches.
- awp1921: opcode inspection of stock write routine at 0x1284 and
  0x14ac–0x14bc establishes initial counter five, decrement after
  failure, loop until minus one; same 2–3 ms delay. Correct six attempts
  instead of one. Return actual transfer failure; no raw register writes
  or default binding enabled. Stock import CRC coverage unchanged 30/35.
- haptic_86938: retain devres ownership; no redundant gpio_free.
- pci_msm_drv: 201/201 import CRCs, 13/16 export CRCs, three remaining
  MSI KCFI words match, complete vendor type graphs unresolved.
- qcom_dload_mode: 33/36 imports, deliberate panic/watchdog debug
  injection not introduced.
- qcom_wdt_core: 73/74 imports, 5/6 exports. Do not stop watchdog
  petting deliberately or call an unverified persistence API.
- zte_ramdisk_reboot: 30/30 imports. 72 real compiler type trials
  (pointer and length spelling) failed to produce stock export CRC.
  See ramdisk-type-trials.tsv; no synthetic CRCs or ABI bypass.
- zte_tpd: 152/153 imports, 3/5 exports, matching KCFI on the
  two differing touch exports; preserve safer proc lifecycle.

Counts for the original 133: 133 linked, 119 exact selected ABI,
6 cover all stock records with extras, 8 held partial. Selected ABI
means import/export CRCs and selected module metadata; no claim of
identical executable bytes or hardware behavior. Table CRC fields
label stock and candidate explicitly, correcting ambiguity in the
previous report.

Reproduce with the same strict ARM64 toolchain/output, the previously
staged remaining-plan-v3 platform source, and genuine source-built
provider symvers (including kmparam). Run build.sh with NX_OUT,
NX_PWRKEY_PROVIDER_SYMVERS and the platform-stage path. The two patches
are isolated rather than applied to the default kernel build. No
manual CRC substitution, permissive CFI, or WERROR relaxation.
The type-trial table is diagnostic only, not a loadable provider.

Original .config, common Module.symvers and Image hashes unchanged:
997ad2d9c57c530214025db04034f4e8670202e92fdd73dfcab6551df8f2b052
3ed7005ce9624c0ac8e56a341e4529c3729158cd1b1f6492ad085e69c169cffe
ca0f52aeac53da6b7200aa5632982d99dc6972f97ada6bcdcc9a056db82e9ef4

Next: obtain verified Global vendor_dlkm/module set, build fingerprint,
and matching kernel source/config/type records. Repeat comparisons
before any board enablement. No on-device validation performed.
