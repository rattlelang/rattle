#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
#
# check.sh STEP...: what plain antt checks of both processors, each without a cache. Logs go to logs/ at the top of the
# checkout. ANTT is the checker, and JOBS its threads. A step has to come after those that lay out its tree.
#
#   layout                    what antt needs of the checkout, in rattle/build
#   boot theory refinement    x86-64: the bootstrap's proof, the model's Follows, the generator's refinement
#   swap                      armed/, a copy with ARM64's assembler and target in the place of x86-64's, and its layout
#   assembler generator model ARM64: the assembler's lemmas, the generator's refinement, and the theorem on our model
#   breaks                    edits to armed/ that antt has to refuse
#   lowering                  edits to the lowering and the model that the model's proofs have to refuse
tools=$(cd "$(dirname "$0")" && pwd); top=$(cd "$tools/../../../../.." && pwd)
antt=$(command -v "${ANTT:-antt}") || { echo "no checker: set ANTT to the path of antt"; exit 1; }
case $antt in /*) ;; *) antt=$PWD/$antt ;; esac  # the steps run it from other folders
export ANTT=$antt JOBS=${JOBS:-3}
[ $# -gt 0 ] || { sed -n '5,/^tools=/p' "$0" | grep '^#'; exit 1; }
[ -d "$top/x86-model" ] || { echo "no x86-model beside $top/rattle"; exit 1; }
mkdir -p "$top/logs"; bad=0
run() {  # run NAME FOLDER WHAT
  (cd "$2" && "$antt" check -j "$JOBS" --no-cache "$3" < /dev/null) > "$top/logs/$1.log" 2>&1
  local code=$?; [ $code = 0 ] || bad=1
  echo "$1: exit $code,$(grep -E 'checked together' "$top/logs/$1.log" | cut -d: -f3- | cut -c1-200)"
}
lay() {  # lay TREE ROOT...
  local tree=$1; shift
  X86_MODEL=$tree/compiler/backend/refinement/model/source python3 -I "$tools/mounts.py" "$tree" "$@" \
    x64_refinement.Lemmas.Theorem arm64.Whole arm64.Codec arm64.Masks || exit 1
}
for step; do
  case $step in
    layout) python3 -I "$tools/layout.py" "$top/rattle" || exit 1; lay "$top/rattle" assembler.Lemmas assembler_theory.Lemmas ;;
    boot) run boot "$top/rattle/bootstrap/proof" . ;;
    theory) run theory "$top/rattle/build/trial-mounts" assembler_theory ;;
    refinement) run refinement "$top/rattle/build/trial-mounts" x64_refinement ;;
    swap) [ -e "$top/armed" ] && { echo "$top/armed is there already"; exit 1; }
      cp -R "$top/rattle" "$top/armed" && rm -rf "$top/armed/build"
      bash "$tools/swap.sh" "$top/armed" < /dev/null || exit 1
      python3 -I "$tools/layout.py" "$top/armed" model || exit 1; lay "$top/armed" assembler.Lemmas ;;
    assembler) run assembler "$top/armed/build/trial-mounts" assembler ;;
    generator) run generator "$top/armed/build/trial-mounts" x64_refinement ;;
    model) run model "$top/armed/compiler/backend/arm64/trial" . ;;
    breaks) python3 -I "$tools/breaks.py" "$top" < /dev/null || bad=1 ;;
    lowering) python3 -I "$top/armed/compiler/backend/arm64/model/tests/broken.py" --antt "$antt" < /dev/null || bad=1 ;;
    *) echo "no step $step"; exit 1 ;;
  esac
done
exit $bad
