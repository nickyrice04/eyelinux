#!/bin/bash
# SPDX-License-Identifier: MIT
# Run Eyelinux job 115 offline using the existing sibling iLinux VM.
# Keep the shared disk lock in iLinux so both launchers exclude each other.
set -euo pipefail
umask 077

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

[[ $# == 0 ]] || fail "Usage: tools/vm-check.sh"
cd -P "$(dirname "$0")/.."
root=$PWD
workspace=$(cd .. && pwd -P)
lock="$workspace/ilinux-publish/tools/lock.sh"
vm="$workspace/apple-silicon-linux-research/virtualization"
runner="$vm/bin/vzrun"
kernel="$vm/images/alarm/Image-7.1.6-vzrun2-pkg"
disk="$vm/images/alarm/root-btrfs.img"
source_job="$root/virtualization/jobs/115-eyelinux"

[[ "$root" != *:* ]] || fail "The VM share path cannot contain a colon."
[[ -x "$lock" ]] || fail "Missing the sibling ilinux-publish VM lock helper."
[[ -x "$runner" && -r "$kernel" && -f "$disk" && -w "$disk" ]] ||
    fail "The existing apple-silicon-linux-research ARM VM is unavailable."
[[ -x "$source_job/run.sh" ]] || fail "Job 115 needs an executable run.sh."
[[ ! -L build ]] || fail "Refusing a symlinked build directory."
mkdir -p build
run=$(mktemp -d "$root/build/vm-115.XXXXXXXX")
job="$run/job"
owner="eyelinux-${run##*/}-$$"

# Share only this new copy writable. Old logs, packages and no-poweroff flags
# must never travel with the job, even after an interrupted earlier run.
mkdir -p "$job/plymouth"
cp "$source_job"/{run.sh,check-hook.sh} "$job/"
cp "$source_job"/plymouth/{check.c,check.sh} "$job/plymouth/"
printf 'VM console and job outputs in build/%s/\n' "${run##*/}"
"$lock" acquire vm "$owner" "Eyelinux job 115"
trap '"$lock" release vm "$owner"' EXIT

# The guest expects the historical tag ilinux for the source checkout.
# The offline guest can spend a minute waiting for its network check.
status=0
TMPDIR="$run" caffeinate -i "$runner" --no-net --cpus 12 --mem 24 \
    --kernel "$kernel" \
    --cmdline 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3' \
    --disk "$disk" --share "$job:job" --share "$root:ilinux:ro" \
    </dev/null >"$run/console.log" 2>&1 || status=$?
[[ $status == 0 ]] || fail "VM runner exited with status $status. See console.log."

# A clean VM poweroff alone says nothing about the guest test result.
log="$job/out/run.log"
[[ ! -L "$job/out" && -f "$log" && ! -L "$log" ]] || fail "No fresh guest log."
tail -n 1 "$log" | grep -Eq '^vzjob: start=[^ ]+ end=[^ ]+ exit=0$' ||
    fail "Job 115 did not report a successful exit. See job/out/run.log."
grep -Fxq 'Eyelinux VM checks passed' "$log" ||
    fail "Missing completion marker in job/out/run.log."
printf 'Job 115 passed. Packages and log in build/%s/job/out/\n' "${run##*/}"
