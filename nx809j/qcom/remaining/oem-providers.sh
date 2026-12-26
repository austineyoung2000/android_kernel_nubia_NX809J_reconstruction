#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Separate source-built providers for the experimental OEM batch.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
repo=$(realpath "${1:?Pass Qualcomm Git mirror}")
out=$(realpath "${NX_OUT:?Set NX_OUT to a full ARM64 common build}")
rev=d0285f465f51504f74cdda503ceb405bbb389b95
export ARCH=arm64 LLVM=1 KBUILD_GENDWARFKSYMS_STABLE=1
dest=$(mktemp -d "$out/remaining-oem-providers.XXXXXXXX")
build=(make -C "$root/kernel_platform/common" O="$out" -j"${JOBS:-8}")
case "${2:?panel or q6}" in
panel)
    git -C "$repo" archive "$rev" drivers/soc/qcom/panel_event_notifier.c include | tar -x -C "$dest"
    cp "$here/provider-panel.Kbuild" "$dest/Kbuild"
    "${build[@]}" M="$dest" modules >"$dest/build.log" 2>&1
    ;;
q6)
    nubia=$(realpath "${3:?Pass the older Nubia Git mirror}")
    bridge=$(realpath "${4:?Pass the compiled bridge provider source directory}")
    read -ra extra <<< "${NX_PROVIDER_SYMVERS:?Include all required source-built provider tables and first-pass OEM zlog tables}"
    git -C "$repo" archive "$rev" drivers/remoteproc/{qcom_q6v5.c,qcom_q6v5.h,qcom_common.h} \
        include/linux/{remoteproc/qcom_rproc.h,rpmsg/qcom_glink.h} include/trace/events/rproc_qcom.h | tar -x -C "$dest"
    git -C "$nubia" archive 8de9d7cd9c27d419b33569e2d0480a40911afb68 include/vendor/comdef/zlog_common_base.h | tar -x -C "$dest"
    cp "$here/../rproc/diagnostics.h" "$dest/drivers/remoteproc/"
    git -C "$dest" apply --no-index "$here/../rproc/q6.patch"
    cp "$here/provider-q6.Kbuild" "$dest/Kbuild"
    "${build[@]}" M="$dest" BRIDGE="$bridge" KBUILD_EXTRA_SYMBOLS="${extra[*]}" modules >"$dest/build.log" 2>&1
    ;;
*) echo "Expected panel or q6" >&2; exit 2;;
esac
echo "Provider output: $dest"
