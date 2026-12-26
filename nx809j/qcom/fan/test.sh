#!/usr/bin/env bash
set -euo pipefail
stage=$(realpath "${1:?Pass fan build output directory}")
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed -n '/^static int fan_output_set(/,/^}/p; /^static int fan_level_set(/,/^}/p' "$stage/soc_fan.c" >"$tmp/handlers.h"
cc -std=c11 -Wall -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all \
    -I"$stage" -I"$tmp" "$here/test.c" -o "$tmp/test"
"$tmp/test"
