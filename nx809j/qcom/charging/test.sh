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
    -e '/^static int zte_power_supply_match_device_node(/,/^}/p' \
    -e '/^struct nx_supply_matches {/,/^};/p' \
    -e '/^static int nx_collect_supply(/,/^}/p' \
    -e '/^int zte_power_supply_get_by_phandle_array(/,/^}/p' \
    -e '/^int zte_power_supply_ocv2cap_simple(/,/^}/p' \
    -e '/^int zte_power_supply_temp2resist_simple(/,/^}/p' \
    "$stage/zte_power_supply.c" >"$tmp/helpers.h"
sed -n -e '/^static int charger_policy_get_prop_by_name(/,/^}/p' \
    -e '/^static int zte_charger_policy_get_prop_by_name(/,/^}/p' \
    -e '/^bool charger_policy_get_status(/,/^}/p' \
    "$stage/zte_charger_policy.c" >>"$tmp/helpers.h"
cc -std=c11 -D_XOPEN_SOURCE=700 -pthread -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" "$here/test.c" -o "$tmp/test"
"$tmp/test"
sed -n '/^int zte_power_supply_ocv2cap_simple(/,/^}/p' \
    "$stage/zte_power_supply.c" >"$tmp/interpolate.h"
cc -std=c11 -D_XOPEN_SOURCE=700 -pthread -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" -I"$stage" "$here/test-battery.c" -o "$tmp/battery"
"$tmp/battery"
sed -n -e '/^static int policy_psy_get_property(/,/^}/p' \
    -e '/^static int policy_psy_set_property(/,/^}/p' \
    -e '/^static int policy_property_is_writeable(/,/^}/p' \
    "$stage/zte_charger_policy.c" >"$tmp/policy.h"
sed -n '/^static int _zte_power_supply_changed_work(/,/^}/p' "$stage/zte_power_supply.c" >>"$tmp/policy.h"
cc -std=c11 -D_XOPEN_SOURCE=700 -pthread -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" -I"$stage" "$here/test-policy.c" -o "$tmp/policy"
"$tmp/policy"
sed -n '/^static void charger_policy_probe_work(/,/^}/p' "$stage/zte_charger_policy.c" >"$tmp/probe.h"
cc -std=c11 -D_XOPEN_SOURCE=700 -pthread -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$tmp" -I"$stage" "$here/test-lifetime.c" -o "$tmp/lifetime"
timeout 15 "$tmp/lifetime"
