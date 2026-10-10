#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Run after all integration fragments and the final olddefconfig.
set -euo pipefail
if (( $# < 1 || $# > 2 )); then
    echo "Usage: bash $0 path/to/.config [captured-proc-cmdline]" >&2
    exit 2
fi
[[ -r "$1" ]] || { echo "Cannot read config: $1" >&2; exit 2; }
declare -A config=()
errors=0
fail() { echo "FAIL: $*" >&2; errors=$((errors + 1)); }
while IFS= read -r line || [[ -n "$line" ]]; do
    line=${line%$'\r'}
    if [[ $line =~ ^(CONFIG_[A-Za-z0-9_]+)=(.*)$ ]]; then
        key=${BASH_REMATCH[1]}; value=${BASH_REMATCH[2]}
    elif [[ $line =~ ^\#\ (CONFIG_[A-Za-z0-9_]+)\ is\ not\ set$ ]]; then
        key=${BASH_REMATCH[1]}; value=n
    else
        continue
    fi
    [[ ! ${config[$key]+exists} ]] || fail "duplicate $key"
    config[$key]=$value
done < "$1"

require() {
    [[ ${config[$1]:-missing} == "$2" ]] ||
        fail "$1 must be $2 (got ${config[$1]:-missing})"
}
for key in MACH_XIAOMI_D5X FS_VERITY FS_VERITY_BUILTIN_SIGNATURES \
           SYSTEM_DATA_VERIFICATION KEYS CRYPTO_SHA256 EXT4_FS F2FS_FS \
           EXT4_FS_POSIX_ACL F2FS_FS_POSIX_ACL FUSE_FS PSI CGROUPS MEMCG; do
    require "CONFIG_$key" y
done
require CONFIG_PSI_DEFAULT_DISABLED n
require CONFIG_SDCARD_FS n
# This tree uses FS_VERITY for both filesystems. Check vendor-specific
# split switches only if they actually appear in the generated config.
for key in CONFIG_EXT4_FS_VERITY CONFIG_F2FS_FS_VERITY; do
    if [[ ${config[$key]+exists} ]]; then require "$key" y; fi
done

check_cmdline() {
    local text=$1 token feature
    local -a tokens=() features=()
    read -r -a tokens <<< "$text"
    for token in "${tokens[@]}"; do
        case "$token" in
            psi=0|psi=n|psi=N|psi=no|psi=off|psi=false)
                fail "PSI disabled by $token" ;;
            cgroup_disable=*)
                IFS=, read -r -a features <<< "${token#*=}"
                for feature in "${features[@]}"; do
                    case "$feature" in
                        pressure|memory|all) fail "controller disabled by $token" ;;
                    esac
                done ;;
        esac
    done
}
if [[ ${config[CONFIG_CMDLINE]+exists} ]]; then
    cmdline=${config[CONFIG_CMDLINE]#\"}
    check_cmdline "${cmdline%\"}"
else
    fail "CONFIG_CMDLINE missing; supply the final generated .config"
fi
if (( $# == 2 )); then
    [[ -r "$2" ]] || { echo "Cannot read runtime cmdline: $2" >&2; exit 2; }
    check_cmdline "$(<"$2")"
fi
(( errors == 0 )) || exit 1
echo 'PASS: polaris fs-verity/FUSE/PSI build configuration'
echo 'Runtime filesystem feature bits, mounts, ROM services and bootloader cmdline still require device checks.'
