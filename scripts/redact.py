"""Remove machine details from a run's output, and write its environment.md.

Usage: python3 -I scripts/redact.py <run directory> <repository root> --protocol <JMH options>
           --include <benchmarks regex> --date <YYYY-MM-DD> --started <UTC time, YYYY-MM-DDTHH:MM:SSZ>
           --commit <the benchmarks' commit>
       python3 -I scripts/redact.py --self-test

A committed result names no home path, user name or host name: JMH records the JVM's path and arguments (Gradle
passes the machine's locale among them), and jmh.txt ends with the path it was saved to. The package name
io.github.frikit.rdg is public and stays, even where the login name is part of it.

environment.md records when the run started, by which scripts/report.py knows the newest run, and what two runs
must share to be compared: the protocol, the JDK, the heap and collector of the forks, the machine, its power source
and mode, the commit of this repository and of core, and the library versions. What the machine does not tell is
written as "not recorded", never guessed. The heap is asked of the forks' JVM in one more start of it, which gets
the heap and collector options of the forks and no other, so that it writes no file of its own and none of theirs.

scripts/run.sh calls it on each run before moving the files into results/; scripts/check.sh runs --self-test.
"""

import argparse
import getpass
import json
import os
import pathlib
import platform
import re
import socket
import subprocess
import sys
import tempfile

PACKAGE = "io.github.frikit.rdg"
# The libraries measured, as named in gradle/libs.versions.toml; build tools are not listed.
MEASURED = ["jmh", "datafaker", "javafaker", "kotlin-faker", "mockneat", "jfairy", "easy-random", "k-random",
            "instancio", "podam", "javafixture", "snakeyaml"]


def redact(text, home, user, host, repo):
    text = text.replace(PACKAGE, "\0")
    text = text.replace(repo, ".")
    text = text.replace(home, "~")
    # The JDK's path: "jvm" in jmh.json, "# VM invoker" in jmh.txt.
    text = re.sub(r'("jvm" : ")[^"]*(")', r"\1<jdk>/bin/java\2", text)
    text = re.sub(r"(# VM invoker: ).*", r"\1<jdk>/bin/java", text)
    text = re.sub(r"-Duser\.(country|language|variant|region)=[^\s\",]*", r"-Duser.\1=<redacted>", text)
    # The host first: its name can contain the login name.
    for word in (host, user):
        if len(word) >= 3:
            text = re.sub(r"\b" + re.escape(word) + r"\b", "<redacted>", text)
    return text.replace("\0", PACKAGE)


NOT_RECORDED = "not recorded"
COLLECTORS = {"UseG1GC": "G1", "UseParallelGC": "Parallel", "UseSerialGC": "Serial", "UseZGC": "ZGC",
              "UseShenandoahGC": "Shenandoah", "UseEpsilonGC": "Epsilon"}


