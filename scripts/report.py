"""Turn the newest full run under results/ into RESULTS.md: one table per workload, a row per library.

Usage: python3 -I scripts/report.py              write RESULTS.md from the newest run under results/
       python3 -I scripts/report.py --check      fail if a directory under results/ is not a full run, or if
                                                 RESULTS.md is not what the newest run gives; with no run under
                                                 results/ there is nothing to check
       python3 -I scripts/report.py --protocol   print the JMH options of a full run, for scripts/run.sh
       python3 -I scripts/report.py --self-test  check this script on made-up results in a temporary directory

Every directory directly under results/ is a run, a hidden one too, and every one of them is checked before the
page is written or compared, not only the newest: it has jmh.json, jmh.txt and environment.md, and it was measured
as below. The newest run is the one whose environment.md records the latest start time, to the second, whatever
its directory is called.

A result is rendered only if every benchmark in it was measured the way the page says: 3 forks, 3 warmup and 5
measurement iterations of one second, one thread, one call per JMH operation, throughput in ops/s, with the GC
profiler's B/op, as scripts/run.sh measures without --quick. Anything else is refused, so a smoke run, or a run in
another mode or unit, never reaches RESULTS.md. That is checked twice: in what jmh.json records of each benchmark,
and in the protocol that environment.md records, which must be the options of a full run to the letter, since
jmh.json does not record the operations of one call (JMH's -opi). Those options have one definition, here
(FULL_PROTOCOL), and scripts/run.sh measures with it.
"""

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
STARTED = re.compile(r"^\| Started \| (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \|$", re.MULTILINE)
RECORDED = re.compile(r"^\| Protocol \| `([^`]*)` \|$", re.MULTILINE)
RUN_FILES = ("jmh.json", "jmh.txt", "environment.md")


def started(run):
    """When a run started, as scripts/redact.py wrote it to its environment.md: a UTC time to the second, in a form
    whose order as text is its order in time (2026-12-05T14:03:22Z)."""
    environment = run / "environment.md"
    found = STARTED.findall(environment.read_text(encoding="utf-8")) if environment.is_file() else []
    if len(found) != 1:
        sys.exit(f"results/{run.name}/environment.md records no start time, or more than one: every directory "
                 "under results/ must be a run that scripts/run.sh wrote. Move anything else out of results/.")
    return found[0]


def measured_as_run(run):
    """Refuses a run whose environment.md does not record, once and to the letter, the options a full run gives JMH.

    jmh.json does not record everything that decides what a score means: the operations of one call (-opi) multiply
    every ops/s and divide every B/op, and a result measured with -opi 10 differs from one measured with -opi 1 in
    its scores alone. The options are not searched for what they might mean, since JMH reads them by rules of its
    own (in "--opi=10 -e -opi 1" the operations are ten). They are compared whole with FULL_PROTOCOL, which is what
    scripts/run.sh gives JMH and has scripts/redact.py record.
    """
    environment = run / "environment.md"
    recorded = RECORDED.findall(environment.read_text(encoding="utf-8")) if environment.is_file() else []
    if recorded != [FULL_PROTOCOL]:
        found = " and ".join(f"`{protocol}`" for protocol in recorded) or "no protocol"
        sys.exit(f"results/{run.name}/environment.md does not record the protocol of a full run, `{FULL_PROTOCOL}`, "
                 f"and that alone (it records {found}): it is a smoke run, or a run measured another way. Measure "
                 "again with scripts/run.sh.")


def runs(results):
    """The runs of an archive: every directory directly under results/, a hidden one like any other. This is the one
    list of them, for writing RESULTS.md and for the gate (scripts/check.sh calls --check), and each is checked."""
    return sorted(path for path in results.iterdir() if path.is_dir()) if results.is_dir() else []


def checked(run):
    """The benchmarks of a run that has the three files scripts/run.sh leaves and was measured with the full
    protocol; any other directory is refused."""
    for file in RUN_FILES:
        if not (run / file).is_file() or not (run / file).stat().st_size:
            sys.exit(f"results/{run.name}/ has no {file}, or an empty one: every directory under results/ must be "
                     f"a run that scripts/run.sh wrote, with {', '.join(RUN_FILES)}. Move anything else out of "
                     "results/.")
    started(run)
    measured_as_run(run)
    return measured(run / "jmh.json")


