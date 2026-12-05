# Methodology

The benchmarks answer separate questions rather than collapsing unlike work into one leaderboard: how fast one
value is made, how fast an object is filled from its types (structural), how fast an object is filled with
realistic values (semantic), and how fast a batch is made. Each row compares libraries doing the same work.

## The workloads

- **One value** (`ValueBenchmark`): a first name, an email address, a street address, a full name, a phone number,
  in each library's US English data (`Locale.US`; kotlin-faker's default, `en`). jfairy has no single-value call (`person().getFirstName()` builds a whole
  person), so it is measured with objects only; Mockneat has no phone number.
- **Structural objects** (`ObjectBenchmark`): the flat `User` (six fields) and the nested `Order` (an id, a
  `Customer` with an `Address`, a shipping `Address`, three `Line`s), filled from their field types by
  random-data-generator in structural mode (`ObjectGenerationSemanticMode.STRUCTURAL_ONLY`), Easy Random, k-random,
  Instancio, PODAM and JavaFixture.
- **Semantic objects** (`ObjectBenchmark`): the flat `User` with realistic values: random-data-generator's default
  semantic mode, DataFaker field by field, and jfairy from one `person()`.
- **Batches** (`BulkBenchmark`): 100 and 1000 flat users, structural and semantic.

## Fairness

- **Prepared once.** Every library's state is built once per JMH thread (`@State(Scope.Thread)`), the way its
  documentation prepares it for repeated use, and only the generation is measured: random-data-generator reuses
  its `ObjectGenerator`s and `Generator`s, DataFaker and JavaFaker their `Faker`, Easy Random and k-random their
  instance, Instancio a prebuilt `Model` (`Instancio.create(type)` would rebuild its specification on every call),
  PODAM its `PodamFactory`, JavaFixture its `Fixture`, Mockneat its units, jfairy its `Fairy`.
- **One state is prepared again for each iteration.** random-data-generator's `ObjectGenerator`s are built anew
  before every iteration (`@Setup(Level.Iteration)` in `Libraries.RdgStructuralUser`, `RdgStructuralOrder` and
  `RdgSemanticUser`, one state for each generator), outside the measured time. A generator keeps every value it
  has given a field whose name is unique by default, `email` and `id` in the fixtures, for as long as it lives,
  and it fails when no new value is left: when this was written, one generator gave 293,054 users in US English
  before it had no new email address. Kept for a whole fork, a generator would measure a set that the earlier
  iterations had filled, so its score would fall with the length of the run, and a fork that made more users than
  that would end the run with an error. Fresh generators hold one iteration's values at most, so the benchmark is
  sound while one iteration of one second makes fewer semantic users than a generator can give; `WorkloadTest`
  runs every semantic method through eight iterations of 40,000 users. Within an iteration the generator still
  keeps its unique values, which no other library here does: that is the library's default and is measured as
  such. Building a generator is not timed, but what it allocates is counted in the B/op column: JMH's
  GC profiler takes everything the fork allocates from the start of an iteration to its end, the setup of that
  iteration included, and divides it by the operations of the iteration. The B/op of a random-data-generator
  object or batch row therefore holds the allocation of building one generator, spread over all the operations of
  one iteration: the fewer operations an iteration makes, the larger that share. Each of these rows builds the one
  generator it uses and no other, which `WorkloadTest` checks (a state prepared for each iteration holds one
  object). The seed is 7 in every iteration, so each one generates the same objects.
- **The same objects.** The fixtures are JavaBeans (private fields, getters and setters, a no-argument
  constructor), the one shape every object library fills with its default strategy: PODAM leaves the fields of a
  public-field class null, and Easy Random and k-random leave the list of a record empty.
- **The same sizes.** Left to their defaults, a list would have 2 to 6 elements in Instancio and 1 to 99 in Easy
  Random, so every library is set to three (`Fixtures.LIST_SIZE`): random-data-generator
  `collectionSize(3, 3)`, Easy Random and k-random `collectionSizeRange(3, 3)`, Instancio `COLLECTION_MIN_SIZE` and
  `COLLECTION_MAX_SIZE`, PODAM `setDefaultNumberOfCollectionElements(3)`, JavaFixture `collectionSizeRange(3, 3)`.
  String lengths cannot be set alike in every library and stay at each library's default, which shows in the B/op
  column: random-data-generator structural 5 to 20 characters, Easy Random and k-random 1 to 31, Instancio 3 to
  10, PODAM 10, JavaFixture 128.
- **Complete results.** `WorkloadTest` calls every benchmark method five times, a batch method five times at each
  of its two sizes, and fails unless every value and String field is not empty, no field is null down to the
  deepest object, every list has exactly three elements, a batch has its size, no instance and no equal object
  appears twice in one result, every primitive field takes more than one value, every email address and semantic
  email has an `@` and no structural one has, and the five results are not all the same. It also checks that every
  benchmark class JMH lists is one it checks. `scripts/run.sh` runs it before measuring.
- **Batches by one rule.** A library's own call for many objects on its prepared state where it has one
  (random-data-generator `generateList`, Easy Random and k-random `objects`, Instancio `ofList(model)`, JavaFixture
  `build(type).createMany(size)`, DataFaker `collection(supplier).len(size)` over the hand-filled user), otherwise
  a loop of single calls into an `ArrayList`: PODAM's collection call takes its size from the prepared strategy,
  which is set to three, and jfairy has no such call.
- **Seeds.** random-data-generator, DataFaker, JavaFaker, Easy Random and k-random are seeded with 7; Instancio,
  PODAM, JavaFixture, kotlin-faker, Mockneat and jfairy run unseeded. A seed on a prepared Instancio model makes
  every call return the same object, which `WorkloadTest` would refuse.
