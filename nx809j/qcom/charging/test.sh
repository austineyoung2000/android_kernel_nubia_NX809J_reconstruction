#!/usr/bin/env bash
# Extract the staged helpers into a host-only test with mock power supplies.
set -euo pipefail
stage=$(realpath "${1:?Pass the compare.sh stage}")
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed -n -e '/^struct zte_power_supply \*zte_power_supply_get_by_name(/,/^}/p' \
    -e '/^void zte_power_supply_put(/,/^}/p' \
    -e '/^struct zte_power_supply \*zte_power_supply_get_by_phandle(/,/^}/p' \
    -e '/^int zte_power_supply_get_by_phandle_array(/,/^}/p' \
    -e '/^int zte_power_supply_ocv2cap_simple(/,/^}/p' \
    -e '/^int zte_power_supply_temp2resist_simple(/,/^}/p' \
    "$stage/zte_power_supply.c" >"$tmp/helpers.h"
sed -n -e '/^static int charger_policy_get_prop_by_name(/,/^}/p' \
    -e '/^static int zte_charger_policy_get_prop_by_name(/,/^}/p' \
    -e '/^bool charger_policy_get_status(/,/^}/p' \
    "$stage/zte_charger_policy.c" >>"$tmp/helpers.h"
cc -std=c11 -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" "$here/test.c" -o "$tmp/test"
"$tmp/test"
