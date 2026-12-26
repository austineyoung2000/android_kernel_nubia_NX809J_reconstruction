#!/usr/bin/env bash
# Run on the host with one authorized NX809J selected through adb.
set -euo pipefail
umask 077
command -v adb >/dev/null
device=$(adb shell getprop ro.product.device | tr -d '\r')
model=$(adb shell getprop ro.product.model | tr -d '\r')
case "$device $model" in *NX809J*|*nx809j*) ;; *) echo "Expected an NX809J, got $device $model" >&2; exit 1;; esac
dest=$(mktemp -d "$PWD/nx809j-evidence.XXXXXXXX")
echo "Host output: $dest"
adb shell -T sh >"$dest/build.txt" <<'DEVICE'
uname -r
cat /proc/version
for p in ro.product.device ro.board.platform ro.vendor.build.fingerprint ro.build.id; do
    echo "$p=$(getprop "$p")"
done
DEVICE
# Use stdin to avoid interpolating any device output into shell commands.
shell=(adb shell -T sh)
if [[ ${1:-} == --root ]]; then shell=(adb shell -T su -c sh); fi
"${shell[@]}" >"$dest/modules.txt" 2>"$dest/access.log" <<'DEVICE'
seen=" "
echo 'Loaded module names'
cut -d' ' -f1 /proc/modules | sort
for d in /vendor_dlkm/lib/modules /odm_dlkm/lib/modules /system_dlkm/lib/modules /vendor/lib/modules /odm/lib/modules /system/lib/modules /lib/modules; do
    [ -d "$d" ] || continue
    real=$(readlink -f "$d" 2>/dev/null || echo "$d")
    case "$seen" in *" $real "*) continue;; esac
    seen="$seen$real "
    echo "Directory $d"
    for f in "$d"/modules.load* "$d"/modules.dep "$d"/modules.blocklist; do
        [ -f "$f" ] || continue
        echo "File $f"
        cat "$f"
    done
    # Even when SELinux denies file reads, retain visible basenames.
    for entry in "$d"/*.ko*; do
        case "$entry" in *'*'*) continue;; esac
        echo "Visible $entry"
    done
    find "$d"/ -type f \( -name '*.ko' -o -name '*.ko.xz' -o -name '*.ko.zst' -o -name '*.ko.gz' \) -exec sha256sum {} +
done
echo 'IR binding'
for f in /sys/bus/spi/devices/*/modalias; do
    [ -r "$f" ] || continue
    echo "$f $(cat "$f")"
    readlink -f "${f%/*}/driver" || :
done
ls -lZ /dev/zte_ir 2>/dev/null || :
DEVICE
if ! grep -Eq '^[0-9a-fA-F]{64}[[:space:]]' "$dest/modules.txt"; then
    echo "No module hashes obtained. Check $dest/access.log." >&2
    echo 'If the phone already has root, rerun with --root and allow Shell.' >&2
fi
if "${shell[@]}" >"$dest/config.gz" <<'DEVICE'
cat /proc/config.gz
DEVICE
then
    gzip -t "$dest/config.gz" || { echo 'Invalid config.gz, saving partial evidence' >&2; rm -f "$dest/config.gz"; }
else
    rm -f "$dest/config.gz"
    echo 'Kernel config unavailable. Try --root if already rooted.' >&2
fi
tar -czf "$dest.tar.gz" -C "$dest" .
echo "Share $dest.tar.gz"
