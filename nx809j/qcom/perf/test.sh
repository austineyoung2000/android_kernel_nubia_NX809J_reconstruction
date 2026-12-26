#!/usr/bin/env bash
set -euo pipefail
capture=
if [[ $# == 1 ]]; then capture=$(realpath "$1"); fi
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/linux" "$tmp/uapi/linux/sched"
touch "$tmp/linux/"{kobject,sysfs,capability,cpuset,task_work}.h "$tmp/uapi/linux/sched/types.h"
for test in test-nbia test-controls test-safg; do
    cc -std=c11 -O2 -Wall -Werror -fsanitize=undefined -fno-sanitize-recover=all \
        -I"$tmp" "$test.c" -o "$tmp/$test"
    "$tmp/$test"
done
if [[ -n $capture ]]; then "$tmp/test-controls" "$capture"; fi
