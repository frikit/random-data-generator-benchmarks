# Adding a library or a workload

Ask the owner first (AGENTS.md rule 9). A library qualifies when it is on Maven Central, generates fake values or
fills objects on the JVM, has a stable release on or after 2020-01-01, runs on Java 21, and can share one class
path with the others; the README's "Considered and left out" table lists the ones that did not, with the reason.

1. **Version.** Add it to `gradle/libs.versions.toml` at its latest stable release, and to `build.gradle.kts`. Run
   `scripts/update_verification_metadata.sh` and review every added jar in `gradle/verification-metadata.xml`.
   Run `./gradlew dependencies --configuration runtimeClasspath` and note any dependency that another library
   lifts to a higher version in docs/methodology.md ("One class path"). Compare the resource paths of its jar
   with those of the other jars: a library that reads a path another jar also has must be loaded apart, as
   JavaFaker and DataFaker are (`Fakers`, `IsolatedLibrary`), and `FakerResourcesTest` must cover it.
2. **State.** Prepare it once per thread: a `@State(Scope.Thread)` class in `Libraries.java` (objects) or
   `ValueBenchmark.java` (values), built the way the library's documentation builds it for repeated use. Set every
   list to `Fixtures.LIST_SIZE` elements and no field to null; if the library cannot, it does not qualify for that
   workload. A state that keeps something from every call, and so grows or can run out of values, is built again
   for each iteration instead (`@Setup(Level.Iteration)`, as `Libraries.RdgSemanticUser` is), and
   docs/methodology.md says so. Such a state holds one object, the one its benchmarks use: what the setup
   allocates is counted in the B/op of the row.
3. **Methods.** One `@Benchmark` method per workload it can do, named `<workload>_<library>`, in the class of that
   workload. A workload it has no equivalent call for gets no method.
4. **Test.** `./gradlew test`: `WorkloadTest` finds the new methods by their annotation and checks their results;
   `FakerResourcesTest` checks that JavaFaker and DataFaker still read their own files.
   If a method fails, fix the preparation, never the test.
5. **Names.** Add the library's display name to `LIBRARIES` in `scripts/report.py`, and a new workload to
   `WORKLOADS`; add the library to the README's tables and to docs/methodology.md. The report refuses a result
   with a method whose workload or library it does not name, and one with a JMH parameter other than the `size` of
   a batch: a new `@Param` needs a place in `scripts/report.py` first.
6. **Gate and run.** `scripts/check.sh`, then `scripts/run.sh --quick` to see that it runs under JMH. The next full
   run is the owner's.
