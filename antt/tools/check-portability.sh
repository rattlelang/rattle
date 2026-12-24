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
reported() {
    local name
    for name in "${tests[@]}"; do
        if ! grep -Fxq "test $name ... ok" "$log"; then
            echo "missing passing test: $name" >&2
            exit 1
        fi
    done
}
check() {
    cargo test --locked -j 2 "$@" -- --format pretty --color never --exact "${tests[@]}" | tee "$log"
    reported
}

tests=(
    primer_report_verdicts
    report_goldens
    a_colon_in_a_directory_is_part_of_the_path
    recheck_links_needs_a_records_folder
    a_refusal_keeps_values_that_the_message_leaves_out
    the_language_server_goes_on_where_its_log_cannot_be_written
    no_interface_stands_for_a_text_that_cannot_be_looked_at
)
check -p antt --test antt_report --test cli_info_fillings --test cli_flags --test grind \
    --test cli_streams_that_cannot_be_written --test cli_interface

tests=(
    tests::the_walk::behind_a_row::a_path_goes_down_behind_each_of_several_rows
    tests::modules::a_name_that_cannot_be_read_by_eye_is_an_error_not_a_skip
    tests::carried::a_step_whose_old_parts_cannot_be_moved_away_is_refused
)
check -p antt-elab --lib --config 'profile.test.package.antt-elab.opt-level=0'

# Regression tests for rows of docs/soundness-record.md. Each file runs whole, so a new test in it runs too.
# The names are checked, so that a removed, renamed or ignored one is noticed.
tests=(
    positive_control_one_global_gets_two_fixities
    header_uses_with_conflicting_fixities_are_refused_in_either_order
    globs_with_conflicting_fixities_are_refused_in_either_order
    late_uses_in_named_block_with_conflicting_fixities_are_refused
    same_fixity_closedfix_and_local_block_fixity_remain_accepted
    mutual_refuses_fixity_for_operator_brought_by_late_use
    mutual_refuses_fixity_for_operator_brought_by_header_use
    mutual_accepts_own_operator_shared_constructor_and_where_operator
    package_keyword_and_escaped_package_block_do_not_collide
    escaped_package_operator_error_does_not_double_escape
    session_operators_distinguishes_escaped_package_from_keyword
    flat_true_is_admitted_and_flat_false_is_refused
    mixfix_both_spellings_in_one_sequence
    plain_qualified_unaffected
    closed_folder_refuses_second_file_mount_and_leftover_interface
    symlink_loop_refuses_mount
    mount_below_unparseable_header_is_refused
    outside_dependencies_ignores_vanished_links
)
cargo test --locked -j 2 -p antt-elab \
    --test conflicting_import_fixities \
    --test mutual_block_fixities \
    --test qualified_operators_behind_package \
    --test qualified_operators_in_one_sequence \
    --test unreadable_module_paths \
    -- --format pretty --color never | tee "$log"
reported

echo "The focused AnTT tests passed. Cache reuse, Rattle bootstrap and native code generation were not tested."
