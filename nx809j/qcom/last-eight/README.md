# NX809J last-eight offline comparison

Baseline: reconstruction eb3f263e0aa5017fb8191b327692a52702b46ff9.
All 133 selected modules now have linked comparison candidates (119 exact selected ABI, 6 full stock record coverage with extras, 8 partial). This is **not** a complete stock-equivalent kernel or flashable set. The stock reference is the previous 335-module Pro+ dump, not independently verified as Global 11.0.18 GB.

## AWP1921 (new source, experimental, default binding off)

Reconstructed typed C directly from the local stock ELF SHA256 7574edbb00eb8bf3fa812a950796e5acd3b266661ebb5c0dab320e370de4d101. No vendor binary or stock CRC table was included. Evidence:
- probe 0x46c–0x4dc: 16-bit chip ID read from 0x1e; known Rev A is 0x5081. Refuse unknown revisions.
- 0xaa8 read: one-byte register, two-byte big-endian response; six attempts, 2–3ms retry delay. Require two transferred messages (stock accepts nonnegative partial transfer; hardened).
- 0x1248 write: one register byte plus two big-endian value bytes; one transfer, 2–3ms delay on error.
- 0x95c enable: GPIO power-en, if stopped reset 0x01=0x5283 and wait 10ms plus 450–500ms; 0x13=0x401f; 0x14=2|(speed<<2); 0x15=freq; 0x06=4 to start, 0x06=8 to stop and power GPIO low.
- 0x5cc initializes speed=24, freq=4; 0x108c converts numeric speed approximately 3/10 and high/mid/low=24/20/18; 0x1640 clamps frequency to u16. No unverified board limits claimed.
- 0x828 polls 0x14, 0x15, 0x02; bit 5 of status triggers recovery; 15000 jiffies between checks (CONFIG_HZ=250 here). 0x710 IRQ reads status and 31-register diagnostic range. GPIO properties irq-gpio and power-en; IRQ flags 0x2002.
- Stock singleton proc names /proc/driver/micropump/{icid,enable,speed,freq,reg}, I2C alias awp1921 and compatible zte,awp1921.

Deliberate differences: default hardware binding disabled; do not enable for production. Unknown ID fails instead of proceeding; require successful transfers, explicit IRQ direction, lock state transitions, avoid self-cancel deadlock, stop on communication error, power down on shutdown/remove, paired GPIO/IRQ and proc teardown. Raw register writes are blocked pending board limits, reads restricted to root raw-I/O privilege and powered state. Proc creation uses per-device data and removal uses proc_remove. Original verbose unsafe concatenated debug strings not reproduced. The 30/35 import CRCs match; five omitted stock imports and 12 additional safety/API imports are listed in target-eight.tsv. No on-device tests, flow/speed/thermal measurement, or authorization to enable any experimental hardware flag. The ordinary device tree and production build remain unmodified.

## TPD

The older original ZTE header from CircleCashTeam/android_kernel_zte_sm8350 at fdc993de7d76aa33b396ec291646d137536232e6, drivers/vendor/common/touchscreen/tpd_sys.h, declares void tpd_touch_press(struct input_dev *, u16, u16, u16, u8, u8) and void tpd_touch_release(struct input_dev *, u16). The same repository drivers/input/touchscreen/tpd_ufp_mac.c declares int ufp_notifier_cb(int in_lp). Offline isolated compiler signature probe (not part of any driver) produced KCFI words 73b3656d, db725fb0, cdde824b, identical to the three stock entry prefixes respectively. Corrected the reconstructed extern signatures and typed call in syna_dev_free_input_events. Replaced the single simple UFP assembly implementation with its actual C behavior (call change_tp_state(in_lp != 0), return 0), exporting from that translation unit. Compiler-derived UFP CRC c10db7d3 matches stock; no substituted CRC. Press/release type trials with full and opaque input_dev graph do not converge on the stock CRC and remain held. 152/153 imports, 3/5 exports, selected metadata match. No runtime validation of touch, gesture, UDC or lifetime assumptions.

## Other six holds

- PCI: all three discrepant MSI KCFI entry types match; DWARF type graph differs, no change.
- Power key: stock zte_set_timer uses socinfo_get_ftm_flag and 750/2500 jiffies (3s/10s at HZ=250). Older ZTE source confirms factory/normal reset timers. No timer or reset-policy changes without actual board validation; existing alias set already exact, dependency missing.
- Download mode: stock three remaining imports are tied to deliberate crash/watchdog test mode; don't reintroduce.
- Watchdog: no safe replacement for intentional pet-stop trigger or bark-context NVMEM dependency established.
- RAMdisk: full import record coverage, unresolved persistence export CRC; no guessed type/CRC.
- Haptic: retain devres ownership and safe teardown rather than stock double-free risk.

## Reproducibility

build.sh takes the **unmodified prior final-nine patched TPD source stage**, its actual matching ZLOG source-built provider directory, NX_OUT and NX_TPD_PROVIDER_SYMVERS (same prior genuine tables). It copies only recorded source paths, applies the incremental patch, and compiles both candidates independently. Both isolated builds repeated selected CRC and metadata results. CONFIG_WERROR=y, non-permissive CFI, no modpost bypass. Common Image, .config, Module.symvers unchanged (same SHA256 as prior final-nine README). No binaries or type-only diagnostic module committed. No flashing or module insertion performed.
