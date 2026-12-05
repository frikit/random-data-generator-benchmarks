"""Turn the newest full run under results/ into RESULTS.md: one table per workload, a row per library.

Usage: python3 -I scripts/report.py              write RESULTS.md from the newest run under results/
       python3 -I scripts/report.py --check      fail if results/ holds anything but full runs, or if RESULTS.md
                                                 is not what the newest run gives; with no run under results/
                                                 there is nothing to check
       python3 -I scripts/report.py --protocol   print the JMH options of a full run, for scripts/run.sh
       python3 -I scripts/report.py --self-test  check this script on made-up results in a temporary directory

results/ holds one directory for each full run, under the name scripts/run.sh gave it, the day it measured as
YYYY-MM-DD, and beside the runs only the empty .gitkeep. Anything else there is refused, whatever it holds: a
directory under another name (a renamed run, a hidden one), a file, a link. Every run is checked before the page is
written or compared, not only the newest: it holds jmh.json, jmh.txt and environment.md and nothing else, its
environment.md is headed with the day that is the directory's name and records one start, a UTC time that exists
and is no more than a day from that local day, and it was measured as below. No two runs record the same start, and
the newest run is the one that records the latest, to the second.

A result is rendered only if every benchmark in it was measured the way the page says: 3 forks, 3 warmup and 5
measurement iterations of one second, one thread, one call per JMH operation, throughput in ops/s, with the GC
profiler's B/op, as scripts/run.sh measures without --quick. Anything else is refused, so a smoke run, or a run in
another mode or unit, never reaches RESULTS.md. That is checked twice: in what jmh.json records of each benchmark,
and in the protocol that environment.md records, which must be the options of a full run to the letter, since
jmh.json does not record the operations of one call (JMH's -opi). Those options have one definition, here
(FULL_PROTOCOL), and scripts/run.sh measures with it.

Nothing reaches RESULTS.md as a file has it but numbers: the day in its links is the name of a directory that was
checked to be a day, the start is a time that was checked to exist, a workload and a library are printed under the
names this script gives them, and the size of a batch is a whole number in ASCII digits.
"""

import datetime
import json
import math
import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUTPUT = ROOT / "RESULTS.md"

LIBRARIES = {
    "rdg": "random-data-generator",
    "dataFaker": "DataFaker",
    "javaFaker": "JavaFaker",
    "kotlinFaker": "kotlin-faker",
    "mockNeat": "Mockneat",
    "jFairy": "jfairy",
    "easyRandom": "Easy Random",
    "kRandomFork": "k-random",
    "instancio": "Instancio",
    "podam": "PODAM",
    "javaFixture": "JavaFixture",
}

WORKLOADS = {
    "firstName": "First name",
    "email": "Email address",
    "streetAddress": "Street address",
    "fullName": "Full name",
    "phone": "Phone number",
    "structuralUser": "Flat object, structural (6 fields)",
    "structuralOrder": "Nested object, structural (an order with a customer, an address and 3 lines)",
    "semanticUser": "Flat object, semantic (realistic values)",
    "structuralUsers": "Batch of flat objects, structural",
    "semanticUsers": "Batch of flat objects, semantic",
}

# The options a full run gives JMH. This is their one definition: scripts/run.sh asks for it (--protocol), measures
# with it and has scripts/redact.py record it in environment.md, and a run is accepted only if it records exactly
# this. -opi 1, one operation for each call of a benchmark, is JMH's default; it is given all the same, because
# jmh.json does not record it.
FULL_PROTOCOL = "-f 3 -wi 3 -i 5 -w 1s -r 1s -t 1 -opi 1 -prof gc"
# What every benchmark of a full run records in jmh.json, and what the page then says of the run; each is checked.
# The two batch sizes are JMH's own (-bs, -wbs), the calls it counts as one operation: with any other value than 1
# an ops/s is not a number of calls. The size of a BulkBenchmark batch is a parameter of the workload, not this.
FULL = {"mode": "thrpt", "threads": 1, "forks": 3, "warmupIterations": 3, "warmupTime": "1 s", "warmupBatchSize": 1,
        "measurementIterations": 5, "measurementTime": "1 s", "measurementBatchSize": 1}
PROTOCOL = "3 forks, 3 warmup and 5 measurement iterations of one second, one thread, the GC profiler"
RUN_FILES = ("jmh.json", "jmh.txt", "environment.md")
# The name of a run's directory, and the row of a start time, before they are read as a day and a time: ASCII
# digits only, which \d would not say.
RUN_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
STARTED = re.compile(r"\| Started \| (([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z) \|")
# The size of a batch, as JMH records the parameter of a BulkBenchmark method: a whole number above zero.
BATCH = re.compile(r"[1-9][0-9]*")


def lines_of(run, beginning):
    """The lines of a run's environment.md that begin this way, whatever follows: a row is found by its label, not
    by the form of its value, so that a second row is seen even when it does not look like the first."""
    environment = run / "environment.md"
    text = environment.read_text(encoding="utf-8") if environment.is_file() else ""
    return [line for line in text.split("\n") if line.startswith(beginning)]


