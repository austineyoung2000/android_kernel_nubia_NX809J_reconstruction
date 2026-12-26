# AWP1921 userspace proc ABI correction

Reference remains the existing Pro+ 335-module dump, not verified Global
11.0.18 GB. Previous candidate in abi-eight restored the stock I2C retry
loop and matched 30/35 stock import CRCs.

Further ELF evidence:
- Probe 0x4c0–0x4d4 initializes the 32-byte chip name to "awp1921"
  including its NUL; get_ic_id 0xc34–0xc98 uses strnlen(name, 32)
  and passes that length to simple_read_from_buffer. There is no newline.
- reg_show 0x1814 points to .rodata.str1.1+0x747, the format
  "reg:0x%02x=0x%04x\n". The earlier candidate emitted
  "0x%02x:0x%04x\n". The maximum normal 31-register output is 496 bytes,
  safely fitting the candidate's 512-byte buffer.
- The new candidate preserves per-device chip identity and bounded copy
  rather than using a shared singleton. Its formatted normal output
  matches the reference. Conventional partial reads remain supported
  instead of prematurely returning EOF on a short first read.

Real compiler-produced import CRC coverage increased 30/35 -> 32/35
(memcpy and strnlen now present and exactly matching). Remaining missing
stock imports are proc_create, remove_proc_entry, sprintf. Retain safer
per-device proc_create_data and proc_remove, and bounded formatting.
The 12 additional safety/API imports remain. No extra dependency
invented, no CRC overridden. Selected metadata still differs due to
the default-off experimental parameter. Raw register writes remain
blocked. No device tree enablement, hardware binding, or flashing.

Build via NX_OUT and build.sh; it stages the original last-eight pump
source, applies the prior retry patch and this proc patch in order,
and compiles under strict ARM64 configuration. Two builds reproduced
import/export CRCs, selected metadata and executable-section hashes.
The expected register format exists in the built ELF, and a maximum
register-format length check passed. These are offline checks only.

Aggregate: 133 linked, 119 exact selected ABI, six full stock record
coverage with extras, eight partial. No other candidate changed.
Kernel .config, common Module.symvers and Image remain byte-identical.
Continue exact-Global verification using ../global-reference/README.md.
