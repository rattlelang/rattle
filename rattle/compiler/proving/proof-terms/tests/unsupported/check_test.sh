#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Exercise the harness with two synthetic .dev scripts and the real diagnostic comparison.
set -eu
here=$(cd "$(dirname "$1")" && pwd)
cd "$TEST_TMPDIR"
mkdir -p tests/unsupported/sample/src
cp "$here/compare.awk" tests/unsupported/
printf '## What is unsupported\n- A limit.\n' > README.md

producer() {
  source=./tests/unsupported/sample/src/$1.rt
  printf '// Limit: A limit.\n// Error: refused by compiler\n' > "$source"
  cat > "$1.dev" <<EOF
#!/bin/bash
echo 'error: $3'
echo ' --> $source:1:1'
exit $2
EOF
  chmod +x "$1.dev"
}

reject() {
  if "$here/check.sh" README.md first.dev second.dev > output 2>&1; then
    echo "expected rejection: $1" >&2
    exit 1
  fi
  grep -Fq "$1" output || { cat output; exit 1; }
}

producer first 1 "refused by compiler"
producer second 1 "refused by compiler"
"$here/check.sh" README.md first.dev second.dev
producer first 0 "refused by compiler"
reject 'first.dev: expected exit 1, got 0'
producer first 1 "refused by compiler"
producer second 2 "refused by compiler"
reject 'second.dev: expected exit 1, got 2'
producer second 1 unrelated
reject 'unexpected error: unrelated'