def started(run):
    """When a run started, as scripts/redact.py wrote it to its environment.md: a UTC time to the second, in a form
    whose order as text is its order in time (2026-12-05T14:03:22Z). The one Started row must hold a time that
    exists: digits alone would let 2026-12-99T29:75:00Z be the newest run, and reach the page."""
    rows = lines_of(run, "| Started |")
    moment = STARTED.fullmatch(rows[0]) if len(rows) == 1 else None
    try:
        datetime.datetime(*(int(part) for part in moment.groups()[1:]))
    except (AttributeError, ValueError):
        sys.exit(f"results/{run.name}/environment.md records no start time, or more than one, or one that is not "
                 "a UTC time that exists, written like 2026-12-05T14:03:22Z: every directory under results/ must "
                 "be a run that scripts/run.sh wrote. Move anything else out of results/.")
    return moment.group(1)


def measured_as_run(run):
    """Refuses a run whose environment.md does not record, once and to the letter, the options a full run gives JMH.

    jmh.json does not record everything that decides what a score means: the operations of one call (-opi) multiply
    every ops/s and divide every B/op, and a result measured with -opi 10 differs from one measured with -opi 1 in
    its scores alone. The options are not searched for what they might mean, since JMH reads them by rules of its
    own (in "--opi=10 -e -opi 1" the operations are ten). They are compared whole with FULL_PROTOCOL, which is what
    scripts/run.sh gives JMH and has scripts/redact.py record.
    """
    rows = lines_of(run, "| Protocol |")
    if rows != [f"| Protocol | `{FULL_PROTOCOL}` |"]:
        found = " and ".join(f"'{row}'" for row in rows) or "no protocol"
        sys.exit(f"results/{run.name}/environment.md does not record the protocol of a full run, `{FULL_PROTOCOL}`, "
                 f"and that alone (it records {found}): it is a smoke run, or a run measured another way. Measure "
                 "again with scripts/run.sh.")


def is_day(name):
    """Whether a name is the one that scripts/run.sh gives the directory of a full run: the day it measured, as
    `date +%F` prints it (2026-12-05)."""
    if not RUN_NAME.fullmatch(name):
        return False
    try:
        datetime.date.fromisoformat(name)
    except ValueError:
        return False
    return True


def runs(results):
    """The runs of an archive, which is refused unless it holds runs and nothing else.

    A run is a directory directly under results/ whose name is its day, as scripts/run.sh names it (is_day). Beside
    the runs there is the empty .gitkeep that keeps results/ in git, and nothing more: a directory under another
    name, a hidden one, a file, a link are all refused, whatever they hold, so nothing under results/ goes
    unchecked, and a name that reaches a link of RESULTS.md has ten characters that are digits and hyphens. This is
    the one list of runs, for writing RESULTS.md and for the gate (scripts/check.sh calls --check).
    """
    if results.is_symlink() or (results.exists() and not results.is_dir()):
        sys.exit("results/ is not a directory.")
    if not results.exists():
        return []
    archive = []
    for path in sorted(results.iterdir()):
        plain = not path.is_symlink()
        if path.name == ".gitkeep" and plain and path.is_file() and not path.stat().st_size:
            continue
        if not (is_day(path.name) and plain and path.is_dir()):
            sys.exit(f"results/ holds {path.name!r}, which is not a run: results/ holds one directory for each full "
                     "run, with the name scripts/run.sh gave it, the day as YYYY-MM-DD (2026-12-05), and beside "
                     "them only the empty .gitkeep. Move it out of results/; never rename a run.")
        archive.append(path)
    return archive


def checked(run):
    """The benchmarks of a run that holds the three files scripts/run.sh leaves, and nothing else, and was measured
    with the full protocol; any other directory is refused."""
    expected = f"a run holds {', '.join(RUN_FILES)}, as scripts/run.sh wrote them, and nothing else"
    for path in sorted(run.iterdir()):
        if path.name not in RUN_FILES:
            sys.exit(f"results/{run.name}/ holds {path.name!r}: {expected}. Move it out of results/.")
    for file in RUN_FILES:
        path = run / file
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            sys.exit(f"results/{run.name}/ has no {file}, or an empty one, or a link in its place: {expected}. "
                     "Measure again with scripts/run.sh, or move the directory out of results/.")
    named_for_its_day(run)
    measured_as_run(run)
    return measured(run / "jmh.json")


def named_for_its_day(run):
    """Refuses a run whose directory is not named for the day that its environment.md is headed with.

    scripts/run.sh gives one day, the local one, to the directory and to the heading, so a run that was renamed or
    copied to another day, which would be a second run of its day in results/, no longer has the two alike. The
    recorded start is in UTC and can fall on the day before or after the local one, in no time zone further.
    """
    if lines_of(run, "# ") != [f"# Environment of the run of {run.name}"]:
        sys.exit(f"results/{run.name}/environment.md is not headed '# Environment of the run of {run.name}', and "
                 "with that alone: scripts/run.sh names a run's directory for the day in that heading. Never "
                 "rename a run or copy it to another day; move the directory out of results/.")
    start = started(run)
    if abs((datetime.date.fromisoformat(run.name) - datetime.date.fromisoformat(start[:10])).days) > 1:
        sys.exit(f"results/{run.name}/environment.md records the start {start}, more than a day from {run.name}: "
                 "a run's directory is named for the local day of its start, which is the UTC day or the one "
                 "before or after it. Move the directory out of results/.")


def newest_result(results):
    """The jmh.json of the run that started last, once every run of the archive has been checked."""
    archive = runs(results)
    if not archive:
        sys.exit("No run under results/ yet: run scripts/run.sh first.")
    starts = {}
    for run in archive:
        checked(run)
        # Two runs do not start in one second: scripts/run.sh reads the clock once for a run that takes minutes.
        first = starts.setdefault(started(run), run)
        if first is not run:
            sys.exit(f"results/{first.name}/ and results/{run.name}/ record the same start, {started(run)}: one is "
                     "a copy of the other under another day. Move it out of results/.")
    return max(archive, key=started) / "jmh.json"