- **One class path.** All libraries share one class path, so where two need different versions of a dependency
  Gradle picks the higher one. As `./gradlew dependencies --configuration runtimeClasspath` resolves them:
  DataFaker 2.7.0 to 3.0.0 (Easy Random declares 2.7.0); Kotlin's `kotlin-stdlib` and `kotlin-reflect` 2.1.21 to
  2.3.10 (kotlin-faker declares 2.1.21, k-random brings 2.3.10), and `kotlin-stdlib-jdk7`/`-jdk8` 1.8.0 to 2.1.21;
  commons-lang3 3.5, 3.11 and 3.12.0 to 3.14.0; classgraph 4.8.164 and 4.8.184 to 4.8.194; objenesis 3.0.1 and 3.5
  to 3.6; slf4j-api 2.0.11 and 2.0.18 to 2.0.20; jakarta.validation-api 3.0.1 to 3.0.2; jspecify 1.0.0 to 1.0.1.
  JavaFaker's own snakeyaml, an Android build of 1.23, is replaced by snakeyaml 2.7 in `build.gradle.kts`.
- **Each library's own data.** JavaFaker and DataFaker keep their locale files at the same paths (192 are in both
  jars, `en/name.yml` and `en/address.yml` among them), and each reads them through the class loader of its own
  classes, so on one class path the library whose jar comes second would be measured on the other's files,
  whatever the order. Each of the two is therefore loaded a second time, by a class loader of its own that answers
  a resource lookup from that library's jar first (`IsolatedLibrary`), and the benchmarks call it through an
  interface (`Fakers`): one interface call per benchmark call, with the whole workload behind it
  (`JavaFakerCalls`, `DataFakerCalls`). `FakerResourcesTest` checks that every benchmark method of the two
  returns, seed for seed, what it returns with the other library's jar taken off the class path. No other two
  jars of the class path share a resource path that a library reads.

## The protocol

A published run uses three forks, three warmup iterations and five measurement iterations of one second each, one
thread, one operation for each call of a benchmark (`-opi 1`), and the JMH GC profiler, so each score has a
confidence interval and an allocation figure (`scripts/run.sh`). `scripts/run.sh --quick` uses one fork and two
measurement iterations; it checks that the pipeline works and writes to `build/quick/`, and `scripts/report.py`
refuses its output. It refuses every result that was not measured the way the results page says: an empty one,
other fork or iteration counts, iterations that are not one second, more than one thread, a JMH batch size other
than 1 (`-bs`, `-wbs`: JMH would count that many calls as one operation), a run whose `environment.md` does not
record, to the letter, the JMH options of a full run (with another `-opi` JMH would count one call as that many
operations, and its `jmh.json` does not say so; the options have one definition, in `scripts/report.py`, and
`scripts/run.sh` measures with it), a mode other than throughput, a unit other than ops/s, or a benchmark without
a B/op figure from the GC profiler (zero is one; none, or JMH's `NaN`, is not). It checks every run under
`results/` that way, not only the newest, before it writes the page and when `scripts/check.sh` compares the
page: an older quick run fails the gate. The newest run is the one whose `environment.md` records the latest start
time, compared to the second; the results page gives that time to the minute. A run must record one start, a UTC
time that a calendar and a clock have: digits alone, such as an hour 29, are refused.

`results/` holds runs and nothing else. A run is a directory directly under `results/` with the name
`scripts/run.sh` gave it, the day it measured as `YYYY-MM-DD` (`2026-12-05`, say), and it holds `jmh.json`,
`jmh.txt` and `environment.md`, each a file with something in it, and no fourth entry. Its `environment.md` is
headed with that same day, so a run renamed or copied to another day is refused, and its start, which is in UTC,
is on that day or the one before or after it, as far as a time zone moves the local day; no two runs record the
same start. Beside the runs there is
only the empty `.gitkeep`. `scripts/report.py` refuses the whole archive for anything else, whatever it holds: a
directory under another name (a renamed run, a hidden one), a file, a link, a `.DS_Store`. So nothing under
`results/` goes unchecked, and the links of the results page are made of a day and three fixed file names. One
consequence: `results/` has room for one run of a day; `scripts/run.sh` stops when today's directory exists, and
the earlier run must be removed or moved out of `results/` first.

Compare runs only from the same otherwise idle machine, JDK major version, architecture, OS family, power mode and
library versions; each run's `environment.md` records them, as far as the machine tells them: the power source and
mode, and on macOS the CPU model and the memory size, are read from the OS and are `not recorded` where it has none
to give. It also records the heap and the collector of the forks, which get no heap option, so the JVM sizes the
heap from the machine's memory and a score can depend on it through the collector; and the commit of this
repository that was measured, with a note when the tree had uncommitted changes. The heap is what the forks' JVM
answers when it is started once more with their heap and collector options. Where that answer could differ from
what the forks had, the heap is `not recorded`, with the reason: `JAVA_TOOL_OPTIONS`, `JDK_JAVA_OPTIONS` or
`_JAVA_OPTIONS` was set for the run (a JVM reads those before or after its command line, and `jmh.json` does not
say), the forks had two options for one thing, or any option that `scripts/redact.py` does not know to leave the
heap alone, however it is written (it knows the system properties that Gradle gives a run; `-mx96m`, which the JVM
reads as `-Xmx96m`, it does not). Measure without those variables. A result is not a regression budget for another
machine.

## Reading the results

Higher ops/s is better; the error is JMH's 99.9% confidence interval, and rows whose intervals overlap are not
told apart by this run. Scores and errors below 1,000 are printed with three significant digits, so that a slow
batch keeps its decimals and a small error does not print as 0. The `× random-data-generator` column divides a library's score by random-data-generator's
in the same row. Structural and semantic rows do different work and must not be compared with each other.