def newest_result(results):
    """The jmh.json of the run that started last, once every run of the archive has been checked."""
    archive = runs(results)
    if not archive:
        sys.exit("No run under results/ yet: run scripts/run.sh first.")
    for run in archive:
        checked(run)
    return max(archive, key=lambda run: (started(run), run.name)) / "jmh.json"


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
    for entry in entries:
        name = str(entry.get("benchmark", "a benchmark without a name")).rsplit(".", 1)[-1]
        other = {key: entry.get(key) for key in FULL if entry.get(key) != FULL[key]}
        if other:
            sys.exit(f"{where}: {name} was not measured with the full protocol ({other}; a full run has {FULL}): "
                     "it is a smoke run, or a run measured another way.")
        metric = entry.get("primaryMetric", {})
        if metric.get("scoreUnit") != "ops/s" or not is_number(metric.get("score")):
            sys.exit(f"{where}: the score of {name} is not a number of ops/s "
                     f"({metric.get('score')} {metric.get('scoreUnit')}).")
        allocation = entry.get("secondaryMetrics", {}).get("gc.alloc.rate.norm")
        if allocation is None:
            sys.exit(f"{where}: {name} has no B/op: the run was measured without the GC profiler.")
        if allocation.get("scoreUnit") != "B/op" or not is_number(allocation.get("score")):
            sys.exit(f"{where}: {name} has no number of B/op "
                     f"({allocation.get('score')} {allocation.get('scoreUnit')}): the GC profiler gave no figure.")
        workload, _, library = name.partition("_")
        if workload not in WORKLOADS or not library:
            sys.exit(f"{where}: {name} is not <workload>_<library> with a workload this script names: "
                     "add the workload to WORKLOADS.")
    return entries