def output_of(command, environment=None):
    """What a command prints, or nothing when it is missing, fails or hangs: a probe never ends a finished run."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=60, env=environment).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def sysctl(name):
    return output_of(["sysctl", "-n", name]).strip()


def heap(flags, arguments=()):
    """The heap and collector in the output of java -XX:+PrintFlagsFinal, and who chose the heap."""
    found = {name: (value, origin) for name, value, origin in
             re.findall(r"^\s*\S+\s+(\w+)\s+:?=\s+(\S+)\s+\{[^}]*\}\s+\{([^}]*)\}", flags, re.MULTILINE)}
    try:
        initial, maximum = (int(found[name][0]) // 1024 ** 2 for name in ("InitialHeapSize", "MaxHeapSize"))
    except (KeyError, ValueError):
        return NOT_RECORDED
    collector = next((label for flag, label in COLLECTORS.items() if found.get(flag, ("",))[0] == "true"),
                     "collector " + NOT_RECORDED)
    sized = ("command line" in (found["InitialHeapSize"][1], found["MaxHeapSize"][1])
             or any(re.match(r"-Xm[sx]|-XX:\w*(HeapSize|RAM)", argument) for argument in arguments))
    chosen = "set by a JVM argument" if sized else "the JVM's choice for this machine, no heap argument"
    return f"{initial:,} MiB initial, {maximum:,} MiB maximum, {collector} ({chosen})"


# The options of the forks that the heap probe gives the JVM again: those that size the heap or choose the collector.
SIZES_HEAP = re.compile(r"-Xm[sx]\w+|-XX:(Initial|Max|Min)HeapSize=\w+|-XX:MaxRAM=\w+"
                        r"|-XX:(Initial|Max|Min)RAM(Percentage|Fraction)=[\w.]+|-XX:[+-]Use\w+GC")
# -X options that leave the heap and the collector as they are. The probe leaves them out: most of them write a file.
LEAVES_HEAP = re.compile(r"-Xlog(:.*)?|-Xloggc:.*|-XX:[+-]HeapDumpOnOutOfMemoryError|-XX:HeapDumpPath=.*"
                         r"|-XX:ErrorFile=.*|-Xss\w+")
# Where a JVM takes more options from. The forks recorded the options they took from there among their arguments.
OPTION_VARIABLES = ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")


def fork_heap(entries):
    """What the forks' JVM reports for the heap and collector options JMH recorded; asked before those are redacted.

    The JVM is started once more, to print its flags, and that start must leave alone what the forks wrote: it gets
    the heap and collector options of the forks and no other, since an option such as -Xlog:gc:file= would empty the
    log of the measurement, and it does not read the environment variables that give a JVM more options. When the
    forks had an -X option whose effect on the heap is not known here, nothing is asked and nothing guessed.
    """
    jvms = {(entry.get("jvm"), tuple(entry.get("jvmArgs") or ())) for entry in entries}
    if len(jvms) != 1 or not next(iter(jvms))[0]:
        return NOT_RECORDED
    jvm, arguments = next(iter(jvms))
    sizing = [argument for argument in arguments if SIZES_HEAP.fullmatch(argument)]
    if any(argument.startswith("-X") and argument not in sizing and not LEAVES_HEAP.fullmatch(argument)
           for argument in arguments):
        return NOT_RECORDED + " (the forks had a JVM option whose effect on the heap is not known to scripts/redact.py)"
    environment = {name: value for name, value in os.environ.items() if name not in OPTION_VARIABLES}
    return heap(output_of([jvm, *sizing, "-XX:+PrintFlagsFinal", "-version"], environment), sizing)


def power_of_mac(battery, settings):
    """The power source in the output of pmset -g batt, and the mode in that of pmset -g."""
    source = re.search(r"Now drawing from '([^']+)'", battery)
    mode = re.search(r"^\s*(lowpowermode|powermode)\s+(\d+)\s*$", settings, re.MULTILINE)
    names = {"powermode": {"0": "power mode automatic", "1": "low power mode", "2": "high power mode"},
             "lowpowermode": {"0": "low power mode off", "1": "low power mode on"}}
    parts = [source.group(1) if source else "power source " + NOT_RECORDED,
             names[mode.group(1)].get(mode.group(2), f"{mode.group(1)} {mode.group(2)}") if mode
             else "power mode " + NOT_RECORDED]
    return NOT_RECORDED if not source and not mode else ", ".join(parts)


def power_of_linux():
    """Mains or battery from /sys/class/power_supply, and the CPU frequency governor."""
    supplies = pathlib.Path("/sys/class/power_supply")
    online = [(supply / "online").read_text().strip() for supply in supplies.glob("*")
              if (supply / "type").is_file() and (supply / "type").read_text().strip() == "Mains"
              and (supply / "online").is_file()]
    governor = pathlib.Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    parts = [("mains power" if "1" in online else "battery power") if online else "power source " + NOT_RECORDED,
             f"CPU governor {governor.read_text().strip()}" if governor.is_file() else "power mode " + NOT_RECORDED]
    return NOT_RECORDED if not online and not governor.is_file() else ", ".join(parts)


def power():
    try:
        if platform.system() == "Darwin":
            return power_of_mac(output_of(["pmset", "-g", "batt"]), output_of(["pmset", "-g"]))
        if platform.system() == "Linux":
            return power_of_linux()
    except (OSError, ValueError):
        pass
    return NOT_RECORDED


def machine_of_mac(brand, memory, cores):
    """The CPU and the memory from what sysctl -n prints for machdep.cpu.brand_string and for hw.memsize, a number
    of bytes. Either is empty when sysctl is missing, fails or may not be asked, and is then not recorded."""
    try:
        size = f"{int(memory) // 1024 ** 3} GiB"
    except ValueError:
        size = NOT_RECORDED
    return f"{brand or 'model ' + NOT_RECORDED}, {cores} logical cores", size


def machine():
    if platform.system() == "Darwin":
        return machine_of_mac(sysctl("machdep.cpu.brand_string"), sysctl("hw.memsize"), os.cpu_count())
    cpu = next((line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")),
               platform.processor())
    memory = next(int(line.split()[1]) for line in open("/proc/meminfo") if line.startswith("MemTotal"))
    return f"{cpu}, {os.cpu_count()} logical cores", f"{memory // 1024 ** 2} GiB"


def environment(entries, date, started, repo, protocol, include, commit, forks):
    jdks = sorted({f"{e.get('vmName')} {e.get('jdkVersion')} ({e.get('vmVersion')})" for e in entries})
    properties = dict(line.split("=", 1) for line in (repo / "gradle.properties").read_text().splitlines()
                      if "=" in line and not line.startswith("#"))
    versions = dict(re.findall(r'^([a-z-]+) = "([^"]+)"', (repo / "gradle/libs.versions.toml").read_text(),
                               re.MULTILINE))
    cpu, memory = machine()
    lines = [
        f"# Environment of the run of {date}",
        "",
        "| | |",
        "|:---|:---|",
        f"| Started | {started} |",
        f"| Protocol | `{protocol}` |",
        f"| Benchmarks | `{include}`, {len(entries)} measured |",
        f"| JDK of the forks | {'; '.join(jdks)} |",
        f"| Heap of the forks | {forks} |",
        f"| OS | {platform.system()} {platform.release()} |",
        f"| Architecture | {platform.machine()} |",
        f"| CPU | {cpu} |",
        f"| Memory | {memory} |",
        f"| Power | {power()} |",
        f"| random-data-generator-benchmarks | commit {commit} |",
        f"| random-data-generator-core | {properties['coreVersion']}, commit {properties['coreRevision']} |",
        "",
        "Library versions measured (gradle/libs.versions.toml):",
        "",
    ]
    lines += [f"- {name} {versions[name]}" for name in MEASURED]
    return "\n".join(lines) + "\n"


def context():
    return str(pathlib.Path.home()), getpass.getuser(), socket.gethostname().split(".")[0]


# A stand-in for a JVM in the self-test. Like a JVM, it empties the log of every -Xlog:...:file=<log> option that
# reaches it, on its command line or in one of the environment variables a JVM reads; it lists the arguments it
# was given in the file "asked" beside it, and prints the flags of a JVM that was given no heap option.
STAND_IN_JVM = """#!/bin/sh
for option in "$@" $JAVA_TOOL_OPTIONS $JDK_JAVA_OPTIONS $_JAVA_OPTIONS; do
  case "$option" in
    -Xlog:*file=*) log="${option#*file=}"; : > "${log%%:*}" ;;
  esac
