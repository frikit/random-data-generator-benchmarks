# random-data-generator-benchmarks

JMH benchmarks of [random-data-generator-core](https://github.com/frikit/random-data-generator-core) against the
other fake-data and object-population libraries of the JVM, for performance only: how many values or objects each
generates per second, and how much memory it allocates for each. They are run by hand on one machine and the
results are committed; there is no CI and no scheduled run.

- **Results:** [RESULTS.md](RESULTS.md), from the newest full run in [`results/`](results/), which also holds the
  raw JMH output and the machine, JDK and library versions of every run.
- **How it is measured, and what is fair to compare:** [docs/methodology.md](docs/methodology.md).
- **The library's documentation:** [frikit.github.io/random-data-generator-core](https://frikit.github.io/random-data-generator-core/).

## Workloads

| Workload | Libraries |
|:---|:---|
| One value: first name, email address, street address, full name, phone number | random-data-generator, DataFaker, JavaFaker, kotlin-faker, Mockneat (no phone number) |
| Flat object (a user with six fields), structural | random-data-generator, Easy Random, k-random, Instancio, PODAM, JavaFixture |
| Nested object (an order with a customer, an address and three lines), structural | the same six |
| Flat object, semantic (realistic names, emails, cities) | random-data-generator, DataFaker (by hand), jfairy |
| Batches of 100 and 1000 flat objects, structural and semantic | the libraries of the two object rows |

A structural workload fills an object from its field types; a semantic one gives each field a realistic value for
its meaning. They do different work and are reported apart. A library without an equivalent workload has no row:
that is not a score of zero.

## Libraries

The libraries measured so far, chosen by the rule in [docs/adding-a-library.md](docs/adding-a-library.md): on Maven Central,
generating fake values or filling objects on the JVM, with a stable release on or after 2020-01-01, on Java 21, on
one class path with the others; each at its latest stable version when it was measured. The versions are in [gradle/libs.versions.toml](gradle/libs.versions.toml) and in
each run's `environment.md`; they are bumped by hand, so check the date of a run before reading it as current.

| Library | Coordinates | Measured |
|:---|:---|:---|
| random-data-generator | `io.github.frikit:random-data-generator-core` | 0.1.0, the release that `coreVersion` in `gradle.properties` names |
| DataFaker | `net.datafaker:datafaker` | 3.0.0 |
| JavaFaker | `com.github.javafaker:javafaker` | 1.0.2 (last release 2020-02, unmaintained) |
| kotlin-faker | `io.github.serpro69:kotlin-faker` | 1.16.2, called from Java |
| Mockneat | `net.andreinc:mockneat` | 0.4.8 (last release 2021-12; its repository is archived) |
| jfairy | `com.devskiller:jfairy` | 0.10.0 |
| Easy Random | `org.jeasy:easy-random` | 6.0.1 |
| k-random | `io.github.k-random:k-random-core` | 2.2.21 |
| Instancio | `org.instancio:instancio-core` | 6.2.2 |
| PODAM | `uk.co.jemos.podam:podam` | 8.0.2.RELEASE |
| JavaFixture | `com.github.nylle:javafixture` | 2.17.0 |

**k-random is not kRandom.** k-random (`io.github.k-random`, package `io.github.krandom`) is a fork of Easy Random.
kRandom (`io.github.frikit:krandom-*`) is random-data-generator's predecessor and is not measured here.

### Considered and left out

| Library | Why |
|:---|:---|
| Fixture Monkey (`com.navercorp.fixturemonkey`) | Depends on jqwik at compile scope, which this family of repositories does not use (owner's decision, 2026-11-30) |
| `io.bloco:faker` | A Kotlin faker built for Android (owner's decision, 2026-11-30) |
| JFixture (`com.flextrade.jfixture`) | Last release 2017-09, before the 2020-01-01 cut-off |
| AutoParams (`io.github.autoparams`) | Its default factory fills records through their constructor and leaves the fields of a JavaBean null |
| `com.arakelian:faker` | Compiled for Java 25; this repository runs on Java 21 |
| `io.github.dvgaba:easy-random-core` and `test-arranger` | A fork that ships the same `org.jeasy.random` classes as Easy Random, so both cannot share a class path |
| `com.vaadin:exampledata`, `value-provider-core`, `com.thedeanda:lorem` | Example data mapped by hand, prefixed random values, or lorem ipsum: no equivalent workload |
| jmockdata, data-factory-core, common-random, fixture-generator, generic-fixture, faker4j, test-populator | Small libraries with a release since 2020 that have not been tried yet; each needs the steps of [docs/adding-a-library.md](docs/adding-a-library.md) before it can be measured |
| jqwik | Not used in this family of repositories |

## Running

Needs JDK 21 or later and an otherwise idle machine on mains power. The `jmh` task starts JMH in a JVM of its own,
a child of the Gradle daemon that runs the build, so do not stop that daemon while a run is in progress: a
`./gradlew --stop` stops the daemons of its own Gradle version that are registered in its Gradle user home (by
default `~/.gradle`), so it reaches a run from any checkout that shares both, and no daemon of another version or
another user home. An interrupted run leaves nothing in `results/`, where
`scripts/run.sh` moves only a finished run; its partial output stays under `build/` (`build/run/`, or
`build/quick/` for a quick run) until the next run of the same kind removes it.

```bash
scripts/run.sh --quick       # a smoke run of about 5 minutes; writes build/quick/, never results/
scripts/run.sh               # the full run (about 25 minutes); writes results/<YYYY-MM-DD>/
python3 -I scripts/report.py # RESULTS.md from the newest full run
scripts/check.sh             # the gate: formatting, the tests, a run's steps on one benchmark, the committed results
git add results RESULTS.md && git commit -m "perf: results of <YYYY-MM-DD>" && git push
```

Before measuring, `scripts/run.sh` calls `scripts/install_core.sh`, which installs core only when `coreVersion` is a
development build (`0.2.0-dev.<commit>`; a release comes from Maven Central), and runs the tests:
`WorkloadTest`, which checks that every benchmark returns complete results, so no library is fast because it does
less, and `FakerResourcesTest`, which checks that JavaFaker and DataFaker each read their own locale files. JMH writes
under `build/`; `scripts/redact.py` replaces the home directory, the user and host names, the JDK's and the
repository's paths and the locale arguments there, and writes `environment.md`: when the run started, the protocol,
the JDK, the heap and collector of the forks, the machine, its power source and mode, the commit of this repository,
the version of core (and its commit for a development build), and the library versions. Only a finished full run is moved into `results/`, as a directory named for
the day (`YYYY-MM-DD`): `results/` has room for one run of a day, and `scripts/run.sh` stops if today's is there.
`scripts/report.py` and the gate refuse anything else under `results/` (a run under another name, a loose file, a
Finder `.DS_Store`) and any fourth file in a run: move it out, and never rename a run.

## Repository layout

| Path | What it is |
|:---|:---|
| `src/main/java/.../benchmarks/` | `ValueBenchmark`, `ObjectBenchmark`, `BulkBenchmark`, the prepared `Libraries`, the `Fixtures`, and `Fakers`, which loads JavaFaker and DataFaker apart from each other |
| `src/test/java/.../benchmarks/WorkloadTest.java` | Every benchmark method returns complete, varying results |
| `src/test/java/.../benchmarks/FakerResourcesTest.java` | JavaFaker and DataFaker return what each returns without the other on the class path |
| `scripts/` | `run.sh`, `redact.py`, `report.py`, `check.sh`, `install_core.sh`, `update_verification_metadata.sh`, `verify_contributor_docs.py` (the docs check) |
| `results/<YYYY-MM-DD>/` | Raw JMH output (`jmh.json`, `jmh.txt`) and `environment.md` of each full run |
| `docs/` | [methodology.md](docs/methodology.md), [adding-a-library.md](docs/adding-a-library.md) |

## License

MIT; see [LICENSE](LICENSE).
