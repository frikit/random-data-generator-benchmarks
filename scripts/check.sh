#!/usr/bin/env bash
# The gate: run it before every commit. It checks the formatting (Spotless), compiles, runs the tests (WorkloadTest,
# FakerResourcesTest) under strict dependency verification, checks the names the docs give, takes one benchmark
# through the steps of a run (the jmh task, then scripts/redact.py), and checks the committed results: no file under
# results/, however deep or hidden, names a machine path, the user or the host (a scan that it first tries on
# made-up runs), results/ holds full runs under the names scripts/run.sh gave them and nothing else, and RESULTS.md
# is what the newest of them gives. It measures nothing; scripts/run.sh does.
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

work="build/check"
mkdir -p "$work"

# Nothing under a directory names a machine path, the user or the host: every regular file in it is read, down to
# the deepest directory and hidden ones included. What cannot be listed or read fails the scan, and so does a link
# or anything else that is not a file, since nothing vouches for what it names. Every status is checked here by
# hand: the scan is also run where set -e does not apply. Usage: no_machine_detail <what> <directory>
no_machine_detail() {
  local what="$1" directory="$2" word file found status
  local -a files=()
  [[ -d "$directory" ]] || fail "$what: '$directory' is not a directory"
  found="$(find "$directory" ! -type f ! -type d)" || fail "$what could not be listed"
  [[ -z "$found" ]] || fail "$what holds something that is neither a file nor a directory: $found"
  find "$directory" -type f -print0 >"$work/scan.files" || fail "$what could not be listed"
  while IFS= read -r -d '' file; do
    [[ -r "$file" ]] || fail "$what holds a file that cannot be read: $file"
    files+=("$file")
  done <"$work/scan.files"
  [[ ${#files[@]} -gt 0 ]] || return 0
  for word in "$HOME" "/Users/" "/home/"; do
    status=0
    found="$(grep -lF -- "$word" "${files[@]}" 2>&1)" || status=$?
    case "$status" in
      0) fail "$what names a machine path ($word): $(head -3 <<<"$found" | tr '\n' ' ')" ;;
      1) ;;
      *) fail "$what could not be read: $found" ;;
    esac
  done
  # The package name io.github.frikit.rdg is public; the login name may be part of it.
  sed 's/io\.github\.frikit\.rdg//g' "${files[@]}" >"$work/scan.text" || fail "$what could not be read"
  for word in "$(id -un)" "$(hostname -s 2>/dev/null || hostname)"; do
    [[ ${#word} -ge 3 ]] || continue
    status=0
    grep -w -- "$word" "$work/scan.text" >/dev/null || status=$?
    case "$status" in
      0) fail "$what names the user or host ($word)" ;;
      1) ;;
      *) fail "$what could not be read" ;;
    esac
  done
}

# The scan on made-up runs: it passes one that names no machine detail, and refuses a detail in a file two
# directories down, in a hidden directory and beside the runs, the login name, a link, and a file it cannot read.
scan="$work/scan"
rm -rf "$scan"
mkdir -p "$scan"/{clean,nested,hidden,beside,login,link,unreadable}/2026-12-05 "$scan/clean/2026-12-05/.logs/fork" \
  "$scan/nested/2026-12-05/logs/fork" "$scan/hidden/2026-12-05/.logs"
