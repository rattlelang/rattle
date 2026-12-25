#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Prepares a GitHub runner, which is thrown away after the job. Never run it on your own machine.
#   runner.sh rust [SOURCE]   the toolchain that AnTT pins, with the target that the compiler needs
#   runner.sh swap GIB        one step of stage 1 takes 17 GB, and a runner has 16
#   runner.sh disk            deletes toolchains that no job uses, about 23 GB
#   runner.sh bazel           the version in rattle/.bazelversion, by its checksum, and leave for its sandbox
set -euo pipefail
[ "${GITHUB_ACTIONS:-}" = true ] || { echo "This changes the system, so it runs only on a GitHub runner." >&2; exit 2; }

case ${1:-} in
rust)
    cd "${2:-.}/antt"
    rustup show active-toolchain || rustup toolchain install
    rustup target add x86_64-unknown-linux-musl
    rustc -vV
    ;;
swap)
    [[ ${2:-} =~ ^[0-9]+$ ]] || exit 2
    sudo fallocate -l "${2}G" /more-swap
    sudo chmod 600 /more-swap
    sudo mkswap /more-swap
    sudo swapon /more-swap
    free -g
    ;;
disk)
    sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /usr/local/.ghcup /opt/hostedtoolcache/CodeQL
    df -h /
    ;;
bazel)
    version=9.3.1 sum=7f775b54bbec487efaf0f49ccda1d2ed02cd34f582edfdd6aeeec76e39ef585c
    [ "$(cat rattle/.bazelversion)" = $version ] || { echo "::error::rattle/.bazelversion changed. Change the version and the checksum here too."; exit 1; }
    file=$RUNNER_TEMP/bazel
    curl --proto '=https' --retry 3 -fsSL -o "$file" https://github.com/bazelbuild/bazel/releases/download/$version/bazel-$version-linux-x86_64
    echo "$sum  $file" | sha256sum -c -
    sudo install -m 755 "$file" /usr/local/bin/bazel
    # Ubuntu 24.04 refuses the namespaces that Bazel's sandbox is made of.
    sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
    ;;
*) echo "usage: runner.sh rust [SOURCE] | swap GIB | disk | bazel" >&2; exit 2 ;;
esac