def render(path):
    run = path.parent
    entries = checked(run)
    rows = {}
    for entry in entries:
        workload, library = entry["benchmark"].rsplit(".", 1)[1].split("_", 1)
        size = entry.get("params", {}).get("size")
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
            lines.append(f"| {LIBRARIES.get(library, library)} | {score(value)} | {score(error)} | "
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
    # The options of FULL_PROTOCOL that jmh.json records are the ones FULL expects there.
    options = dict(zip(full.split()[::2], full.split()[1::2]))
    in_json = {"forks": int(options["-f"]), "warmupIterations": int(options["-wi"]), "threads": int(options["-t"]),
               "measurementIterations": int(options["-i"]), "warmupTime": options["-w"].replace("s", " s"),
               "measurementTime": options["-r"].replace("s", " s")}
    if any(FULL[key] != value for key, value in in_json.items()) or options["-opi"] != "1":
        sys.exit(f"report.py self-test failed: FULL_PROTOCOL ({full}) and FULL ({FULL}) name two protocols")

    def refused(root, name, entries, because, start="2026-12-05T10:00:00Z", protocol=full):
        write(root, name, entries, start, protocol)
        try:
            render(root / name / "jmh.json")
        except SystemExit as refusal:
            if because not in str(refusal.code):
                sys.exit(f"report.py self-test failed: {name} was refused with: {refusal.code}")
            return
        sys.exit(f"report.py self-test failed: {name} was rendered")

    def write(root, name, entries, start, protocol=full, without=()):
        (root / name).mkdir(parents=True)
        text = ("# Environment\n\n| | |\n|:---|:---|\n" + (f"| Started | {start} |\n" if start else "")
                + (f"| Protocol | `{protocol}` |\n" if protocol else ""))
        files = {"jmh.json": json.dumps(entries), "jmh.txt": "# Run complete.\n", "environment.md": text}
        for file in files:
            if file not in without:
                (root / name / file).write_text(files[file], encoding="utf-8")

    def archive_refused(case, because, write_runs):
        """The runs that write_runs puts in an archive of their own are refused as a whole, with this reason."""
        with tempfile.TemporaryDirectory() as directory:
            write_runs(pathlib.Path(directory))
            try:
                newest_result(pathlib.Path(directory))
            except SystemExit as refusal:
                if not all(part in str(refusal.code) for part in because):
                    sys.exit(f"report.py self-test failed: {case} was refused with: {refusal.code}")
                return
            sys.exit(f"report.py self-test failed: {case} was accepted")

    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        # Made-up values, chosen for their digits; none was measured.
        batch = [entry("semanticUsers_rdg", 12.345, 6.789, 111111.6, size=1000),
                 entry("semanticUsers_dataFaker", 500.55, 0.0444, 2222.2, size=1000),
                 entry("semanticUsers_jFairy", 0.25, "NaN", 3.3e9, size=1000),
                 entry("firstName_rdg", 7654321.4, 1234.5, 0.0001)]
        write(root, "2026-12-05", batch, "2026-12-05T23:30:00Z")
        text = render(root / "2026-12-05" / "jmh.json")
        for line in ("Measured in the run that started on 2026-12-05 at 23:30 UTC, with the full protocol: "
                     + PROTOCOL + "; 4 benchmarks",
                     "| random-data-generator | 7,654,321 | 1,234 | 0 | 1.00 |",
                     "## Batch of flat objects, semantic, 1000 per batch",
                     "| DataFaker | 501 | 0.0444 | 2,222 | 40.55 |",
                     "| random-data-generator | 12.3 | 6.79 | 111,112 | 1.00 |",
                     "| jfairy | 0.250 |  | 3,300,000,000 | 0.020 |"):
            if line not in text:
                sys.exit(f"report.py self-test failed: no line '{line}' in\n{text}")

        # The newest run is the one that started last, not the one whose directory sorts last.
        write(root, "2026-12-05-moved-away", [entry("firstName_rdg", 1.0, 1.0)], "2026-12-05T08:00:00Z")
        write(root, "2026-11-30", [entry("firstName_rdg", 1.0, 1.0)], "2026-11-30T08:00:00Z")
        if newest_result(root) != root / "2026-12-05" / "jmh.json":
            sys.exit(f"report.py self-test failed: the newest run is not {newest_result(root)}")

        one = entry("firstName_rdg", 100.0, 1.0)
        refused(root, "empty", [], "holds no benchmark")
        refused(root, "quick", [dict(one, forks=1, warmupIterations=1, measurementIterations=2)], "full protocol")
        refused(root, "average-time", [dict(one, mode="avgt")], "full protocol")
        refused(root, "two-threads", [dict(one, threads=2)], "full protocol")
        refused(root, "short-iterations", [dict(one, warmupTime="50 ms", measurementTime="50 ms")], "full protocol")
        # With a JMH batch size of 10 an operation is ten calls, and the score a tenth of the calls per second.
        refused(root, "measurement-batches", [dict(one, measurementBatchSize=10)], "full protocol")
        refused(root, "warmup-batches", [dict(one, warmupBatchSize=10)], "full protocol")
        refused(root, "no-batch-size", [{key: value for key, value in one.items() if key != "measurementBatchSize"}],
                "full protocol")
        # With -opi 10 a call is ten operations, and jmh.json is the same as with -opi 1 but for its scores: both
        # batch sizes are 1 here. Only the protocol that environment.md records tells the two apart.
        refused(root, "ten-operations-a-call", [one], "does not record", protocol=full.replace("-opi 1", "-opi 10"))
        refused(root, "operations-not-recorded", [one], "does not record", protocol=full.replace(" -opi 1", ""))
        refused(root, "operations-set-twice", [one], "does not record", protocol=full + " -opi 10")
        # JMH reads this one as ten operations a call, "-opi" as a benchmark to leave out and "1" as one to run.
        refused(root, "operations-hidden", [one], "does not record",
                protocol=full.replace("-opi 1", "--opi=10 -e -opi 1"))
        refused(root, "one-more-option", [one], "does not record", protocol=full + " -bs 1")
        refused(root, "other-order", [one], "does not record", protocol="-opi 1 " + full.replace(" -opi 1", ""))
        refused(root, "quick-protocol", [one], "does not record", protocol="-f 1 -wi 1 -i 2 -w 1s -r 1s -t 1 -opi 1")
        refused(root, "two-protocols", [one], "does not record", protocol=f"{full}` |\n| Protocol | `{full}")
        refused(root, "no-protocol", [one], "does not record", protocol=None)
        refused(root, "other-unit", [dict(one, primaryMetric={"score": 42.0, "scoreError": 0.5, "scoreUnit": "ns/op"})],
                "not a number of ops/s")
        refused(root, "no-profiler", [dict(one, secondaryMetrics={})], "without the GC profiler")
        # A B/op without a figure is refused: no score at all, JMH's "NaN", an infinite one. Zero is a figure.
        for name, figure in (("no-allocation-score", {}), ("allocation-nan", {"score": "NaN"}),
                             ("allocation-infinite", {"score": math.inf})):
            profiled = {"gc.alloc.rate.norm": dict(figure, scoreUnit="B/op")}
            refused(root, name, [dict(one, secondaryMetrics=profiled)], "no number of B/op")
        write(root, "allocates-nothing", [entry("firstName_rdg", 100.0, 1.0, 0.0)], "2026-12-05T10:00:00Z")
        if "| random-data-generator | 100 | 1.00 | 0 | 1.00 |" not in render(root / "allocates-nothing" / "jmh.json"):
            sys.exit("report.py self-test failed: a benchmark that allocates nothing has no B/op of 0")
        refused(root, "unknown-workload", [entry("uuid_rdg", 100.0, 1.0)], "WORKLOADS")
        refused(root, "no-start-time", [one], "records no start time", start=None)
        refused(root, "two-start-times", [one], "records no start time, or more than one",
                start="2026-12-05T10:00:00Z |\n| Started | 2026-12-06T10:00:00Z")
        for file in ("jmh.json", "jmh.txt", "environment.md"):
            write(root, "without-" + file, [one], "2026-12-05T10:00:00Z", without=[file])
            try:
                render(root / ("without-" + file) / "jmh.json")
            except SystemExit as refusal:
                if f"has no {file}" not in str(refusal.code):
                    sys.exit(f"report.py self-test failed: a run without {file} was refused with: {refusal.code}")
            else:
                sys.exit(f"report.py self-test failed: a run without {file} was rendered")

    # Every directory under results/ is a run and is checked, not only the newest: the archive is refused for an
    # older quick run, for a newer directory that lacks a file of a run, and for one that records no start time.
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

    def empty_directory(root):
        write(root, "2026-12-02", [one], "2026-12-02T10:00:00Z")
        (root / ".kept").mkdir()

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
    archive_refused("an older run of ten operations a call", ("results/2026-12-01/", "-opi 1"),
                    older_run_of_ten_operations)
    archive_refused("a hidden empty directory", ("results/.kept/", "has no jmh.json"), empty_directory)
    archive_refused("an archive without a run", ("run scripts/run.sh first",),
                    lambda root: (root / ".gitkeep").write_text("", encoding="utf-8"))

    # A run in a hidden directory is a run like any other, and a file beside the runs is none.
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        (root / ".gitkeep").write_text("", encoding="utf-8")
        if runs(root):
            sys.exit(f"report.py self-test failed: an archive without a directory has the runs {runs(root)}")
        write(root, ".previous", [one], "2026-12-02T10:00:00Z")
        if newest_result(root) != root / ".previous" / "jmh.json":
            sys.exit("report.py self-test failed: the run in a hidden directory was not found")

    # Two runs that started within one minute: the later second is the newer, though its directory sorts first.
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        write(root, "2026-12-05-first", [entry("firstName_rdg", 1.0, 1.0)], "2026-12-05T10:15:01Z")
        write(root, "2026-12-05", [entry("firstName_rdg", 2.0, 1.0)], "2026-12-05T10:15:59Z")
        if newest_result(root) != root / "2026-12-05" / "jmh.json":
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
