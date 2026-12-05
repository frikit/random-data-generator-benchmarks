#!/usr/bin/env bash
# Runs the benchmarks on this machine. A full run ends in results/<YYYY-MM-DD>/ (jmh.json, jmh.txt, environment.md),
# which scripts/report.py turns into RESULTS.md; commit both and push. A quick run is a smoke check of the whole
# pipeline: it writes build/quick/ only, and its numbers are never published.
#
# Usage: scripts/run.sh                       full run: 3 forks, 3 warmup and 5 measurement iterations of 1 s,
#                                             one thread, one operation per call, with the GC profiler (about 25
#                                             minutes)
#        scripts/run.sh --quick               1 fork, 1 warmup and 2 measurement iterations (about 5 minutes)
#        scripts/run.sh [--quick] --include 'ObjectBenchmark.structural.*'
#                                             only the benchmarks whose name matches the regex (a partial full
#                                             run still ends in results/<date>/ and, as the newest run, becomes
#                                             RESULTS.md, which says how many benchmarks it has)
#
# Before measuring, it installs the pinned core (scripts/install_core.sh) and runs the tests, so that no library is
# measured on results that are incomplete or on another library's data. JMH writes under build/; scripts/redact.py
# removes machine details there, and only a finished full run is moved into results/. Keep the machine otherwise
# idle and on mains power.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

mode=full
include='io.github.frikit.rdg.benchmarks.*'
while [[ $# -gt 0 ]]; do
  case "$1" in
    --quick) mode=quick ;;
    --include)
      [[ $# -ge 2 ]] || { echo "--include needs a regex" >&2; exit 2; }
      include="io.github.frikit.rdg.benchmarks.$2"
      shift
      ;;
    *) echo "Usage: $0 [--quick] [--include <regex>]" >&2; exit 2 ;;
  esac
  shift
done

date="$(date +%F)"
# When the run started, in UTC: scripts/report.py takes the run that started last as the newest.
started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# The commit that is measured, taken before anything is built.
commit="$(git rev-parse HEAD 2>/dev/null || true)"
if [[ -z "$commit" ]]; then
  commit="not recorded"
elif [[ -n "$(git status --porcelain 2>/dev/null)" ]]; then
  commit="$commit, with uncommitted changes"
fi
if [[ "$mode" == full ]]; then
  target="results/$date"
  if [[ -e "$target" ]]; then
    # A run is named for its day, so results/ has room for one run of a day, and scripts/report.py refuses a
    # directory under results/ with any other name: the earlier run cannot stay there under a new one.
    echo "$target exists already: move it out of results/ or remove it, then run again." >&2
    exit 1
  fi
  work="build/run"
  # The options of a full run have one definition, in scripts/report.py, which accepts a run only if its
  # environment.md records exactly them: 3 forks, 3 warmup and 5 measurement iterations of 1 s, one thread, one
  # operation for each call (-opi 1, JMH's default, which jmh.json does not record), the GC profiler.
  protocol="$(python3 -I scripts/report.py --protocol)"
  [[ -n "$protocol" ]] || { echo "scripts/report.py --protocol gave no protocol." >&2; exit 1; }
else
  work="build/quick"
  protocol="-f 1 -wi 1 -i 2 -w 1s -r 1s -t 1 -opi 1"
fi

scripts/require_java21.sh
scripts/install_core.sh
./gradlew --console=plain test

rm -rf "$work"
mkdir -p "$work"
./gradlew --console=plain jmh -PjmhInclude="$include" -PjmhProtocol="$protocol -foe true" -PjmhOutput="$repo_root/$work"
python3 -I scripts/redact.py "$work" "$repo_root" \
  --protocol "$protocol" --include "$include" --date "$date" --started "$started" --commit "$commit"

if [[ "$mode" == full ]]; then
  mkdir -p results
  mv "$work" "$target"
  echo
  echo "Wrote $target/jmh.json, jmh.txt and environment.md."
  echo "Next: python3 -I scripts/report.py, scripts/check.sh, then commit $target and RESULTS.md."
else
  echo
  echo "Wrote $work/jmh.json, jmh.txt and environment.md. Quick runs are a smoke check; their numbers are not published."
fi
