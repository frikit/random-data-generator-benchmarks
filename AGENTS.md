# Guide for AI coding agents

This file is for AI coding agents that change random-data-generator-benchmarks. Read it before your first edit.

This repository measures [random-data-generator-core](https://github.com/frikit/random-data-generator-core) against
the other fake-data and object-population libraries of the JVM with JMH, for performance only. The owner runs it
by hand on one machine and commits the results; there is no CI. Its readers rely on one promise above all: **every
library does the same work in a row, prepared the way its own documentation prepares it**, so a number can be
compared with the numbers beside it.

## Rules that are never negotiable

1. **No AI attribution, anywhere.** No `Co-Authored-By` trailer, no "Generated with" line, and no mention of Claude,
   Codex, Copilot, ChatGPT or any other AI tool, or of an AI having written or reviewed the change, in commit
   messages, branch names, pull request titles or bodies, code, comments, docs or results. This file and `CLAUDE.md`
   are the only places that talk to agents; `llms.txt` is an index of the docs and says nothing else.
2. **Conventional Commits**, one logical change per commit, factual messages with no trailers (`feat:`, `fix:`,
   `perf: results of <date>`, `build(deps):`, `docs:`). Never change the git identity (`git config user.*`).
3. **Run `scripts/check.sh` before every commit.** It checks formatting, compiles, runs the tests (`WorkloadTest`,
   `FakerResourcesTest`) under strict dependency verification, and checks the committed results.
4. **Never write or edit a number by hand.** `results/` holds only what `scripts/run.sh` wrote, and `RESULTS.md` only
   what `scripts/report.py` made from it. Never commit a `--quick` run, and never measure on a busy machine and
   publish it.
5. **Performance only.** Compare how fast and how much memory, never which library is better at anything else; the
   README presents tables, not a ranking.
6. **Fairness, for every library alike** ([docs/methodology.md](docs/methodology.md)): state prepared once per JMH
   thread (only a state that grows with every call is built again for each iteration); the fixtures are JavaBeans;
   every list has `Fixtures.LIST_SIZE` elements; no field is left null; structural and semantic workloads stay
   apart; a library without an equivalent workload has no method, not a stand-in that does less. `WorkloadTest`
   must pass for every benchmark method; never weaken it to let one pass.
7. **jqwik is not used.** No jqwik module, and no library that depends on it: Fixture Monkey, which does, is left
   out (owner's decision, 2026-11-30). The test task runs the Jupiter engine only.
8. **No machine detail in a committed result**: no home path, user name or host name, and the JDK's and the
   repository's paths replaced (`scripts/redact.py`, called by `scripts/run.sh`; `scripts/check.sh` fails on them
   and self-tests the redaction). The package name `io.github.frikit.rdg` is public and stays.
9. **Ask before you:** add or remove a library, change a workload or the protocol (forks, iterations, profiler),
   upgrade a dependency, start a full run that will be committed, or merge a pull request. Stop and report instead
   of guessing.
10. **Work on a branch and open a pull request.** Never push to `main` directly, except the owner's own result
    commits, and never force-push a shared branch.

## Start here

| You want to | Read |
| --- | --- |
| Know what is measured and how to run it | [README.md](README.md) |
| Read the latest numbers | [RESULTS.md](RESULTS.md) |
| Understand the fairness rules and the protocol | [Methodology](docs/methodology.md) |
| Add a library or a workload | [Adding a library](docs/adding-a-library.md) |
| Change a version or move the core under test | [How to work](#how-to-work) below |
| See how core is meant to be used | The [documentation site](https://frikit.github.io/random-data-generator-core/) |
| Find any other document | [llms.txt](llms.txt), the index of every document in the repository |

## Before the first command

- **A JDK 21 or later** as `JAVA_HOME` (on macOS, `/usr/libexec/java_home -v 21`).
- **On `PATH`:** `git` and `python3` (`scripts/redact.py`, `scripts/report.py` and the documentation check).
- **Network:** Maven Central and the Gradle Plugin Portal; GitHub when a development build of core is pinned and the
  core checkout lacks its commit.
- **Core:** `coreVersion` (`gradle.properties`) is the release 0.1.0, which the build takes from Maven Central, and
  `scripts/install_core.sh` (which `scripts/check.sh` runs) does nothing. For a development build
  (`0.2.0-dev.<sha12>` with `coreRevision`), it builds core at `coreRevision` from the sibling checkout
  `../random-data-generator-core` (or `RDG_CORE_DIR`) when it has that commit, else from GitHub, and never touches
  the checkout. `RDG_CORE_REINSTALL=1` builds it again.
- **Outside the repository:** `scripts/install_core.sh` writes to `~/.m2/repository`, which every checkout and
  worktree of the family shares. Never run two of it at once, and never two measurements at once.
- **While a measurement runs:** the `jmh` task starts JMH in a JVM of its own, a child of the Gradle daemon that
  runs the build. Never stop that daemon: a `./gradlew --stop` stops the daemons of its own Gradle version that
  are registered in its Gradle user home (by default `~/.gradle`), so it reaches a run from any checkout that
  shares both, and no daemon of another version or another user home. An interrupted run leaves nothing in
  `results/`, where `scripts/run.sh` moves only a finished run; its partial output stays under `build/`
  (`build/run/`, or `build/quick/` for a quick run) until the next run of the same kind removes it.
- **How long:** `scripts/check.sh` a few minutes; `scripts/run.sh --quick` about 5; a full `scripts/run.sh` about
  25, on an otherwise idle machine.

## Repository layout

| Path | What it is |
|:---|:---|
| `src/main/java/io/github/frikit/rdg/benchmarks/Fixtures.java` | The JavaBeans every object library fills: `User` (flat), `Order` (nested) |
| `src/main/java/io/github/frikit/rdg/benchmarks/Libraries.java` | Each object library's prepared JMH state |
| `src/main/java/io/github/frikit/rdg/benchmarks/ValueBenchmark.java` | One value per call: first name, email, street address, full name, phone |
| `src/main/java/io/github/frikit/rdg/benchmarks/ObjectBenchmark.java` | One object per call: flat and nested structural, flat semantic |
| `src/main/java/io/github/frikit/rdg/benchmarks/BulkBenchmark.java` | Batches of 100 and 1000 |
| `src/main/java/io/github/frikit/rdg/benchmarks/Fakers.java` | JavaFaker and DataFaker behind an interface, each in an `IsolatedLibrary` of its own so that it reads its own locale files; `JavaFakerCalls` and `DataFakerCalls` hold their workloads |
| `src/test/java/io/github/frikit/rdg/benchmarks/WorkloadTest.java` | Every benchmark method returns complete, varying results |
| `src/test/java/io/github/frikit/rdg/benchmarks/FakerResourcesTest.java` | JavaFaker and DataFaker return what each returns without the other on the class path |
| `scripts/` | `run.sh` (measure), `redact.py` (machine details out), `report.py` (RESULTS.md), `check.sh` (the gate), `install_core.sh`, `update_verification_metadata.sh`, `verify_contributor_docs.py` (the names the docs give, and `llms.txt`) |
| `results/<YYYY-MM-DD>/` | `jmh.json`, `jmh.txt` and `environment.md` (start time, protocol, JDK, fork heap, machine, power, commits, versions) of each full run |
| `gradle/libs.versions.toml` | The version of every library measured |
| `gradle.properties` | `coreVersion`: the core under test, the release 0.1.0 (with `coreRevision` for a development build) |

Benchmark methods are named `<workload>_<library>`, and `scripts/report.py` reads them that way; a new library or
workload also needs its display name in `report.py`.

## Commands

```bash
export JAVA_HOME=/path/to/jdk-21
scripts/check.sh                          # the gate; required before every commit
./gradlew test                            # the tests only
scripts/run.sh --quick                    # smoke run, writes build/quick/
scripts/run.sh --include 'ObjectBenchmark.*'   # part of a run
scripts/update_verification_metadata.sh   # after a version change
```

## How to work

- **Adding a library or a workload:** follow [docs/adding-a-library.md](docs/adding-a-library.md).
- **Changing a version:** edit `gradle/libs.versions.toml`, run `scripts/update_verification_metadata.sh`, review
  the diff of `gradle/verification-metadata.xml` (every added jar is explained by the change), run
  `scripts/check.sh`. Results measured before the change keep their versions in their `environment.md`.
- **Moving the core under test:** to another release, change `coreVersion` and run
  `scripts/update_verification_metadata.sh`; to a development build, set `coreVersion`
  (`<X.Y.Z>-dev.<first 12 characters>`, with `X.Y.Z` core's next release) and `coreRevision` together, and the
  commit must be on core's `main`; its locally built jar has no fixed checksum, so `gradle/verification-metadata.xml`
  needs the trust entry for it that `scripts/update_verification_metadata.sh` writes into a new file.

## Definition of done

- [ ] `scripts/check.sh` passes on the final commit.
- [ ] Every new benchmark method has the same workload as its row, and `WorkloadTest` covers it.
- [ ] No number was written by hand; no `--quick` output is committed.
- [ ] README, methodology and `report.py` name any library or workload that was added.
- [ ] Commit messages and the pull request follow rules 1 and 2.

## The family

Eight repositories under [github.com/frikit](https://github.com/frikit), checked out side by side (`../<name>`) when they work together:

| Repository | What it holds | Builds against |
| --- | --- | --- |
| [random-data-generator-core](https://github.com/frikit/random-data-generator-core) | Generators, configuration, seeding, locale data, object generation, and the documentation site | nothing of the family |
| [random-data-generator-java](https://github.com/frikit/random-data-generator-java) | JUnit extension, Jackson 3 module, Spring Boot starter | core |
| [random-data-generator-kotlin](https://github.com/frikit/random-data-generator-kotlin) | Kotlin DSL, Kotest extensions | core, java |
| [random-data-generator-scala](https://github.com/frikit/random-data-generator-scala) | Scala 3 API, ScalaTest and MUnit integrations | core |
| [random-data-generator-benchmarks](https://github.com/frikit/random-data-generator-benchmarks) | JMH comparison with other libraries, run locally | core |
| [random-data-generator-java-examples](https://github.com/frikit/random-data-generator-java-examples) | Showcase projects in Java | core, java |
| [random-data-generator-kotlin-examples](https://github.com/frikit/random-data-generator-kotlin-examples) | Showcase projects in Kotlin | core, kotlin |
| [random-data-generator-scala-examples](https://github.com/frikit/random-data-generator-scala-examples) | Showcase projects in Scala | core, scala |

Every repository that builds against another one uses a released version of it from Maven Central. When it needs a
merged change that is not released yet, it pins that commit as a development build instead, which the install scripts
build: `<X.Y.Z>-dev.<sha12>`, where `X.Y.Z` is the next release of the pinned repository (its development line without
`-SNAPSHOT`), for example `0.2.0-dev.<sha12>`. A change that crosses repositories lands in this order:
core first, then each repository moves its pin to the merged commit (java before kotlin), the benchmarks and
`-examples` repositories last. The user guides of every module are on the [documentation site](https://frikit.github.io/random-data-generator-core/).

## When you are stuck

- `WorkloadTest` fails for one library: its workload no longer does the same work as its row, often after a
  version change. Fix the benchmark method, never the test.
- `scripts/check.sh` says `results/` names a machine path, the user or the host: the run was not redacted. Measure
  again with `scripts/run.sh`, which redacts what it writes; never edit a result by hand.
- "RESULTS.md is stale": run `python3 -I scripts/report.py` and commit what it writes.
- `scripts/report.py` refuses a result, or says a run under `results/` lacks a file or records no start time or
  another protocol: the result was not measured with the full protocol, or the directory is not a run that
  `scripts/run.sh` wrote. It checks every run under `results/`, not only the newest. Measure again or move the
  directory out of `results/`; never edit the result or its `environment.md`.
- `scripts/report.py` says `results/` holds something that is not a run, or that a run holds a fourth entry:
  `results/` holds only directories named `YYYY-MM-DD` by `scripts/run.sh`, each with its three files, and the
  empty `.gitkeep`. Move the entry out of `results/` (a `.DS_Store` too); never rename a run, and never keep a
  second run of a day there under another name: the heading of a run's `environment.md` holds its day, and
  `scripts/report.py` refuses a directory that is named for another.
- `scripts/install_core.sh` says the pin is not on core's main branch, or that Maven local is not the default
  `~/.m2/repository`: the pin must name a merged core commit, and a `-Dmaven.repo.local` option or a
  `<localRepository>` in `~/.m2/settings.xml` must go.
- You need a decision (a library, a workload, the protocol): stop, write down the options with evidence, and ask.
  Do not pick one silently.
