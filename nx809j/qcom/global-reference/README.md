# NX809J Global reference collection and comparison

The previous 335-module reference set is a Pro+ dump (see bulk README).
The 133-module reconstruction subset has 133 linked candidates, of which
119 match selected ABI, six cover the stock records with extras, and eight
are partial. A verified Global 11.0.18 GB set has not been supplied.

## Preferred reference: original Global firmware
Use the original 11.0.18 GB stock package, not a custom-ROM flash kit.
Provide vendor_dlkm and system_dlkm module trees, vendor_boot ramdisk
modules, and their modules.load/dep/aliases/blocklists, plus the
stock build fingerprint or firmware metadata. Extract from existing
images on a PC; no need to flash the phone. Original boot.img,
vendor_boot.img, vendor_dlkm.img and system_dlkm.img (if available)
are also useful. Do not upload userdata, persist, EFS or signing keys.
For a first targeted pass, the eight .ko files listed in
../abi-eight/target-eight.tsv and their exact firmware provenance suffice.

## Alternative: read-only capture from an authorized NX809J
Run from a Linux PC with adb and USB debugging enabled:

    bash collect-global.sh

Only if the phone is already rooted and normal reads fail:

    bash collect-global.sh --root

Select the correct device with ANDROID_SERIAL if several are connected.
Upload the printed .tar.gz. The collector reads fixed module directories,
kernel config (if readable), loaded-module names and selected build
properties. It does not remount, flash, root, install or load anything.
It may include identical copies from symlink aliases; the comparator
deduplicates identical bytes but refuses ambiguous same-name binaries.
A capture on RR/EvoX is useful for runtime comparison, not proof of
unmodified stock; verify against the original firmware.

## Offline comparison
Extract the outer archive and each module tar into separate subdirectories
of a new staging directory. Inspect archives before extraction; do not
follow symlinks outside the staging tree. Keep paths and partition
provenance. Use Python 3 with pyelftools and zstd CLI for .ko.zst:

    python3 compare-global.py /path/to/previous-reference /path/to/extracted-global global-vs-previous.tsv

The same tool accepts a directory of built candidates as either side.
It handles .ko, .ko.gz, .ko.xz, .ko.zst, normalizes hyphen/underscore
names, checks uncompressed ELF SHA-256, imports, exports, selected
module metadata, executable section hashes, and flags conflicting
duplicate names. Missing modules are explicitly listed; a zero exit
does not mean all modules match. An unreadable or ambiguous module
causes nonzero exit; do not interpret it as a match. No module loading
or CRC substitution. Byte-identical module files establish a match
for those files only, not firmware provenance, signature trust or
device bootability.

## Verified tests
- 335 previous reference modules compared to themselves: 335 byte-identical.
- Eight previous reference modules compared to the latest candidates:
  eight selected ABI differences, matching all previous import/export counts.
- Two distinct binaries with the same normalized module name: rejected
  as ambiguous, with nonzero exit.
- Collector tested with a simulated adb device and actual saved module
  files; outer archive contains the expected metadata and module tar.
  No physical Global phone was connected in this environment.

Neither the kernel sources nor build config nor Image was changed.
