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
   are the only places that talk to agents.
2. **Conventional Commits**, one logical change per commit, factual messages with no trailers (`feat:`, `fix:`,
   `perf: results of <date>`, `build(deps):`, `docs:`). Never change the git identity (`git config user.*`).
3. **Run `scripts/check.sh` before every commit.** It checks formatting, compiles, runs `WorkloadTest` under strict
   dependency verification, and checks the committed results.
4. **Never write or edit a number by hand.** `results/` holds only what `scripts/run.sh` wrote, and `RESULTS.md` only
   what `scripts/report.py` made from it. Never commit a `--quick` run, and never measure on a busy machine and
   publish it.
5. **Performance only.** Compare how fast and how much memory, never which library is better at anything else; the
   README presents tables, not a ranking.
6. **Fairness, for every library alike** ([docs/methodology.md](docs/methodology.md)): state prepared once per JMH
   thread; the fixtures are JavaBeans; every list has `Fixtures.LIST_SIZE` elements; no field is left null;
   structural and semantic workloads stay apart; a library without an equivalent workload has no method, not a
   stand-in that does less. `WorkloadTest` must pass for every benchmark method; never weaken it to let one pass.
7. **jqwik is not used.** No jqwik module, and no library that depends on it: Fixture Monkey, which does, is left
   out (owner's decision, 2026-11-30). The test task runs the Jupiter engine only.
8. **No machine detail in a committed result**: no home path, user name or host name, and the JDK's and the
   repository's paths replaced (`scripts/redact.py`, called by `scripts/run.sh`; `scripts/check.sh` fails on them
   and self-tests the redaction). The package name `io.github.frikit.rdg` is public and stays.
9. **Ask before you:** add or remove a library, change a workload or the protocol (forks, iterations, profiler),
   upgrade a dependency, or start a full run that will be committed. Stop and report instead of guessing.
10. **Work on a branch and open a pull request.** Never push to `main` directly, except the owner's own result
    commits, and never force-push a shared branch.

## Repository layout

| Path | What it is |
|:---|:---|
| `src/main/java/io/github/frikit/rdg/benchmarks/Fixtures.java` | The JavaBeans every object library fills: `User` (flat), `Order` (nested) |
| `src/main/java/io/github/frikit/rdg/benchmarks/Libraries.java` | Each object library's prepared JMH state |
| `src/main/java/io/github/frikit/rdg/benchmarks/ValueBenchmark.java` | One value per call: first name, email, street address, full name, phone |
| `src/main/java/io/github/frikit/rdg/benchmarks/ObjectBenchmark.java` | One object per call: flat and nested structural, flat semantic |
| `src/main/java/io/github/frikit/rdg/benchmarks/BulkBenchmark.java` | Batches of 100 and 1000 |
| `src/test/java/io/github/frikit/rdg/benchmarks/WorkloadTest.java` | Every benchmark method returns complete, varying results |
| `scripts/` | `run.sh` (measure), `redact.py` (machine details out), `report.py` (RESULTS.md), `check.sh` (the gate), `install_core.sh`, `update_verification_metadata.sh` |
| `results/<YYYY-MM-DD>/` | `jmh.json`, `jmh.txt` and `environment.md` of each full run |
| `gradle/libs.versions.toml` | The version of every library measured |
| `gradle.properties` | `coreVersion` and `coreRevision`: the core commit under test |

Benchmark methods are named `<workload>_<library>`, and `scripts/report.py` reads them that way; a new library or
workload also needs its display name in `report.py`.

## Commands

```bash
export JAVA_HOME=/path/to/jdk-21
scripts/check.sh                          # the gate; required before every commit
./gradlew test                            # WorkloadTest only
scripts/run.sh --quick                    # smoke run, writes build/quick/
scripts/run.sh --include 'ObjectBenchmark.*'   # part of a run
scripts/update_verification_metadata.sh   # after a version change
```

## How to work

- **Adding a library or a workload:** follow [docs/adding-a-library.md](docs/adding-a-library.md).
- **Changing a version:** edit `gradle/libs.versions.toml`, run `scripts/update_verification_metadata.sh`, review
  the diff of `gradle/verification-metadata.xml` (every added jar is explained by the change), run
  `scripts/check.sh`. Results measured before the change keep their versions in their `environment.md`.
- **Moving the core under test:** change `coreRevision` and `coreVersion` (`1.0.0-dev.<first 12 characters>`)
  together; the commit must be on core's `main`.

## Definition of done

- [ ] `scripts/check.sh` passes on the final commit.
- [ ] Every new benchmark method has the same workload as its row, and `WorkloadTest` covers it.
- [ ] No number was written by hand; no `--quick` output is committed.
- [ ] README, methodology and `report.py` name any library or workload that was added.
- [ ] Commit messages and the pull request follow rules 1 and 2.
