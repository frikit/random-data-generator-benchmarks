#!/usr/bin/env bash
# The gate: run it before every commit. It checks the formatting (Spotless), compiles, runs the tests (WorkloadTest,
# FakerResourcesTest) under strict dependency verification, checks the names the docs give, and checks the committed
# results: no file under results/ names a machine path, the user or the host, and RESULTS.md is what the newest full
# result gives. It measures nothing; scripts/run.sh does.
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
# Every name the docs give (paths, classes, commands, links) still exists, and llms.txt indexes every document.
python3 -I scripts/verify_contributor_docs.py . || fail "the docs name something that does not exist"

if compgen -G "results/*/*" >/dev/null; then
  user="$(id -un)"
  host="$(hostname -s 2>/dev/null || hostname)"
  for word in "$HOME" "/Users/" "/home/"; do
    if grep -rlF -- "$word" results/ >/dev/null; then
      fail "results/ names a machine path ($word): $(grep -rlF -- "$word" results/ | head -3 | tr '\n' ' ')"
    fi
  done
  # The package name io.github.frikit.rdg is public; the login name may be part of it. No grep -q here: under
  # pipefail, sed would die of a broken pipe at the first match and the match would count as none.
  for word in "$user" "$host"; do
    if [[ ${#word} -ge 3 ]] && sed 's/io\.github\.frikit\.rdg//g' results/*/* | grep -w -- "$word" >/dev/null; then
      fail "results/ names the user or host ($word)"
    fi
  done
  python3 -I scripts/report.py --check || fail "RESULTS.md is stale"
fi

echo "All checks passed."