for run in "$scan"/*/2026-12-05; do
  echo "io.github.frikit.rdg.benchmarks.ValueBenchmark.firstName_rdg in <jdk>/bin/java" >"$run/jmh.txt"
done
echo "# VM invoker: <jdk>/bin/java" >"$scan/clean/2026-12-05/.logs/fork/1.txt"
echo "saved to /home/sample/benchmarks/jmh.json" >"$scan/nested/2026-12-05/logs/fork/1.txt"
echo "saved to /Users/sample/benchmarks/jmh.json" >"$scan/hidden/2026-12-05/.logs/1.txt"
echo "saved to /home/sample/benchmarks/jmh.json" >"$scan/beside/notes.txt"
echo "run by $(id -un)" >"$scan/login/2026-12-05/environment.md"
ln -s "../jmh.txt" "$scan/link/2026-12-05/latest"
chmod 000 "$scan/unreadable/2026-12-05/jmh.txt"

# Usage: scan_refuses <made-up run> <what the scan must say of it>
scan_refuses() {
  local said
  if said="$(no_machine_detail "a made-up run" "$scan/$1" 2>&1)"; then
    fail "the scan for machine details passes a made-up run: $1"
  fi
  [[ "$said" == *"$2"* ]] || fail "the scan for machine details refuses the made-up run '$1' with: $said"
}
(no_machine_detail "a made-up run" "$scan/clean") || fail "the scan for machine details refuses a run that has none"
scan_refuses nested "names a machine path (/home/): $scan/nested/2026-12-05/logs/fork/1.txt"
scan_refuses hidden "names a machine path (/Users/): $scan/hidden/2026-12-05/.logs/1.txt"
scan_refuses beside "names a machine path (/home/): $scan/beside/notes.txt"
# A name of fewer than three characters is not looked for.
if [[ "$(id -un)" == ???* ]]; then
  scan_refuses login "names the user or host ($(id -un))"
fi
scan_refuses link "neither a file nor a directory: $scan/link/2026-12-05/latest"
# The superuser reads a file whatever its mode.
if [[ ! -r "$scan/unreadable/2026-12-05/jmh.txt" ]]; then
  scan_refuses unreadable "a file that cannot be read"
fi
rm -rf "$scan"

# The jmh task refuses -PjmhArgs, the one property it read before, and names the three that replaced it: taken
# for a command that gives nothing, an old command would measure every benchmark. With --dry-run nothing runs
# here, whether the property is refused or not.
if said="$(./gradlew --console=plain --quiet --dry-run jmh -PjmhArgs=-l 2>&1)"; then
  fail "the jmh task accepts -PjmhArgs"
fi
for property in jmhInclude jmhProtocol jmhOutput; do
  [[ "$said" == *"-PjmhArgs"*"-P$property="* ]] ||
    fail "the jmh task refuses -PjmhArgs without naming -P$property: $said"
done

# One benchmark through the steps of a run, in the build's own JVM and for a tenth of a second: the jmh task hands
# JMH a regex and a result directory with a space in its name whole, the benchmark does not throw (-foe true, as
# in scripts/run.sh: without it JMH goes on after a failure, exits with 0 and writes a result of no benchmark), the
# result holds that benchmark and no other, and scripts/redact.py leaves three files that name no machine detail,
# in a directory named for the day as scripts/run.sh names one, with an environment.md that scripts/report.py reads
# as it reads a run's: its heading, its start and its protocol. Nothing here is a measurement.
smoke_day="$(date +%F)"
smoke_started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
smoke="$work/one benchmark/$smoke_day"
smoke_benchmark="io.github.frikit.rdg.benchmarks.ValueBenchmark.firstName_rdg"
smoke_protocol="-f 0 -wi 0 -i 1 -r 100ms -opi 1"
rm -rf "$work/one benchmark"
mkdir -p "$smoke"
./gradlew --console=plain --quiet jmh -PjmhInclude="$smoke_benchmark\$" -PjmhProtocol="$smoke_protocol -foe true" \
  -PjmhOutput="$repo_root/$smoke" >/dev/null || fail "the jmh task failed, or the benchmark it ran threw"
[[ -s "$smoke/jmh.json" && -s "$smoke/jmh.txt" ]] || fail "the jmh task left no jmh.json and jmh.txt in '$smoke'"
python3 -I -c '
import json, sys
with open(sys.argv[1], encoding="utf-8") as result:
    names = [entry.get("benchmark") for entry in json.load(result)]
if names != [sys.argv[2]]:
    sys.exit(f"jmh.json holds {names}, not the one benchmark {sys.argv[2]}")
' "$smoke/jmh.json" "$smoke_benchmark" || fail "the jmh task did not measure the one benchmark it was given"
python3 -I scripts/redact.py "$smoke" "$repo_root" --protocol "$smoke_protocol" \
  --include 'ValueBenchmark.firstName_rdg$' --date "$smoke_day" --started "$smoke_started" \
  --commit "not recorded" ||
  fail "scripts/redact.py on the output of a run"
[[ -s "$smoke/environment.md" ]] || fail "scripts/redact.py wrote no environment.md"
# What scripts/redact.py writes is what scripts/report.py reads: the checks of a run, on this directory.
python3 -I -c '
import pathlib, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "scripts")
import report
run, started, protocol = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
report.named_for_its_day(run)
if report.started(run) != started:
    sys.exit(f"environment.md records the start {report.started(run)}, not {started}")
rows = report.lines_of(run, "| Protocol |")
if rows != [f"| Protocol | `{protocol}` |"]:
    sys.exit(f"environment.md records the protocol as {rows}, not once as `{protocol}`")
' "$smoke" "$smoke_started" "$smoke_protocol" ||
  fail "scripts/report.py does not read the environment.md that scripts/redact.py wrote"
no_machine_detail "the output of a run" "$smoke"

# Everything under results/, whether or not it is in the directory of a run.
if [[ -d results ]]; then
  no_machine_detail "results/" results
fi
# results/ holds full runs and nothing else but its empty .gitkeep: each a directory named for its day, with its
# three files alone. RESULTS.md is what the newest gives. scripts/report.py lists the runs, here as when it writes
# the page, refuses whatever else it finds there, and says so when there is no run yet.
python3 -I scripts/report.py --check || fail "results/ holds something that is not a full run, or RESULTS.md is stale"

echo "All checks passed."
