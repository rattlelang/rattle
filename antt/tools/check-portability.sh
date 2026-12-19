#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Run the focused AnTT checks on Apple Silicon or Linux from any directory.
set -euo pipefail
if [[ $# != 0 ]]; then
    echo "usage: $0" >&2
    exit 2
fi

# Keep a caller's relative target directory when moving into the Cargo workspace.
case ${CARGO_TARGET_DIR:-} in
    ''|/*) ;;
    *) export CARGO_TARGET_DIR="$PWD/$CARGO_TARGET_DIR" ;;
esac
unset CDPATH
# Compare checked-in reports even if the caller set the update flag to an empty value.
unset ANTT_BLESS_REPORT_GOLDENS
cd "$(dirname "$0")/.."
log=$(mktemp "${TMPDIR:-/tmp}/antt-portability.XXXXXXXX")
trap 'rm -- "$log"' EXIT

# Cargo can exit successfully even when a renamed test no longer matches.
check() {
    local name
    cargo test --locked -j 2 "$@" -- --format pretty --color never --exact "${tests[@]}" | tee "$log"
    for name in "${tests[@]}"; do
        if ! grep -Fxq "test $name ... ok" "$log"; then
            echo "missing passing test: $name" >&2
            exit 1
        fi
    done
}

tests=(
    primer_report_verdicts
    report_goldens
    a_colon_in_a_directory_is_part_of_the_path
    recheck_links_needs_a_records_folder
    a_refusal_keeps_values_that_the_message_leaves_out
    the_language_server_goes_on_where_its_log_cannot_be_written
)
check -p antt --test antt_report --test cli_info_fillings --test cli_flags --test grind \
    --test cli_streams_that_cannot_be_written

tests=(
    tests::the_walk::behind_a_row::a_path_goes_down_behind_each_of_several_rows
    tests::modules::a_name_that_cannot_be_read_by_eye_is_an_error_not_a_skip
)
check -p antt-elab --lib --config 'profile.test.package.antt-elab.opt-level=0'

echo "Eight standalone AnTT tests passed. Cache reuse, Rattle bootstrap and native code generation were not tested."
