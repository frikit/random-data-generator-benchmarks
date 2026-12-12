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
and mode, the commit of this repository, the version of core (and its commit for a development build), and the
library versions. What the machine does not tell is written as "not recorded", never guessed. The heap is asked of
the forks' JVM in one more start of it, which gets the heap and collector options of the forks and no other, so that
it writes no file of its own and none of theirs.
Where that start could answer something else than the forks had, it is not made and the heap is "not recorded",
with the reason: JAVA_TOOL_OPTIONS, JDK_JAVA_OPTIONS or _JAVA_OPTIONS set for the run, two options for one thing
among those of the forks, or an option not known here.

scripts/run.sh calls it on each run before moving the files into results/; scripts/check.sh runs --self-test.
"""

import argparse
import datetime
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


# The options of the forks that the heap probe gives the JVM again, those that size the heap or choose the collector,
# each under the JVM flag it sets. -Xms is under two: it sets the initial and the smallest size of the heap. They
# are matched whole, with ASCII digits ([0-9], where \d and \w would take any script's), so that an option is in
# this list only as the JVM reads it.
SIZE = r"[0-9]+[kKmMgGtT]?"
SHARE = r"[0-9]+(\.[0-9]+)?"
SIZES_HEAP = (
    ("InitialHeapSize", re.compile(rf"-Xms{SIZE}|-XX:InitialHeapSize={SIZE}")),
    ("MinHeapSize", re.compile(rf"-Xms{SIZE}|-XX:MinHeapSize={SIZE}")),
    ("MaxHeapSize", re.compile(rf"-Xmx{SIZE}|-XX:MaxHeapSize={SIZE}")),
    ("MaxRAM", re.compile(rf"-XX:MaxRAM={SIZE}")),
    ("InitialRAMPercentage", re.compile(rf"-XX:InitialRAM(Percentage|Fraction)={SHARE}")),
    ("MinRAMPercentage", re.compile(rf"-XX:MinRAM(Percentage|Fraction)={SHARE}")),
    ("MaxRAMPercentage", re.compile(rf"-XX:MaxRAM(Percentage|Fraction)={SHARE}")),
    ("the collector", re.compile(r"-XX:[+-](" + "|".join(COLLECTORS) + ")")),
)
# The options that are known to leave the heap and the collector as they are: system properties, which are what
# Gradle gives the JVM of a run and JMH records for its forks; the module options; the thread stack size; and the
# options that write a log or a dump. The probe leaves them out. Every option that is neither here nor in
# SIZES_HEAP may size the heap for all this script knows, however it is written (-mx96m is -Xmx96m to the JVM).
LEAVES_HEAP = re.compile(r"-D.*|--add-(modules|opens|exports|reads)=.*|--enable-native-access=.*|--enable-preview"
                         rf"|-Xss{SIZE}|-Xlog(:.*)?|-Xloggc:.*|-XX:[+-]HeapDumpOnOutOfMemoryError"
                         r"|-XX:HeapDumpPath=.*|-XX:ErrorFile=.*")
# Where a JVM takes more options from: the first two before its command line, the last after it.
OPTION_VARIABLES = ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")


def fork_heap(entries, environment=None):
    """What the forks' JVM reports for the heap and collector options JMH recorded, or "not recorded" with the reason
    when that could differ from what the forks had; asked before the options are redacted.

    The JVM is started once more, to print its flags, and that start must leave alone what the forks wrote: it gets
    the heap and collector options of the forks and no other, since an option such as -Xlog:gc:file= would empty the
    log of the measurement, and it does not read the environment variables that give a JVM more options.

    The answer is that of the forks only if those options, in any order, are all that sized their heap. So nothing
    is asked and nothing guessed when the forks had an option that is not known here to leave the heap alone
    (every recorded option is either one the probe gives again, in SIZES_HEAP, or one in LEAVES_HEAP); when one of
    those environment variables is set, as it then was for the forks, which read it before or after their command
    line whatever JMH recorded; or when two recorded options set one thing. The last one a JVM reads wins, and two
    for one thing is what an option from the environment leaves in jmh.json (JMH passes the options of its own JVM
    on to the forks), where it does not say that the forks read that option once more, nor where. The environment
    is that of this script, which scripts/run.sh starts in the environment of the measurement.
    """
    recorded = [(entry.get("jvm"), entry.get("jvmArgs")) for entry in entries]
    if any(not isinstance(arguments, list) or not all(isinstance(argument, str) for argument in arguments)
           for _, arguments in recorded):
        return NOT_RECORDED + " (the JVM arguments of the forks in jmh.json are not a list of options)"
    jvms = {(jvm, tuple(arguments)) for jvm, arguments in recorded}
    if len(jvms) != 1 or not isinstance(next(iter(jvms))[0], str) or not next(iter(jvms))[0]:
        return NOT_RECORDED
    jvm, arguments = next(iter(jvms))
    environment = dict(os.environ if environment is None else environment)
    sizing = [argument for argument in arguments if any(sets.fullmatch(argument) for _, sets in SIZES_HEAP)]
    if any(argument not in sizing and not LEAVES_HEAP.fullmatch(argument) for argument in arguments):
        return NOT_RECORDED + " (the forks had a JVM option whose effect on the heap is not known to scripts/redact.py)"
    given = [name for name in OPTION_VARIABLES if environment.get(name, "").strip()]
    if given:
        return (f"{NOT_RECORDED} ({' and '.join(given)} set when the run was measured: the forks took JVM options "
                "from there as well, before or after the recorded ones)")
    for flag, sets in SIZES_HEAP:
        if len([argument for argument in sizing if sets.fullmatch(argument)]) > 1:
            return (f"{NOT_RECORDED} (the forks had more than one JVM option for {flag}: the last one a JVM reads "
                    "wins, and jmh.json does not say for certain which that was)")
    for name in OPTION_VARIABLES:
        environment.pop(name, None)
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
    # A release from Maven Central is named by its version; a development build also by the core commit it was built
    # from (coreRevision).
    core = properties["coreVersion"]
    if "coreRevision" in properties:
        core += f", commit {properties['coreRevision']}"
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
        f"| random-data-generator-core | {core} |",
        "",
        "Library versions measured (gradle/libs.versions.toml):",
        "",
    ]
    lines += [f"- {name} {versions[name]}" for name in MEASURED]
    return "\n".join(lines) + "\n"


def context():
    return str(pathlib.Path.home()), getpass.getuser(), socket.gethostname().split(".")[0]


# The day and the start time of a run as scripts/run.sh gives them, in ASCII digits, which \d would not say.
DAY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
MOMENT = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z")


def exists(form, text):
    """Whether a text has the form of a day or of a time and names one that a calendar and a clock have."""
    found = form.fullmatch(text)
    try:
        datetime.datetime(*(int(part) for part in found.groups()))
    except (AttributeError, ValueError):
        return False
    return True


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


def without_options(environment):
    """An environment without the variables a JVM takes options from: the self-test must not depend on its shell."""
    return {name: value for name, value in environment.items() if name not in OPTION_VARIABLES}


def self_test_heap_probe():
    """Asking for the heap of the forks leaves alone what the forks wrote: an existing GC log survives, and only heap
    and collector options are asked again. Where the answer could differ from what the forks had (an option in the
    environment, two options for one thing, an option not known here), no JVM is started and the heap is "not
    recorded", with the reason. Checked on a stand-in for a JVM, and on the JDK of JAVA_HOME where there is one."""
    def failed(message):
        sys.exit("redact.py self-test failed: the heap probe " + message)

    plain = without_options(os.environ)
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

        def not_asked(case, arguments, reason, environment=plain):
            """Forks with these arguments, measured in this environment, have a heap that is not recorded, for this
            reason, and no JVM was started to find that out: the stand-in was not, and the log is as it was."""
            for jvm in jvms:
                asked.unlink(missing_ok=True)
                log.write_text("written by a measured fork\n", encoding="utf-8")
                found = fork_heap([{"jvm": jvm, "jvmArgs": arguments}], environment)
                if not (found.startswith(NOT_RECORDED + " (") and reason in found):
                    failed(f"gave '{found}' for {case}")
                if asked.exists() or log.read_text(encoding="utf-8") != "written by a measured fork\n":
                    failed(f"started a JVM for {case}")

        for jvm in jvms:
            log.write_text("written by a measured fork\n", encoding="utf-8")
            found = fork_heap([{"jvm": jvm, "jvmArgs": ["-Dfile.encoding=UTF-8", logging]}], plain)
            if log.read_text(encoding="utf-8") != "written by a measured fork\n":
                failed("overwrote the GC log of the forks")
            if not re.fullmatch(r"[\d,]+ MiB initial, [\d,]+ MiB maximum, .+ \(the JVM's choice .+\)", found):
                failed(f"gave '{found}' for forks with a GC log")
            # A variable that is set to nothing gives a JVM no option.
            found = fork_heap([{"jvm": jvm, "jvmArgs": []}], dict(plain, JAVA_TOOL_OPTIONS="", _JAVA_OPTIONS=" "))
            if not re.fullmatch(r"[\d,]+ MiB initial, [\d,]+ MiB maximum, .+ \(the JVM's choice .+\)", found):
                failed(f"gave '{found}' for forks measured with empty option variables")
        # Heap and collector options are asked again, in their order; the others are not.
        found = fork_heap([{"jvm": str(stand_in), "jvmArgs": [
            "-Xms1g", "-Dfile.encoding=UTF-8", "-XX:MaxRAMPercentage=50", "-XX:+HeapDumpOnOutOfMemoryError",
            f"-XX:HeapDumpPath={root}", "-Xss2m", "-XX:+UseParallelGC", "--add-modules=ALL-DEFAULT"]}], plain)
        if asked.read_text(encoding="utf-8").split() != [
                "-Xms1g", "-XX:MaxRAMPercentage=50", "-XX:+UseParallelGC", "-XX:+PrintFlagsFinal", "-version"]:
            failed(f"asked the JVM with: {asked.read_text(encoding='utf-8')}")
        if not found.endswith("(set by a JVM argument)"):
            failed(f"gave '{found}' for forks with heap options")

        # What Gradle gives the JVM of a run, and JMH records for its forks: properties, which size no heap.
        for jvm in jvms:
            found = fork_heap([{"jvm": jvm, "jvmArgs": [
                "-Dfile.encoding=UTF-8", "-Duser.country=DE", "-Duser.language=de", "-Duser.variant"]}], plain)
            if not re.fullmatch(r"[\d,]+ MiB initial, [\d,]+ MiB maximum, .+ \(the JVM's choice .+\)", found):
                failed(f"gave '{found}' for forks with the arguments of a run")

        # An option that is not known here to leave the heap alone, however it is written: -mx96m is how the JVM
        # also reads -Xmx96m, and JMH records it as it was given.
        for arguments in (["-XX:ActiveProcessorCount=1"], ["-mx96m"], ["-ms64m"], ["-mx96m", "-Xmx256m"],
                          ["-Xmx256m", "-ss2m"], ["-server"], ["-Xmn64m"], ["-XX:NewSize=64m"], ["@options"],
                          ["-javaagent:agent.jar"], ["-XX:+UseAdaptiveSizePolicyWithSystemGC"], ["-XX:+UseZGC "],
                          ["-Xmx"], ["-Xmx96x"], ["-Xmx96m\n"], ["-Xmx９６m"], ["-XX:MaxRAMPercentage=half"],
                          ["--add-opens", "java.base/java.lang=ALL-UNNAMED"], [""]):
            not_asked(f"forks with {arguments}", arguments, "not known")
        # Arguments that are not a list of options at all.
        for arguments in ([96], [["-Xmx96m"]], [None], "-Xmx96m", {"-Xmx96m": 1}, 96):
            not_asked(f"forks whose jvmArgs are {arguments!r}", arguments, "not a list of options")
        # An option in the environment of the run: the forks read it before their command line, or after it
        # (_JAVA_OPTIONS, which then wins), and jmh.json records neither. Whatever the variable holds and whatever
        # was recorded: here a maximum that the forks did not get, and a GC log.
        for variable in OPTION_VARIABLES:
            for value in ("-Xmx96m", logging):
                for arguments in (["-Xmx256m"], ["-Xmx96m", "-Xmx256m"], [], [logging]):
                    not_asked(f"forks {arguments} measured with {variable}={value}", arguments,
                              f"{variable} set when the run was measured", dict(plain, **{variable: value}))
        not_asked("forks measured with two option variables", [], "JAVA_TOOL_OPTIONS and _JAVA_OPTIONS set",
                  dict(plain, JAVA_TOOL_OPTIONS="-Xmx1g", _JAVA_OPTIONS="-Xmx2g"))
        # Two options for one thing, by what they set and not by how they are written.
        for flag, arguments in (
                ("MaxHeapSize", ["-Xmx96m", "-Xmx256m"]),
                ("MaxHeapSize", ["-Xmx256m", "-Xmx256m"]),
                ("MaxHeapSize", ["-Xmx256m", "-Dfile.encoding=UTF-8", "-XX:MaxHeapSize=96m"]),
                ("InitialHeapSize", ["-Xms64m", "-XX:InitialHeapSize=128m"]),
                ("MinHeapSize", ["-XX:MinHeapSize=64m", "-Xms128m"]),
                ("MaxRAM", ["-XX:MaxRAM=4g", "-XX:MaxRAM=8g"]),
                ("MaxRAMPercentage", ["-XX:MaxRAMPercentage=50", "-XX:MaxRAMFraction=4"]),
                ("InitialRAMPercentage", ["-XX:InitialRAMPercentage=5", "-XX:InitialRAMPercentage=10"]),
                ("MinRAMPercentage", ["-XX:MinRAMPercentage=50", "-XX:MinRAMFraction=2"]),
                ("the collector", ["-XX:+UseParallelGC", "-XX:+UseSerialGC"]),
                ("the collector", ["-XX:+UseParallelGC", "-XX:-UseG1GC"])):
            not_asked(f"forks with {arguments}", arguments, f"more than one JVM option for {flag}")
        # One option for each thing is no conflict: a size of its own for the start and for the maximum.
        asked.unlink(missing_ok=True)
        found = fork_heap([{"jvm": str(stand_in), "jvmArgs": ["-Xms64m", "-Xmx256m", "-XX:MaxRAM=8g"]}], plain)
        if not asked.exists() or not found.endswith("(set by a JVM argument)"):
            failed(f"gave '{found}' for forks with one option for each of three things")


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
        (fork_heap([{"jvm": "/no/such/java", "jvmArgs": []}], without_options(os.environ)), NOT_RECORDED),
        (fork_heap([{"jvm": "/a/java", "jvmArgs": []}, {"jvm": "/b/java", "jvmArgs": []}],
                   without_options(os.environ)), NOT_RECORDED),
        (fork_heap([{"jvmArgs": []}], without_options(os.environ)), NOT_RECORDED),
        (fork_heap([{"jvm": 21, "jvmArgs": []}], without_options(os.environ)), NOT_RECORDED),
        (fork_heap([{"jvm": "/a/java"}], without_options(os.environ)),
         NOT_RECORDED + " (the JVM arguments of the forks in jmh.json are not a list of options)"),
        (machine_of_mac("Apple M3 Pro", "38654705664", 12), ("Apple M3 Pro, 12 logical cores", "36 GiB")),
        # sysctl prints nothing where it is missing, fails or may not be asked: the other fields stay.
        (machine_of_mac("Apple M3 Pro", "", 12), ("Apple M3 Pro, 12 logical cores", NOT_RECORDED)),
        (machine_of_mac("", "", 12), ("model not recorded, 12 logical cores", NOT_RECORDED)),
    ]
    for actual, wanted in checks:
        if actual != wanted:
            sys.exit(f"redact.py self-test failed: {actual!r} is not {wanted!r}")
    # The day and the start time of a run exist, and are written in the one form scripts/run.sh gives them.
    for form, text, wanted in (
            (DAY, "2026-12-05", True), (DAY, "2028-02-29", True), (DAY, "2026-02-29", False),
            (DAY, "2026-12-99", False), (DAY, "2026-13-01", False), (DAY, "0000-12-05", False),
            (DAY, "2026-12-5", False), (DAY, "２０２６-12-05", False), (DAY, "2026-12-05\n", False),
            (DAY, "2026-12-05T10:00:00Z", False), (DAY, "", False),
            (MOMENT, "2026-12-05T14:03:22Z", True), (MOMENT, "2026-12-05T23:59:59Z", True),
            (MOMENT, "2026-12-99T29:75:00Z", False), (MOMENT, "2026-12-05T29:75:00Z", False),
            (MOMENT, "2026-12-05T23:59:60Z", False), (MOMENT, "2026-12-05T24:00:00Z", False),
            (MOMENT, "2026-02-30T10:00:00Z", False), (MOMENT, "2026-12-05T10:00:00", False),
            (MOMENT, "２０２６-12-05T10:00:00Z", False), (MOMENT, "2026-12-05T10:00:00Z\n", False),
            (MOMENT, "2026-12-05", False)):
        if exists(form, text) != wanted:
            sys.exit(f"redact.py self-test failed: {text!r} {'does not exist' if wanted else 'exists'}")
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
    # Before a file is changed: the day becomes the heading of environment.md and the name of the run's directory,
    # and by the start time scripts/report.py knows the newest run.
    if not exists(DAY, options.date):
        sys.exit(f"--date must be a day that exists, written like 2026-12-05, not '{options.date}'.")
    if not exists(MOMENT, options.started):
        sys.exit(f"--started must be a UTC time that exists, written like 2026-12-05T14:03:22Z, not "
                 f"'{options.started}'.")
    home, user, host = context()
    # The forks' JVM is asked for its heap before its path is redacted.
    entries = json.loads((run / "jmh.json").read_text(encoding="utf-8"))
    forks = fork_heap(entries)
    for name in ("jmh.json", "jmh.txt"):
        path = run / name
        path.write_text(redact(path.read_text(encoding="utf-8"), home, user, host, str(repo)), encoding="utf-8")
    text = environment(entries, options.date, options.started, repo, options.protocol, options.include,
                       options.commit, forks)
    (run / "environment.md").write_text(redact(text, home, user, host, str(repo)), encoding="utf-8")


if __name__ == "__main__":
    main()
