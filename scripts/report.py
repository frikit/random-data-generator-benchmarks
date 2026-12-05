"""Turn the newest full run under results/ into RESULTS.md: one table per workload, a row per library.

Usage: python3 -I scripts/report.py              write RESULTS.md from the newest run under results/
       python3 -I scripts/report.py --check      fail if RESULTS.md is not what the newest run gives
       python3 -I scripts/report.py --self-test  check this script on made-up results in a temporary directory

The newest run is the one whose environment.md records the latest start time, to the second, whatever its directory
is called.

A result is rendered only if every benchmark in it was measured the way the page says: 3 forks, 3 warmup and 5
measurement iterations of one second, one thread, one call per JMH operation, throughput in ops/s, with the GC
profiler's B/op, as scripts/run.sh measures without --quick. Anything else is refused, so a smoke run, or a run in
another mode or unit, never reaches RESULTS.md. All of that is read from jmh.json but the operations of one call
(JMH's -opi), which it does not record: they are read from the protocol that environment.md records.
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

# What every benchmark of a full run records, and what the page then says of the run; render() checks each of them.
# The two batch sizes are JMH's own (-bs, -wbs), the calls it counts as one operation: with any other value than 1
# an ops/s is not a number of calls. The size of a BulkBenchmark batch is a parameter of the workload, not this.
FULL = {"mode": "thrpt", "threads": 1, "forks": 3, "warmupIterations": 3, "warmupTime": "1 s", "warmupBatchSize": 1,
        "measurementIterations": 5, "measurementTime": "1 s", "measurementBatchSize": 1}
PROTOCOL = "3 forks, 3 warmup and 5 measurement iterations of one second, one thread, the GC profiler"
STARTED = re.compile(r"^\| Started \| (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) \|$", re.MULTILINE)
RECORDED = re.compile(r"^\| Protocol \| `([^`]*)` \|$", re.MULTILINE)


def started(run):
    """When a run started, as scripts/redact.py wrote it to its environment.md: a UTC time to the second, in a form
    whose order as text is its order in time (2026-12-05T14:03:22Z)."""
    environment = run / "environment.md"
    match = STARTED.search(environment.read_text(encoding="utf-8")) if environment.is_file() else None
    if not match:
        sys.exit(f"results/{run.name}/environment.md records no start time: every directory under results/ must be "
                 "a run that scripts/run.sh wrote. Move anything else out of results/.")
    return match.group(1)


def one_call_per_operation(run):
    """Refuses a run whose environment.md does not record JMH's -opi 1. The operations of one call (-opi) multiply
    every ops/s and divide every B/op, and jmh.json does not record them: a result measured with -opi 10 differs
    from one measured with -opi 1 in its scores alone. scripts/run.sh passes -opi 1 and records the protocol."""
    environment = run / "environment.md"
    match = RECORDED.search(environment.read_text(encoding="utf-8")) if environment.is_file() else None
    options = match.group(1).split() if match else []
    given = [options[index:index + 2] for index, option in enumerate(options) if option.startswith("-opi")]
    if given != [["-opi", "1"]]:
        recorded = f"it records `{match.group(1)}`" if match else "it records no protocol"
        sys.exit(f"results/{run.name}/environment.md does not record a run measured with -opi 1 ({recorded}): only "
                 "then is one call of a benchmark one operation of its ops/s and B/op, and jmh.json does not say. "
                 "Measure again with scripts/run.sh.")


def newest_result(results):
    runs = [path.parent for path in results.glob("*/jmh.json")]
    if not runs:
        sys.exit("No results/<date>/jmh.json yet: run scripts/run.sh first.")
    return max(runs, key=lambda run: (started(run), run.name)) / "jmh.json"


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
    entries = measured(path)
    rows = {}
    for entry in entries:
        workload, library = entry["benchmark"].rsplit(".", 1)[1].split("_", 1)
        size = entry.get("params", {}).get("size")
        metric = entry["primaryMetric"]
        allocation = entry["secondaryMetrics"]["gc.alloc.rate.norm"].get("score")
        rows.setdefault((workload, size), []).append((library, metric["score"], metric.get("scoreError"), allocation))
    run = path.parent
    one_call_per_operation(run)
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

    full = "-f 3 -wi 3 -i 5 -w 1s -r 1s -t 1 -opi 1 -prof gc"

    def refused(root, name, entries, because, start="2026-12-05T10:00:00Z", protocol=full):
        write(root, name, entries, start, protocol)
        try:
            render(root / name / "jmh.json")
        except SystemExit as refusal:
            if because not in str(refusal.code):
                sys.exit(f"report.py self-test failed: {name} was refused with: {refusal.code}")
            return
        sys.exit(f"report.py self-test failed: {name} was rendered")

    def write(root, name, entries, start, protocol=full):
        (root / name).mkdir(parents=True)
        (root / name / "jmh.json").write_text(json.dumps(entries), encoding="utf-8")
        text = ("# Environment\n\n| | |\n|:---|:---|\n" + (f"| Started | {start} |\n" if start else "")
                + (f"| Protocol | `{protocol}` |\n" if protocol else ""))
        (root / name / "environment.md").write_text(text, encoding="utf-8")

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
        refused(root, "ten-operations-a-call", [one], "-opi 1", protocol=full.replace("-opi 1", "-opi 10"))
        refused(root, "operations-not-recorded", [one], "-opi 1", protocol=full.replace(" -opi 1", ""))
        refused(root, "operations-set-twice", [one], "-opi 1", protocol=full + " -opi 10")
        refused(root, "operations-with-equals", [one], "-opi 1", protocol=full.replace("-opi 1", "-opi=10"))
        refused(root, "no-protocol", [one], "-opi 1", protocol=None)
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
        try:
            newest_result(root)
        except SystemExit as refusal:
            if "records no start time" not in str(refusal.code):
                sys.exit(f"report.py self-test failed: {refusal.code}")
        else:
            sys.exit("report.py self-test failed: a directory without a start time was accepted as a run")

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
    if arguments not in ([], ["--check"]):
        sys.exit(__doc__)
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
