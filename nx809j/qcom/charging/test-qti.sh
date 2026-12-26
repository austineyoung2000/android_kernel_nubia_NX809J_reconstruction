#!/usr/bin/env bash
# Exercise the staged handlers without kernel or charger access.
set -euo pipefail
stage=$(realpath "${1:?Pass qti.sh output directory}")
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed -n -e '/^enum battery_property_id {/,/^};/p' -e '/^enum usb_property_id {/,/^};/p' \
    "$stage/qti_battery_charger.c" >"$tmp/ids.h"
sed -n -e '/^static int zte_battery_psy_get_prop(/,/^static struct zte_misc_ops screen_on_node = /{ /^static struct zte_misc_ops/!p; }' \
    -e '/^static void nx_stop_supplies(/,/^}/p' "$stage/qti.h" >"$tmp/handlers.h"
cc -std=c11 -O2 -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" -I"$stage" "$here/test-qti.c" -o "$tmp/check"
"$tmp/check"
