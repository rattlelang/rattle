# SPDX-License-Identifier: Apache-2.0

# awk -f bootstrap/check-cpu.awk /proc/cpuinfo
# Check the features in compiler/backend/x86/inst/specs/Level.antt, one processor per paragraph.
BEGIN {
  RS = ""
  FS = "\n"
  n = split("cmov sse sse2 ssse3 sse4_1 sse4_2 popcnt avx avx2 bmi1 bmi2 lzcnt fma", required, " ")
}

function invalid(why) {
  print "invalid cpuinfo record " NR ": " why
  bad = 1
  exit 2
}

{
  cpu = flags = ""
  for (i = 1; i <= NF; i++) {
    colon = index($i, ":")
    if (!colon) invalid("expected a field name and colon")
    key = substr($i, 1, colon - 1)
    value = substr($i, colon + 1)
    gsub(/^[[:space:]]+|[[:space:]]+$/, "", key)
    gsub(/^[[:space:]]+|[[:space:]]+$/, "", value)
    if (key == "") invalid("empty field name")
    if (key == "processor") {
      if (cpu != "" || value in processors) invalid("duplicate processor " value)
      if (value !~ /^(0|[1-9][0-9]*)$/) invalid("expected a processor number")
      cpu = value
      processors[cpu] = 1
    }
    if (key == "flags") {
      if (flags != "") invalid("duplicate flags")
      if (value == "") invalid("empty flags")
      flags = value
    }
  }
  if (cpu == "") invalid("missing processor")
  if (flags == "") invalid("missing flags for CPU " cpu)

  # Tag each token with its record so another processor cannot supply a missing flag.
  count = split(flags, words, " ")
  for (i = 1; i <= count; i++) {
    if (words[i] !~ /^[[:alnum:]_][[:alnum:]_.-]*$/) invalid("malformed flag " words[i])
    seen[words[i]] = NR
  }
  if (seen["abm"] == NR) seen["lzcnt"] = NR
  for (i = 1; i <= n; i++) {
    if (seen[required[i]] != NR) {
      print "CPU " cpu " missing " required[i]
      missing = 1
    }
  }
}

END {
  if (bad) exit 2
  if (!NR) invalid("no processors")
  if (missing) exit 1
  printf "Found all %d x86 features modeled by Rattle on %d processor%s.\n", n, NR, (NR == 1 ? "" : "s")
}
