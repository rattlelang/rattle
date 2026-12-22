#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Exercise the source bootstrap's stage comparison and installation with fake compiler steps.
set -euo pipefail
unset CDPATH
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bootstrap-stages.XXXXXXXX")
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT
cp "$(dirname "$0")/../bootstrap.sh" "$tmp/"
cd "$tmp"
mkdir -p bootstrap/mounts build
printf '#!/bin/bash\nexit 0\n' > bootstrap/mounts/generate.sh
chmod +x bootstrap/mounts/generate.sh
if ! command -v sha256sum >/dev/null; then
    printf '#!/bin/bash\nexec shasum -a 256 "$@"\n' > sha256sum
    chmod +x sha256sum
    export PATH="$PWD:$PATH"
fi

cat > bootstrap/steps.sh <<'STEPS'
image=dummy
build_antt() { :; }
generate_sources() { :; }
compile_with_antt() { :; }
compile_with_prover() { :; }
build_image() { :; }
link() {
    case $2 in
        build/stage[45]) echo compiler ;;
        *) echo intermediate ;;
    esac > "$2/$3"
}
optimize() {
    mkdir -p "$2/nested"
    echo same > "$2/nested/object"
    case "$scenario:$2" in
        mismatch:build/stage5) echo different > "$2/nested/object" ;;
        failure:build/stage5) return 17 ;;
    esac
}
STEPS

fail() { cat log >&2; echo "$scenario: $*" >&2; exit 1; }
export scenario
for scenario in match mismatch failure; do
    echo stale > build/rattle
    status=0
    bash ./bootstrap.sh > log 2>&1 || status=$?
    case $scenario in
        match)
            [[ $status == 0 && -x build/rattle ]] || fail "compiler not installed"
            echo compiler | cmp - build/rattle || fail "wrong installed bytes"
            checksum=$(sha256sum build/rattle)
            grep -Fxq "$checksum" log || fail "missing or wrong checksum"
            ;;
        mismatch)
            [[ $status == 1 ]] || fail "expected a stage mismatch"
            grep -Fq 'nested/object' log || fail "missing nested difference"
            cmp build/stage4/rattle build/stage5/rattle || fail "compilers should match"
            ;;
        failure)
            [[ $status == 17 ]] || fail "lost stage failure"
            ;;
    esac
    [[ $scenario == match || ! -e build/rattle ]] || fail "compiler left after failure"
done
echo "Bootstrap driver checks passed with simulated stages."
