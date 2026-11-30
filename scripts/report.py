"""Turn the newest full run under results/ into RESULTS.md: one table per workload, a row per library.

Usage: python3 -I scripts/report.py          write RESULTS.md from the newest results/<YYYY-MM-DD>/jmh.json
       python3 -I scripts/report.py --check  fail if RESULTS.md is not what the newest result gives

A result that was not measured with the full protocol (3 forks, 3 warmup and 5 measurement iterations, as
scripts/run.sh runs it without --quick) is refused, so a smoke run never reaches RESULTS.md.
"""

import json
import pathlib
import sys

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

FULL = {"forks": 3, "warmupIterations": 3, "measurementIterations": 5}


def newest_result():
    runs = sorted(path for path in RESULTS.glob("*/jmh.json"))
    if not runs:
        sys.exit("No results/<date>/jmh.json yet: run scripts/run.sh first.")
    return runs[-1]


def number(value, digits=0):
    # JMH writes "NaN" for an error it cannot compute; such a cell stays empty.
    if not isinstance(value, (int, float)) or value != value:
        return ""
    return f"{value:,.{digits}f}"


def ratio_below_one(value):
    """Two significant digits, written out: 0.0050 rather than 0.00 or 5e-03."""
    digits = 1
    while value < 10 ** -digits and digits < 12:
        digits += 1
    return f"{value:.{digits + 1}f}"


def render(path):
    entries = json.loads(path.read_text(encoding="utf-8"))
    for entry in entries:
        protocol = {key: entry.get(key) for key in FULL}
        if protocol != FULL:
            sys.exit(f"{path} was not measured with the full protocol ({protocol}): it is a smoke run.")
    rows = {}
    for entry in entries:
        method = entry["benchmark"].rsplit(".", 1)[1]
        workload, library = method.split("_", 1)
        size = entry.get("params", {}).get("size")
        key = (workload, size)
        metric = entry["primaryMetric"]
        allocation = entry.get("secondaryMetrics", {}).get("gc.alloc.rate.norm", {}).get("score")
        rows.setdefault(key, []).append((library, metric["score"], metric["scoreError"], allocation))
    date = path.parent.name
    lines = [
        "# Results",
        "",
        f"Measured on {date} with the full protocol: 3 forks, 3 warmup and 5 measurement iterations of one second, one "
        f"thread, the GC profiler; {len(entries)} benchmarks (a run limited with --include has fewer). Machine, JDK "
        "and the versions measured: "
        f"[results/{date}/environment.md](results/{date}/environment.md); raw output: "
        f"[jmh.json](results/{date}/jmh.json), [jmh.txt](results/{date}/jmh.txt).",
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
        reference = next((score for library, score, _, _ in entries_here if library == "rdg"), None)
        for library, score, error, allocation in entries_here:
            # Two significant digits below 1, so that a ratio of 0.005 does not print as 0.00.
            ratio = "" if not reference else (f"{score / reference:.2f}" if score >= reference
                                              else ratio_below_one(score / reference))
            lines.append(f"| {LIBRARIES.get(library, library)} | {number(score)} | {number(error)} | "
                         f"{number(allocation)} | {ratio} |")
        lines.append("")
    return "\n".join(lines)


def main():
    text = render(newest_result())
    if "--check" in sys.argv[1:]:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            sys.exit("RESULTS.md is not what the newest result gives: run python3 -I scripts/report.py.")
        print("RESULTS.md matches the newest result.")
        return
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)} from {newest_result().relative_to(ROOT)}.")


if __name__ == "__main__":
    main()
