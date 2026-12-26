#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/linux"
touch "$tmp/linux/"{kobject,sysfs}.h
for test in test-nbia test-controls test-safg; do
    cc -std=c11 -O2 -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all \
        -I"$tmp" "$test.c" -o "$tmp/$test"
    "$tmp/$test"
done
