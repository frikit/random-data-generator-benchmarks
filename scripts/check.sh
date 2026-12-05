#!/usr/bin/env bash
# The gate: run it before every commit. It checks the formatting (Spotless), compiles, runs the tests (WorkloadTest,
# FakerResourcesTest) under strict dependency verification, checks the names the docs give, takes one benchmark
# through the steps of a run (the jmh task, then scripts/redact.py), and checks the committed results: no file under
# results/ names a machine path, the user or the host, and RESULTS.md is what the newest full result gives. It
# measures nothing; scripts/run.sh does.
#
# Usage: scripts/check.sh
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

fail() {
  echo "check failed: $*" >&2
  exit 1
}

scripts/require_java21.sh
scripts/install_core.sh
./gradlew --console=plain spotlessCheck build || fail "formatting, compilation or a test (see above)"
# The redaction that scripts/run.sh applies, on a sample whose login name is also part of the package name.
python3 -I scripts/redact.py --self-test || fail "scripts/redact.py"
# What scripts/report.py renders and what it refuses, on made-up results in a temporary directory.
python3 -I scripts/report.py --self-test || fail "scripts/report.py"
# Every name the docs give (paths, classes, commands, links) still exists, and llms.txt indexes every document.
python3 -I scripts/verify_contributor_docs.py . || fail "the docs name something that does not exist"

# No file of a run names a machine path, the user or the host. Usage: no_machine_detail <what> <file>...
no_machine_detail() {
  local what="$1" word
  shift
  for word in "$HOME" "/Users/" "/home/"; do
    if grep -lF -- "$word" "$@" >/dev/null; then
      fail "$what names a machine path ($word): $(grep -lF -- "$word" "$@" | head -3 | tr '\n' ' ')"
    fi
  done
  # The package name io.github.frikit.rdg is public; the login name may be part of it. No grep -q here: under
  # pipefail, sed would die of a broken pipe at the first match and the match would count as none.
  for word in "$(id -un)" "$(hostname -s 2>/dev/null || hostname)"; do
    if [[ ${#word} -ge 3 ]] && sed 's/io\.github\.frikit\.rdg//g' "$@" | grep -w -- "$word" >/dev/null; then
      fail "$what names the user or host ($word)"
    fi
  done
}

# One benchmark through the steps of a run, in the build's own JVM and for a tenth of a second: the jmh task hands
# JMH a regex and a result directory with a space in its name whole, and scripts/redact.py leaves three files that
# name no machine detail. Nothing here is a measurement.
smoke="build/check/one benchmark"
smoke_protocol="-f 0 -wi 0 -i 1 -r 100ms"
rm -rf "$smoke"
mkdir -p "$smoke"
./gradlew --console=plain --quiet jmh -PjmhInclude='io.github.frikit.rdg.benchmarks.ValueBenchmark.firstName_rdg$' \
  -PjmhProtocol="$smoke_protocol" -PjmhOutput="$repo_root/$smoke" >/dev/null || fail "the jmh task did not run"
[[ -s "$smoke/jmh.json" && -s "$smoke/jmh.txt" ]] || fail "the jmh task left no jmh.json and jmh.txt in '$smoke'"
python3 -I scripts/redact.py "$smoke" "$repo_root" --protocol "$smoke_protocol" \
  --include 'ValueBenchmark.firstName_rdg$' --date "$(date +%F)" --started "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --commit "not recorded" ||
  fail "scripts/redact.py on the output of a run"
[[ -s "$smoke/environment.md" ]] || fail "scripts/redact.py wrote no environment.md"
no_machine_detail "the output of a run" "$smoke"/*

if compgen -G "results/*/*" >/dev/null; then
  no_machine_detail "results/" results/*/*
  python3 -I scripts/report.py --check || fail "RESULTS.md is stale"
fi

echo "All checks passed."
