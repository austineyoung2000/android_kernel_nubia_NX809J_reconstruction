#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for name in gpio usb; do
    cc -std=c11 -O2 -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all \
        "test-canoe-$name.c" -o "$tmp/$name"
    "$tmp/$name"
done