def is_number(value):
    # A finite number: JMH writes the string "NaN" for a value it cannot compute, and JSON can hold NaN and Infinity.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def score(value):
    """A score or its error: whole from 1,000 up, three significant digits below, so that 12.345 is 12.3."""
    if not is_number(value):
        return ""
    if value == 0 or abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:,.{max(2 - math.floor(math.log10(abs(value))), 0)}f}"


def whole(value):
    return f"{value:,.0f}" if is_number(value) else ""


def ratio_below_one(value):
    """Two significant digits, written out: 0.0050 rather than 0.00 or 5e-03."""
    digits = 1
    while value < 10 ** -digits and digits < 12:
        digits += 1
    return f"{value:.{digits + 1}f}"


def measured(path):
    """The benchmarks of a result, each one measured with the full protocol and in the units the page prints."""
    where = f"results/{path.parent.name}/{path.name}"
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as problem:
        sys.exit(f"{where} is not JSON ({problem}): it is not the output of a finished run.")
    if not isinstance(entries, list) or not entries:
        sys.exit(f"{where} holds no benchmark: it is not the output of a finished run.")
    rows = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("benchmark"), str):
            sys.exit(f"{where} holds an entry that is not a benchmark with a name: it is not the output of a "
                     "finished run.")
        name = entry["benchmark"].rsplit(".", 1)[-1]
        # A number of JSON and the same number, not something equal to it: true is 1 to Python, and 3.0 is 3.
        other = {key: entry.get(key) for key in FULL
                 if type(entry.get(key)) is not type(FULL[key]) or entry.get(key) != FULL[key]}
        if other:
            sys.exit(f"{where}: {name} was not measured with the full protocol ({other}; a full run has {FULL}): "
                     "it is a smoke run, or a run measured another way.")
        metric = entry.get("primaryMetric") if isinstance(entry.get("primaryMetric"), dict) else {}
        if metric.get("scoreUnit") != "ops/s" or not is_number(metric.get("score")) or metric["score"] <= 0:
            sys.exit(f"{where}: the score of {name} is not a number of ops/s above zero "
                     f"({metric.get('score')} {metric.get('scoreUnit')}).")
        profiled = entry.get("secondaryMetrics") if isinstance(entry.get("secondaryMetrics"), dict) else {}
        allocation = profiled.get("gc.alloc.rate.norm")
        if allocation is None:
            sys.exit(f"{where}: {name} has no B/op: the run was measured without the GC profiler.")
        if (not isinstance(allocation, dict) or allocation.get("scoreUnit") != "B/op"
                or not is_number(allocation.get("score")) or allocation["score"] < 0):
            sys.exit(f"{where}: {name} has no number of B/op ({allocation}): the GC profiler gave no figure.")
        # What reaches the page of a benchmark's name and parameters is what this script names, not what the file
        # says: a workload, a library, and for a batch its size, in ASCII digits.
        workload, library, size = row_of(entry)
        if workload not in WORKLOADS or library not in LIBRARIES:
            sys.exit(f"{where}: {name} is not <workload>_<library> with a workload and a library this script "
                     "names: add the workload to WORKLOADS, the library to LIBRARIES.")
        if (entry.get("params", {}) != ({} if size is None else {"size": size})
                or size is not None and not BATCH.fullmatch(size)):
            sys.exit(f"{where}: {name} has the parameters {entry.get('params')}: this script knows a benchmark "
                     "without parameters, and one with the size of its batch, a whole number above zero.")
        if (workload, library, size) in rows:
            sys.exit(f"{where}: {name}{' of ' + size if size else ''} is there twice: it is not the output of one "
                     "run.")
        rows.add((workload, library, size))
    return entries


def row_of(entry):
    """The workload and the library in a benchmark's name, <workload>_<library>, and the size of its batch if it
    has one, as JMH records the parameter: a text."""
    workload, _, library = entry["benchmark"].rsplit(".", 1)[-1].partition("_")
    parameters = entry.get("params")
    size = parameters.get("size") if isinstance(parameters, dict) else None
    return workload, library, size if isinstance(size, str) else None


def render(path):
    run = path.parent
    entries = checked(run)
    rows = {}
    for entry in entries:
        workload, library, size = row_of(entry)
        metric = entry["primaryMetric"]
        allocation = entry["secondaryMetrics"]["gc.alloc.rate.norm"].get("score")
        rows.setdefault((workload, size), []).append((library, metric["score"], metric.get("scoreError"), allocation))
    # The page gives the start to the minute; the seconds only tell two runs apart.
    start = started(run)
    day, minute = start[:10], start[11:16]
    lines = [
        "# Results",
        "",
        f"Measured in the run that started on {day} at {minute} UTC, with the full protocol: {PROTOCOL}; "
        f"{len(entries)} benchmarks (a run limited with --include has fewer). Machine, JDK and the versions "
        "measured: "
        f"[results/{run.name}/environment.md](results/{run.name}/environment.md); raw output: "
        f"[jmh.json](results/{run.name}/jmh.json), [jmh.txt](results/{run.name}/jmh.txt).",
        "",
        "Higher ops/s is better. The error is JMH's 99.9% confidence interval. B/op is the memory allocated per "
        "operation. A library without an equivalent workload has no row. Read [docs/methodology.md]"
        "(docs/methodology.md) before comparing rows: structural and semantic workloads do different work.",
        "",
    ]
    order = list(WORKLOADS)
    for (workload, size) in sorted(rows, key=lambda key: (order.index(key[0]), int(key[1] or 0))):
        title = WORKLOADS[workload] + (f", {size} per batch" if size else "")
        lines += [f"## {title}", "", "| Library | ops/s | ± error | B/op | × random-data-generator |",
                  "|:---|---:|---:|---:|---:|"]
        entries_here = sorted(rows[(workload, size)], key=lambda row: -row[1])
        reference = next((value for library, value, _, _ in entries_here if library == "rdg"), None)
        for library, value, error, allocation in entries_here:
            # Two significant digits below 1, so that a ratio of 0.005 does not print as 0.00.
            ratio = "" if not reference else (f"{value / reference:.2f}" if value >= reference
                                              else ratio_below_one(value / reference))
            lines.append(f"| {LIBRARIES[library]} | {score(value)} | {score(error)} | "
                         f"{whole(allocation)} | {ratio} |")
        lines.append("")
    return "\n".join(lines)


