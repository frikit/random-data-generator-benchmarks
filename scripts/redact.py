"""Remove machine details from a run's output, and write its environment.md.

Usage: python3 -I scripts/redact.py <run directory> <repository root> <protocol> <benchmarks regex>
       python3 -I scripts/redact.py --self-test

A committed result names no home path, user name or host name: JMH records the JVM's path and arguments (Gradle
passes the machine's locale among them), and jmh.txt ends with the path it was saved to. The package name
io.github.frikit.rdg is public and stays, even where the login name is part of it.

scripts/run.sh calls it on each run before moving the files into results/; scripts/check.sh runs --self-test.
"""

import getpass
import json
import os
import pathlib
import platform
import re
import socket
import subprocess
import sys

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


def sysctl(name):
    return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True).stdout.strip()


def machine():
    if platform.system() == "Darwin":
        return f"{sysctl('machdep.cpu.brand_string')}, {os.cpu_count()} logical cores", \
            f"{int(sysctl('hw.memsize')) // 1024 ** 3} GiB"
    cpu = next((line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")),
               platform.processor())
    memory = next(int(line.split()[1]) for line in open("/proc/meminfo") if line.startswith("MemTotal"))
    return f"{cpu}, {os.cpu_count()} logical cores", f"{memory // 1024 ** 2} GiB"


def environment(run, date, repo, protocol, include):
    entries = json.loads((run / "jmh.json").read_text(encoding="utf-8"))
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
        f"| Protocol | `{protocol}` |",
        f"| Benchmarks | `{include}`, {len(entries)} measured |",
        f"| JDK of the forks | {'; '.join(jdks)} |",
        f"| OS | {platform.system()} {platform.release()} |",
        f"| Architecture | {platform.machine()} |",
        f"| CPU | {cpu} |",
        f"| Memory | {memory} |",
        f"| random-data-generator-core | {properties['coreVersion']}, commit {properties['coreRevision']} |",
        "",
        "Library versions measured (gradle/libs.versions.toml):",
        "",
    ]
    lines += [f"- {name} {versions[name]}" for name in MEASURED]
    return "\n".join(lines) + "\n"


def context():
    return str(pathlib.Path.home()), getpass.getuser(), socket.gethostname().split(".")[0]


def self_test():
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
    print("redact.py self-test passed.")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    run, repo, protocol, include = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    date = sys.argv[5] if len(sys.argv) > 5 else run.name
    home, user, host = context()
    for name in ("jmh.json", "jmh.txt"):
        path = run / name
        path.write_text(redact(path.read_text(encoding="utf-8"), home, user, host, str(repo)), encoding="utf-8")
    text = environment(run, date, repo, protocol, include)
    (run / "environment.md").write_text(redact(text, home, user, host, str(repo)), encoding="utf-8")


if __name__ == "__main__":
    main()
