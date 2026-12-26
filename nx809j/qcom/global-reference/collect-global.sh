#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on a host with adb and an authorized NX809J. Read only.
set -euo pipefail
umask 077
command -v adb >/dev/null
case "${1:-}" in
  "") root=0 ;;
  --root) root=1 ;;
  *) echo "Usage: $0 [--root]" >&2; exit 2 ;;
esac
dest=$(mktemp -d "$PWD/NX809J-global-reference.XXXXXXXX")
read_device() {
    if (( root )); then
        adb exec-out "su -c '$1'"
    else
        adb exec-out "$1"
    fi
}
adb shell -T sh >"$dest/build.txt" <<'DEVICE'
for p in ro.product.device ro.product.model ro.board.platform ro.build.fingerprint ro.vendor.build.fingerprint ro.build.display.id ro.build.version.incremental ro.vendor.build.version.incremental ro.build.version.release ro.build.version.security_patch ro.boot.slot_suffix; do
    printf '%s=%s\n' "$p" "$(getprop "$p")"
done
uname -r
cat /proc/version
DEVICE
tr -d '\r' <"$dest/build.txt" >"$dest/build.clean"
mv "$dest/build.clean" "$dest/build.txt"
if ! grep -Eiq '^ro.product.(device|model)=.*NX809J' "$dest/build.txt"; then
    echo "Expected NX809J; see $dest/build.txt" >&2; exit 1
fi
echo "Collecting on-device files (no flash, mount changes, or module loading)."
if read_device 'cat /proc/config.gz' >"$dest/config.gz" 2>>"$dest/access.log" && gzip -t "$dest/config.gz" 2>/dev/null; then
    :
else
    rm -f "$dest/config.gz"
    echo "Kernel config unavailable" >>"$dest/access.log"
fi
read_device 'cat /proc/modules' >"$dest/loaded-modules.txt" 2>>"$dest/access.log" || :
success=0
for path in /vendor_dlkm/lib/modules /odm_dlkm/lib/modules /system_dlkm/lib/modules /vendor/lib/modules /odm/lib/modules /system/lib/modules /lib/modules; do
    name=${path#/}; name=${name//\//_}
    # Each fixed directory is archived independently. Preserve manifests,
    # signatures, relative layout, and compressed modules exactly.
    if read_device "tar -C $path -cf - ." >"$dest/$name.tar" 2>>"$dest/access.log" &&
             tar -tf "$dest/$name.tar" >"$dest/$name.list" 2>>"$dest/access.log" &&
             grep -Eq '\.ko(\.(gz|xz|zst))?$' "$dest/$name.list"; then
        success=$((success+1))
    else
        rm -f "$dest/$name.tar" "$dest/$name.list"
        echo "Not accessible or empty: $path" >>"$dest/access.log"
    fi
done
if (( success == 0 )); then
    echo "No module archives obtained; see $dest/access.log. Supply the stock firmware package/extracted modules instead." >&2
    exit 1
fi
(cd "$dest"; sha256sum build.txt *.tar >SHA256SUMS)
tar -czf "$dest.tar.gz" -C "$dest" .
echo "Upload $dest.tar.gz"
echo "IMPORTANT: Capture from verified Global stock if possible. A custom-ROM capture is labeled as such by build.txt and is not an OEM stock baseline by itself."