def self_test():
    def entry(method, value, error, allocation=1000.0, size=None, **other):
        result = {"benchmark": "io.github.frikit.rdg.benchmarks.Benchmark." + method, **FULL,
                  "primaryMetric": {"score": value, "scoreError": error, "scoreUnit": "ops/s"},
                  "secondaryMetrics": {"gc.alloc.rate.norm": {"score": allocation, "scoreUnit": "B/op"}}}
        if size:
            result["params"] = {"size": str(size)}
        result.update(other)
        return result

    full = FULL_PROTOCOL
    # Every option of FULL_PROTOCOL is accounted for: those that jmh.json records are the ones FULL expects there,
    # each call is one operation, and the profiler is the GC profiler, whose B/op the page prints. With one option
    # more or less, or one with another value, scripts/run.sh would spend a run on what this script then refuses,
    # or on what the page does not say.
    words = full.split()
    options = {"-f": str(FULL["forks"]), "-wi": str(FULL["warmupIterations"]), "-t": str(FULL["threads"]),
               "-i": str(FULL["measurementIterations"]), "-w": FULL["warmupTime"].replace(" ", ""),
               "-r": FULL["measurementTime"].replace(" ", ""), "-opi": "1", "-prof": "gc"}
    if len(words) % 2 or sorted(zip(words[::2], words[1::2])) != sorted(options.items()):
        sys.exit(f"report.py self-test failed: FULL_PROTOCOL ({full}) is not the options {options}, which are what "
                 f"FULL ({FULL}) expects in jmh.json, one operation a call and the GC profiler")
    # And the sentence of the page says those counts.
    said = (f"{FULL['forks']} forks, {FULL['warmupIterations']} warmup and {FULL['measurementIterations']} "
            "measurement iterations of one second, one thread, the GC profiler")
    if PROTOCOL != said or (FULL["warmupTime"], FULL["measurementTime"], FULL["threads"]) != ("1 s", "1 s", 1):
        sys.exit(f"report.py self-test failed: the page says '{PROTOCOL}' of a run measured as {FULL}")

    def write(root, name, entries, start, protocol=full, without=(), heading=None):
        """A made-up run as scripts/redact.py leaves one: headed with the day that is its directory's name."""
        (root / name).mkdir(parents=True)
        heading = f"# Environment of the run of {name}" if heading is None else heading
        text = (heading + "\n\n| | |\n|:---|:---|\n" + (f"| Started | {start} |\n" if start else "")
                + (f"| Protocol | `{protocol}` |\n" if protocol else ""))
        files = {"jmh.json": json.dumps(entries), "jmh.txt": "# Run complete.\n", "environment.md": text}
        for file in files:
            if file not in without:
                (root / name / file).write_text(files[file], encoding="utf-8")

    def archive_refused(case, because, write_runs):
        """What write_runs puts in an archive of its own is refused as a whole, with this reason, by the two calls
        that every use of this script makes: newest_result() on the archive, then render() on what it returns."""
        with tempfile.TemporaryDirectory() as directory:
            # The archive is a directory of its own in there, so that a case can put something else in its place.
            archive = pathlib.Path(directory) / "results"
            archive.mkdir()
            write_runs(archive)
            try:
                render(newest_result(archive))
            except SystemExit as refusal:
                if not all(part in str(refusal.code) for part in because):
                    sys.exit(f"report.py self-test failed: {case} was refused with: {refusal.code}")
                return
            sys.exit(f"report.py self-test failed: {case} was accepted")

    def refused(case, entries, because, start="2026-12-05T10:00:00Z", protocol=full, without=()):
        """A run that is alone in its archive, under the name of its day, is refused with this reason."""
        archive_refused(case, (because,), lambda root: write(root, "2026-12-05", entries, start, protocol, without))

    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        (root / ".gitkeep").write_text("", encoding="utf-8")
        # Made-up values, chosen for their digits; none was measured.
        batch = [entry("semanticUsers_rdg", 12.345, 6.789, 111111.6, size=1000),
                 entry("semanticUsers_dataFaker", 500.55, 0.0444, 2222.2, size=1000),
                 entry("semanticUsers_jFairy", 0.25, "NaN", 3.3e9, size=1000),
                 entry("firstName_rdg", 7654321.4, 1234.5, 0.0001)]
        write(root, "2026-12-05", batch, "2026-12-05T23:30:00Z")
        text = render(newest_result(root))
        for line in ("Measured in the run that started on 2026-12-05 at 23:30 UTC, with the full protocol: "
                     + PROTOCOL + "; 4 benchmarks",
                     "[results/2026-12-05/environment.md](results/2026-12-05/environment.md); raw output: "
                     "[jmh.json](results/2026-12-05/jmh.json), [jmh.txt](results/2026-12-05/jmh.txt).",
                     "| random-data-generator | 7,654,321 | 1,234 | 0 | 1.00 |",
                     "## Batch of flat objects, semantic, 1000 per batch",
                     "| DataFaker | 501 | 0.0444 | 2,222 | 40.55 |",
                     "| random-data-generator | 12.3 | 6.79 | 111,112 | 1.00 |",
                     "| jfairy | 0.250 |  | 3,300,000,000 | 0.020 |"):
            if line not in text:
                sys.exit(f"report.py self-test failed: no line '{line}' in\n{text}")

        # The newest run is the one that started last, not the one whose directory sorts last.
        write(root, "2026-12-06", [entry("firstName_rdg", 1.0, 1.0)], "2026-12-05T08:00:00Z")
        write(root, "2026-11-30", [entry("firstName_rdg", 1.0, 1.0)], "2026-11-30T08:00:00Z")
        if newest_result(root) != root / "2026-12-05" / "jmh.json":
            sys.exit(f"report.py self-test failed: the newest run is not {newest_result(root)}")

    one = entry("firstName_rdg", 100.0, 1.0)
    refused("empty", [], "holds no benchmark")
    refused("quick", [dict(one, forks=1, warmupIterations=1, measurementIterations=2)], "full protocol")
    refused("average-time", [dict(one, mode="avgt")], "full protocol")
    refused("two-threads", [dict(one, threads=2)], "full protocol")
    refused("short-iterations", [dict(one, warmupTime="50 ms", measurementTime="50 ms")], "full protocol")
    # With a JMH batch size of 10 an operation is ten calls, and the score a tenth of the calls per second.
    refused("measurement-batches", [dict(one, measurementBatchSize=10)], "full protocol")
    refused("warmup-batches", [dict(one, warmupBatchSize=10)], "full protocol")
    refused("no-batch-size", [{key: value for key, value in one.items() if key != "measurementBatchSize"}],
            "full protocol")
    # With -opi 10 a call is ten operations, and jmh.json is the same as with -opi 1 but for its scores: both
    # batch sizes are 1 here. Only the protocol that environment.md records tells the two apart.
    refused("ten-operations-a-call", [one], "does not record", protocol=full.replace("-opi 1", "-opi 10"))
    refused("operations-not-recorded", [one], "does not record", protocol=full.replace(" -opi 1", ""))
    refused("operations-set-twice", [one], "does not record", protocol=full + " -opi 10")
    # JMH reads this one as ten operations a call, "-opi" as a benchmark to leave out and "1" as one to run.
    refused("operations-hidden", [one], "does not record", protocol=full.replace("-opi 1", "--opi=10 -e -opi 1"))
    refused("one-more-option", [one], "does not record", protocol=full + " -bs 1")
    refused("other-order", [one], "does not record", protocol="-opi 1 " + full.replace(" -opi 1", ""))
    refused("quick-protocol", [one], "does not record", protocol="-f 1 -wi 1 -i 2 -w 1s -r 1s -t 1 -opi 1")
    refused("two-protocols", [one], "does not record", protocol=f"{full}` |\n| Protocol | `{full}")
    refused("no-protocol", [one], "does not record", protocol=None)
    refused("other-unit", [dict(one, primaryMetric={"score": 42.0, "scoreError": 0.5, "scoreUnit": "ns/op"})],
            "not a number of ops/s")
    refused("no-profiler", [dict(one, secondaryMetrics={})], "without the GC profiler")
    # A B/op without a figure is refused: no score at all, JMH's "NaN", an infinite one. Zero is a figure.
    for name, figure in (("no-allocation-score", {}), ("allocation-nan", {"score": "NaN"}),
                         ("allocation-infinite", {"score": math.inf})):
        profiled = {"gc.alloc.rate.norm": dict(figure, scoreUnit="B/op")}
        refused(name, [dict(one, secondaryMetrics=profiled)], "no number of B/op")
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        write(root, "2026-12-05", [entry("firstName_rdg", 100.0, 1.0, 0.0)], "2026-12-05T10:00:00Z")
        if "| random-data-generator | 100 | 1.00 | 0 | 1.00 |" not in render(newest_result(root)):
            sys.exit("report.py self-test failed: a benchmark that allocates nothing has no B/op of 0")
    refused("unknown-workload", [entry("uuid_rdg", 100.0, 1.0)], "WORKLOADS")
    # A name reaches the page only as the library this script names for it, never as the file has it.
    for name in ("firstName_someone", "firstName_someone | 9,999,999 | 0 | 0 | 99 |", "firstName_", "firstName",
                 "firstName_rdg_rdg", "firstName_RDG"):
        refused(f"a benchmark named {name!r}", [one, entry(name, 100.0, 1.0)], "LIBRARIES")
    refused("an entry that is no benchmark", [one, 7], "not a benchmark with a name")
    refused("a benchmark without a name", [{key: value for key, value in one.items() if key != "benchmark"}],
            "not a benchmark with a name")
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        write(root, "2026-12-05", [dict(one, benchmark="firstName_rdg")], "2026-12-05T10:00:00Z")
        if "| random-data-generator | 100 | 1.00 | 1,000 | 1.00 |" not in render(newest_result(root)):
            sys.exit("report.py self-test failed: a benchmark named without its package is not rendered")
    # The size of a batch is a whole number above zero in ASCII digits, and the only parameter.
    users = entry("structuralUsers_rdg", 100.0, 1.0)
    for parameters in ({"size": " 1_0 "}, {"size": "１００"}, {"size": "-5"}, {"size": "0"},
                       {"size": "0100"}, {"size": "1e3"}, {"size": ""}, {"size": 100}, {"size": None},
                       {"size": "100", "seed": "1"}, {"seed": "1"}, None, "100", ["100"]):
        refused(f"a batch with the parameters {parameters!r}", [dict(users, params=parameters)],
                "has the parameters")
    # Python takes true for 1 and 3.0 for 3; a run records the numbers themselves.
    for field, value in (("threads", True), ("measurementBatchSize", True), ("forks", 3.0), ("forks", "3"),
                         ("warmupIterations", 3.0), ("mode", ["thrpt"])):
        refused(f"a benchmark with {field} {value!r}", [dict(one, **{field: value})], "full protocol")
    # One run measures a benchmark once, and a batch once at each size.
    refused("a benchmark that is there twice", [one, entry("firstName_rdg", 99999.0, 1.0)], "is there twice")
    refused("a batch that is there twice at one size",
            [entry("structuralUsers_rdg", 1.0, 1.0, size=100), entry("structuralUsers_rdg", 2.0, 1.0, size=1000),
             entry("structuralUsers_rdg", 3.0, 1.0, size=100)], "structuralUsers_rdg of 100 is there twice")
    # A throughput is above zero and an allocation is not below it; neither is a text or a list.
    for case, metric in (("of -5 ops/s", {"score": -5.0, "scoreUnit": "ops/s"}),
                         ("of 0 ops/s", {"score": 0, "scoreUnit": "ops/s"}),
                         ("that is a text", {"score": "100", "scoreUnit": "ops/s"}),
                         ("that is true", {"score": True, "scoreUnit": "ops/s"}), ("that is no object", [100.0])):
        refused(f"a score {case}", [dict(one, primaryMetric=metric)], "not a number of ops/s above zero")
    for case, profiled in (("of -5", {"gc.alloc.rate.norm": {"score": -5.0, "scoreUnit": "B/op"}}),
                           ("that is no object", {"gc.alloc.rate.norm": 1000.0})):
        refused(f"a B/op {case}", [dict(one, secondaryMetrics=profiled)], "no number of B/op")
    refused("metrics that are no object", [dict(one, secondaryMetrics=[1000.0])], "without the GC profiler")
    refused("no-start-time", [one], "records no start time", start=None)
    refused("two-start-times", [one], "records no start time, or more than one",
            start="2026-12-05T10:00:00Z |\n| Started | 2026-12-06T10:00:00Z")
    refused("a second Started row that holds no time", [one], "records no start time, or more than one",
            start="2026-12-05T10:00:00Z |\n| Started | later")
    refused("a second Protocol row in another form", [one], "does not record", protocol=f"{full}` |\n| Protocol | `")
    # A start is a UTC time that exists, in the one form scripts/run.sh writes: not a day or an hour that no
    # calendar or clock has, a leap second, midnight as 24:00, digits that are not ASCII, another zone or form.
    for start in ("2026-12-99T29:75:00Z", "2026-12-05T29:75:00Z", "2026-12-05T23:59:60Z", "2026-12-05T24:00:00Z",
                  "2026-02-30T10:00:00Z", "2026-13-05T10:00:00Z", "0000-12-05T10:00:00Z", "2026-12-05T10:00:00",
                  "２０２６-12-05T10:00:00Z", "2026-12-05T10:00:00+00:00", "2026-12-05 10:00:00Z",
                  "2026-12-05T10:00:00z", "2026-12-05T10:00:00Z ", " 2026-12-05T10:00:00Z", "2026-12-05T10:00Z",
                  "2026-12-05T10:00:00.5Z", "2026-12-5T10:00:00Z", "later"):
        refused(f"a run that records the start {start!r}", [one], "not a UTC time that exists", start=start)

    # A run holds its three files, each a file with something in it, and nothing else.
    for file in RUN_FILES:
        refused(f"a run without {file}", [one], f"has no {file}", without=[file])

        def empty_file(root, file=file):
            write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z")
            (root / "2026-12-05" / file).write_text("", encoding="utf-8")

        def linked_file(root, file=file):
            # A link to a file that exists and is not empty: this script.
            write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z", without=[file])
            (root / "2026-12-05" / file).symlink_to(pathlib.Path(__file__).resolve())

        archive_refused(f"a run with an empty {file}", ("results/2026-12-05/", f"has no {file}"), empty_file)
        archive_refused(f"a run whose {file} is a link", ("results/2026-12-05/", f"has no {file}", "or a link"),
                        linked_file)

    def run_with(more):
        def write_runs(root):
            write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z")
            more(root / "2026-12-05")
        return write_runs

    archive_refused("a run whose jmh.json was cut short", ("results/2026-12-05/jmh.json is not JSON",),
                    run_with(lambda run: (run / "jmh.json").write_text("[{", encoding="utf-8")))
    archive_refused("a run with a fourth file", ("results/2026-12-05/", "holds 'notes.txt'"),
                    run_with(lambda run: (run / "notes.txt").write_text("a note\n", encoding="utf-8")))
    archive_refused("a run with a hidden file", ("results/2026-12-05/", "holds '.DS_Store'"),
                    run_with(lambda run: (run / ".DS_Store").write_text("", encoding="utf-8")))
    archive_refused("a run with a directory in it", ("results/2026-12-05/", "holds 'quick'"),
                    run_with(lambda run: write(run, "quick", [one], "2026-12-05T10:00:00Z")))

    # Under results/ there are runs, each a directory with the name of its day as scripts/run.sh gives it, and the
    # empty .gitkeep; anything else is refused, whatever it holds, and so is a valid run under another name.
    def beside_a_run(more):
        def write_runs(root):
            write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z")
            more(root)
        return write_runs

    def a_run_named(name):
        return lambda root: write(root, name, [one], "2026-12-04T10:00:00Z")

    def quick_run_beside_the_runs(root):
        for file, text in (("jmh.json", json.dumps([dict(one, forks=1)])), ("jmh.txt", "# Run complete.\n"),
                           ("environment.md", "| Protocol | `-f 1 -wi 1 -i 2 -w 1s -r 1s -t 1 -opi 1` |\n")):
            (root / file).write_text(text, encoding="utf-8")

    def link_to_a_run(root):
        (root / "2026-12-04").symlink_to("2026-12-05", target_is_directory=True)

    # Among them a day that no month has, and one whose year is written in digits that are not ASCII.
    for name in ("2026-12-05-someone", "2026-12-05#2", "2026-12-05 2", "2026-12-5", "20261204", "2026-13-01",
                 "2026-02-30", "２０２６-12-04", "2026-12-04\n", " 2026-12-04", "quick", ".previous",
                 ".2026-12-04"):
        for case, write_runs in ((f"a run named {name!r} alone", a_run_named(name)),
                                 (f"a run named {name!r} beside a run", beside_a_run(a_run_named(name)))):
            archive_refused(case, (f"results/ holds {name!r}", "YYYY-MM-DD"), write_runs)
    archive_refused("the files of a quick run beside a run", ("results/ holds 'environment.md'",),
                    beside_a_run(quick_run_beside_the_runs))
    archive_refused("the files of a quick run alone", ("results/ holds 'environment.md'",), quick_run_beside_the_runs)
    archive_refused("a hidden empty directory", ("results/ holds '.kept'",),
                    beside_a_run(lambda root: (root / ".kept").mkdir()))
    archive_refused("a hidden file", ("results/ holds '.DS_Store'",),
                    beside_a_run(lambda root: (root / ".DS_Store").write_text("", encoding="utf-8")))
    archive_refused("a file with the name of a day", ("results/ holds '2026-12-04'",),
                    beside_a_run(lambda root: (root / "2026-12-04").write_text("", encoding="utf-8")))
    archive_refused("a link to a run with the name of a day", ("results/ holds '2026-12-04'",),
                    beside_a_run(link_to_a_run))
    archive_refused("a .gitkeep with something in it", ("results/ holds '.gitkeep'",),
                    beside_a_run(lambda root: (root / ".gitkeep").write_text("kept\n", encoding="utf-8")))
    archive_refused("a .gitkeep that is a directory", ("results/ holds '.gitkeep'",),
                    beside_a_run(lambda root: write(root, ".gitkeep", [one], "2026-12-06T10:00:00Z")))

    # Every run of an archive is checked, not only the newest: the archive is refused for an older quick run, for
    # a newer directory that lacks a file of a run, and for one that records no start time.
    quick = dict(one, forks=1, warmupIterations=1, measurementIterations=2)

    def older_quick_run(root):
        write(root, "2026-12-01", [quick], "2026-12-01T10:00:00Z", protocol="-f 1 -wi 1 -i 2 -w 1s -r 1s -t 1 -opi 1")
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")

    def newer_run_without_result(root):
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")
        write(root, "2026-12-03", [one], "2026-12-03T10:00:00Z", without=["jmh.json"])

    def older_run_without_start(root):
        write(root, "2026-12-01", [one], None)
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")

    def older_run_of_ten_operations(root):
        write(root, "2026-12-01", [one], "2026-12-01T10:00:00Z", protocol=full.replace("-opi 1", "-opi 10"))
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")

    def older_run_of_one_fork(root):
        write(root, "2026-12-01", [quick], "2026-12-01T10:00:00Z")
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")

    archive_refused("an older quick run", ("results/2026-12-01/", "protocol of a full run"), older_quick_run)
    archive_refused("an older run of one fork that records the full protocol",
                    ("results/2026-12-01/", "not measured with the full protocol"), older_run_of_one_fork)
    archive_refused("a newer run without jmh.json", ("results/2026-12-03/", "has no jmh.json"),
                    newer_run_without_result)
    archive_refused("an older run without a start time", ("results/2026-12-01/", "no start time"),
                    older_run_without_start)

    # A run's directory has the name of the day in the heading of its environment.md, which scripts/run.sh gives
    # both. A run copied or renamed to another day, itself a day that exists, would be a second run of its day.
    def copied_to_another_day(root):
        write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z")
        write(root, "2000-01-01", [one], "2026-12-05T10:00:00Z", heading="# Environment of the run of 2026-12-05")
        write(root, "2026-12-06", [one], "2026-12-06T10:00:00Z")

    def renamed_to_the_next_day(root):
        write(root, "2026-12-06", [one], "2026-12-05T10:00:00Z", heading="# Environment of the run of 2026-12-05")
        write(root, "2026-12-07", [one], "2026-12-07T10:00:00Z")

    # A copy whose heading was changed with its name still records the start of the run it was copied from.
    def copied_with_its_heading(root):
        write(root, "2026-12-04", [one], "2026-12-05T00:30:00Z")
        write(root, "2026-12-05", [one], "2026-12-05T00:30:00Z")
        write(root, "2026-12-06", [one], "2026-12-06T10:00:00Z")

    archive_refused("a run copied to the day before, heading and all",
                    ("results/2026-12-04/ and results/2026-12-05/ record the same start",), copied_with_its_heading)
    archive_refused("an older run copied to another day", ("results/2000-01-01/", "is not headed"),
                    copied_to_another_day)
    archive_refused("an older run renamed to the next day", ("results/2026-12-06/", "is not headed"),
                    renamed_to_the_next_day)
    for case, heading in (("no heading", ""), ("a heading without a day", "# Environment"),
                          ("a heading of a day that does not exist", "# Environment of the run of 2026-12-99"),
                          ("its heading twice", "# Environment of the run of 2026-12-05\n" * 2),
                          ("a second heading", "# Environment of the run of 2026-12-05\n\n# Environment"),
                          ("a heading that goes on", "# Environment of the run of 2026-12-05 and 2026-12-06"),
                          ("a heading after a space", " # Environment of the run of 2026-12-05"),
                          ("a heading of the second level", "## Environment of the run of 2026-12-05")):
        archive_refused(f"a run with {case}", ("results/2026-12-05/", "is not headed"),
                        lambda root, heading=heading: write(root, "2026-12-05", [one], "2026-12-05T10:00:00Z",
                                                            heading=heading))
    # The directory has the local day and the start is in UTC: east of Greenwich a run after local midnight
    # started on the UTC day before, west of it a run in the evening started on the UTC day after. Both are runs.
    for start in ("2026-12-04T23:30:00Z", "2026-12-04T10:00:00Z", "2026-12-06T01:30:00Z", "2026-12-06T11:59:59Z"):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            write(root, "2026-12-05", [one], start)
            if f"started on {start[:10]} at {start[11:16]} UTC" not in render(newest_result(root)):
                sys.exit(f"report.py self-test failed: the run of 2026-12-05 that started at {start} is not rendered")
    # No time zone puts the local day two days from the UTC one.
    for start in ("2026-12-03T23:59:59Z", "2026-12-07T00:00:00Z", "2027-12-05T10:00:00Z"):
        refused(f"a run of 2026-12-05 that records the start {start}", [one], "more than a day from 2026-12-05",
                start=start)

    # A start that no calendar has would be later, as text, than every real one of its month.
    def older_run_with_an_impossible_start(root):
        write(root, "2026-12-01", [one], "2026-12-99T29:75:00Z")
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")

    archive_refused("an older run with a start that does not exist",
                    ("results/2026-12-01/", "not a UTC time that exists"), older_run_with_an_impossible_start)
    archive_refused("an older run of ten operations a call", ("results/2026-12-01/", "protocol of a full run"),
                    older_run_of_ten_operations)
    archive_refused("an archive without a run", ("run scripts/run.sh first",),
                    lambda root: (root / ".gitkeep").write_text("", encoding="utf-8"))
    archive_refused("an archive that is not there", ("run scripts/run.sh first",), lambda root: root.rmdir())

    # results/ itself is a directory: not a file, and not a link, even to an archive that would pass.
    def file_in_its_place(root):
        root.rmdir()
        root.write_text("", encoding="utf-8")

    def link_in_its_place(root):
        root.rmdir()
        write(root.parent / "elsewhere", "2026-12-05", [one], "2026-12-05T10:00:00Z")
        root.symlink_to("elsewhere", target_is_directory=True)

    archive_refused("a file in the place of results/", ("results/ is not a directory",), file_in_its_place)
    archive_refused("a link to an archive in the place of results/", ("results/ is not a directory",),
                    link_in_its_place)

    # An archive with nothing but the empty .gitkeep has no run, and neither has one that is not there.
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        (root / ".gitkeep").write_text("", encoding="utf-8")
        if runs(root) or runs(root / "absent"):
            sys.exit(f"report.py self-test failed: an archive without a directory has the runs {runs(root)}")

    # Two runs that started within one minute: the later second is the newer, though its directory sorts first.
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        write(root, "2026-12-04", [entry("firstName_rdg", 2.0, 1.0)], "2026-12-05T10:15:59Z")
        write(root, "2026-12-05", [entry("firstName_rdg", 1.0, 1.0)], "2026-12-05T10:15:01Z")
        if newest_result(root) != root / "2026-12-04" / "jmh.json":
            sys.exit(f"report.py self-test failed: of two runs of one minute, the newest is {newest_result(root)}")
        if "started on 2026-12-05 at 10:15 UTC" not in render(newest_result(root)):
            sys.exit("report.py self-test failed: the page does not give the start time to the minute")
    print("report.py self-test passed.")


def main():
    arguments = sys.argv[1:]
    if arguments == ["--self-test"]:
        self_test()
        return
    if arguments == ["--protocol"]:
        print(FULL_PROTOCOL)
        return
    if arguments not in ([], ["--check"]):
        sys.exit(__doc__)
    if arguments and not runs(RESULTS):
        print("results/ holds no run yet: there is nothing to check RESULTS.md against.")
        return
    result = newest_result(RESULTS)
    text = render(result)
    if arguments:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            sys.exit("RESULTS.md is not what the newest result gives: run python3 -I scripts/report.py.")
        print("RESULTS.md matches the newest result.")
        return
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)} from {result.relative_to(ROOT)}.")


if __name__ == "__main__":
    main()