done
echo "$*" > "$(dirname "$0")/asked"
echo "   size_t InitialHeapSize      = 1073741824      {product} {ergonomic}"
echo "   size_t MaxHeapSize          = 17179869184     {product} {ergonomic}"
echo "     bool UseG1GC              = true            {product} {ergonomic}"
"""


def self_test_heap_probe():
    """Asking for the heap of the forks leaves alone what the forks wrote: an existing GC log survives, whether the
    forks were given it as an argument or through the environment, and only heap and collector options are asked
    again. Checked on a stand-in for a JVM, and on the JDK of JAVA_HOME where there is one."""
    def failed(message):
        sys.exit("redact.py self-test failed: the heap probe " + message)

    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        stand_in = root / "java"
        stand_in.write_text(STAND_IN_JVM, encoding="utf-8")
        stand_in.chmod(0o755)
        asked = root / "asked"
        log = root / "gc.log"
        logging = f"-Xlog:gc:file={log}:none:filecount=0"
        jvms = [str(stand_in)]
        if os.environ.get("JAVA_HOME") and (pathlib.Path(os.environ["JAVA_HOME"]) / "bin" / "java").is_file():
            jvms.append(str(pathlib.Path(os.environ["JAVA_HOME"]) / "bin" / "java"))
        for jvm in jvms:
            for variable in (None, "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS"):
                log.write_text("written by a measured fork\n", encoding="utf-8")
                before = os.environ.get(variable) if variable else None
                if variable:
                    os.environ[variable] = logging
                try:
                    # A JVM records the options of its environment among its arguments.
                    found = fork_heap([{"jvm": jvm, "jvmArgs": ["-Dfile.encoding=UTF-8", logging]}])
                finally:
                    if variable and before is None:
                        del os.environ[variable]
                    elif variable:
                        os.environ[variable] = before
                given = f"with the log option as an argument{' and in ' + variable if variable else ''}"
                if log.read_text(encoding="utf-8") != "written by a measured fork\n":
                    failed(f"overwrote the GC log of the forks, {given}")
                if not re.fullmatch(r"[\d,]+ MiB initial, [\d,]+ MiB maximum, .+ \(the JVM's choice .+\)", found):
                    failed(f"gave '{found}', {given}")
        # Heap and collector options are asked again, in their order; the others are not.
        found = fork_heap([{"jvm": str(stand_in), "jvmArgs": [
            "-Xms1g", "-Dfile.encoding=UTF-8", "-XX:MaxRAMPercentage=50", "-XX:+HeapDumpOnOutOfMemoryError",
            f"-XX:HeapDumpPath={root}", "-Xss2m", "-XX:+UseParallelGC", "--add-modules=ALL-DEFAULT"]}])
        if asked.read_text(encoding="utf-8").split() != [
                "-Xms1g", "-XX:MaxRAMPercentage=50", "-XX:+UseParallelGC", "-XX:+PrintFlagsFinal", "-version"]:
            failed(f"asked the JVM with: {asked.read_text(encoding='utf-8')}")
        if not found.endswith("(set by a JVM argument)"):
            failed(f"gave '{found}' for forks with heap options")
        # An option that may change the heap in a way this script does not know: nothing is asked, nothing guessed.
        asked.unlink()
        found = fork_heap([{"jvm": str(stand_in), "jvmArgs": ["-XX:ActiveProcessorCount=1"]}])
        if asked.exists() or not found.startswith(NOT_RECORDED):
            failed(f"gave '{found}' for forks with an option it does not know")


def self_test():
    self_test_heap_probe()
    home, user, host = "/Users/frikit", "frikit", "frikit-laptop"
    sample = ('"benchmark" : "io.github.frikit.rdg.benchmarks.ValueBenchmark.email_rdg",\n'
              '"jvm" : "/Users/frikit/.gradle/jdks/temurin-21/bin/java",\n'
              '"jvmArgs" : ["-Duser.country=DE", "-Duser.language=de"],\n'
              "# VM invoker: /Library/Java/temurin-21/bin/java\n"
              "Run by frikit on frikit-laptop\n"
              "Benchmark result is saved to /Users/frikit/IdeaProjects/bench/build/run/jmh.json\n")
    out = redact(sample, home, user, host, "/Users/frikit/IdeaProjects/bench")
    expected = ('"benchmark" : "io.github.frikit.rdg.benchmarks.ValueBenchmark.email_rdg",\n'
                '"jvm" : "<jdk>/bin/java",\n'
                '"jvmArgs" : ["-Duser.country=<redacted>", "-Duser.language=<redacted>"],\n'
                "# VM invoker: <jdk>/bin/java\n"
                "Run by <redacted> on <redacted>\n"
                "Benchmark result is saved to ./build/run/jmh.json\n")
    if out != expected:
        sys.exit("redact.py self-test failed:\n" + out)
    flags = ("   size_t InitialHeapSize      = 1073741824      {product} {ergonomic}\n"
             "   size_t MaxHeapSize          = 17179869184     {product} {ergonomic}\n"
             "     bool UseG1GC              = true            {product} {ergonomic}\n"
             "     bool UseParallelGC        = false           {product} {default}\n")
    checks = [
        (heap(flags),
         "1,024 MiB initial, 16,384 MiB maximum, G1 (the JVM's choice for this machine, no heap argument)"),
        (heap(flags.replace("17179869184     {product} {ergonomic}", "2147483648      {product} {command line}")),
         "1,024 MiB initial, 2,048 MiB maximum, G1 (set by a JVM argument)"),
        (heap(flags, ["-Dfile.encoding=UTF-8", "-XX:MaxRAMPercentage=50"]),
         "1,024 MiB initial, 16,384 MiB maximum, G1 (set by a JVM argument)"),
        (heap(""), NOT_RECORDED),
        (power_of_mac("Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t98%; charging\n",
                      " sleep                0 (sleep prevented by an application)\n powermode            0\n"),
         "AC Power, power mode automatic"),
        (power_of_mac("Now drawing from 'Battery Power'\n", " lowpowermode         1\n"),
         "Battery Power, low power mode on"),
        (power_of_mac("Now drawing from 'AC Power'\n", " sleep 0\n"), "AC Power, power mode not recorded"),
        (power_of_mac("", ""), NOT_RECORDED),
        (fork_heap([{"jvm": "/no/such/java", "jvmArgs": []}]), NOT_RECORDED),
        (fork_heap([{"jvm": "/a/java"}, {"jvm": "/b/java"}]), NOT_RECORDED),
        (machine_of_mac("Apple M3 Pro", "38654705664", 12), ("Apple M3 Pro, 12 logical cores", "36 GiB")),
        # sysctl prints nothing where it is missing, fails or may not be asked: the other fields stay.
        (machine_of_mac("Apple M3 Pro", "", 12), ("Apple M3 Pro, 12 logical cores", NOT_RECORDED)),
        (machine_of_mac("", "", 12), ("model not recorded, 12 logical cores", NOT_RECORDED)),
    ]
    for actual, wanted in checks:
        if actual != wanted:
            sys.exit(f"redact.py self-test failed: {actual!r} is not {wanted!r}")
    print("redact.py self-test passed.")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Remove machine details from a run and write its environment.md.")
    parser.add_argument("run", type=pathlib.Path, help="the directory that holds jmh.json and jmh.txt")
    parser.add_argument("repo", type=pathlib.Path, help="the repository root")
    for option in ("protocol", "include", "date", "started", "commit"):
        parser.add_argument("--" + option, required=True)
    options = parser.parse_args()
    run, repo = options.run, options.repo
    home, user, host = context()
    # The forks' JVM is asked for its heap before its path is redacted.
    entries = json.loads((run / "jmh.json").read_text(encoding="utf-8"))
    forks = fork_heap(entries)
    for name in ("jmh.json", "jmh.txt"):
        path = run / name
        path.write_text(redact(path.read_text(encoding="utf-8"), home, user, host, str(repo)), encoding="utf-8")
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", options.started):
        sys.exit(f"--started must be a UTC time like 2026-12-05T14:03:22Z, not '{options.started}'.")
    text = environment(entries, options.date, options.started, repo, options.protocol, options.include,
                       options.commit, forks)
    (run / "environment.md").write_text(redact(text, home, user, host, str(repo)), encoding="utf-8")


if __name__ == "__main__":
    main()
