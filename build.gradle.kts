plugins {
    java
    alias(libs.plugins.spotless)
}

java {
    toolchain {
        // k-random 2.2.21 is compiled for Java 21, so 21 is the lowest JDK all libraries run on.
        languageVersion.set(JavaLanguageVersion.of(21))
    }
}

configurations.configureEach {
    resolutionStrategy.failOnNonReproducibleResolution()
}

dependencies {
    implementation("io.github.frikit:random-data-generator-core:${providers.gradleProperty("coreVersion").get()}")
    implementation(libs.jmh.core)
    annotationProcessor(libs.jmh.generator.annprocess)

    implementation(libs.datafaker)
    implementation(libs.javafaker) {
        exclude(group = "org.yaml", module = "snakeyaml")
    }
    implementation(libs.snakeyaml)
    implementation(libs.kotlin.faker)
    implementation(libs.mockneat)
    implementation(libs.jfairy)
    implementation(libs.easy.random)
    implementation(libs.k.random)
    implementation(libs.instancio)
    implementation(libs.podam)
    implementation(libs.javafixture)

    testImplementation(libs.junit.jupiter.api)
    testRuntimeOnly(libs.junit.jupiter.engine)
    testRuntimeOnly(libs.junit.platform.launcher)
}

tasks.withType<JavaCompile>().configureEach {
    options.release.set(21)
    options.encoding = "UTF-8"
}

tasks.test {
    // Only the Jupiter engine: no other engine on the class path runs the repository's tests.
    useJUnitPlatform { includeEngines("junit-jupiter") }
}

// JMH through its own main class, as core's benchmarks do. scripts/run.sh passes the regex of the benchmarks
// (-PjmhInclude), JMH's options (-PjmhProtocol, separated by spaces) and the directory that takes jmh.json and
// jmh.txt (-PjmhOutput). The regex and the directory reach JMH as one argument each, so either may hold a space.
// The task once took all of JMH's arguments in one property, -PjmhArgs. It refuses that property now, before
// anything runs: a command that still gives it would otherwise measure every benchmark with JMH's own defaults.
tasks.register<JavaExec>("jmh") {
    group = "benchmark"
    description = "Run the JMH benchmarks; scripts/run.sh is the way to start a run."
    if (providers.gradleProperty("jmhArgs").isPresent) {
        throw GradleException(
            "The jmh task does not read -PjmhArgs any more. Give -PjmhInclude=<regex of the benchmarks>, " +
                "-PjmhProtocol='<JMH options, separated by spaces>' and -PjmhOutput=<directory for jmh.json " +
                "and jmh.txt> instead, or start the run with scripts/run.sh.",
        )
    }
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("org.openjdk.jmh.Main")
    javaLauncher.set(javaToolchains.launcherFor(java.toolchain))
    args(providers.gradleProperty("jmhInclude").orElse("io.github.frikit.rdg.benchmarks.*").get())
    args(
        providers
            .gradleProperty("jmhProtocol")
            .orElse("")
            .get()
            .split(" ")
            .filter(String::isNotBlank),
    )
    providers.gradleProperty("jmhOutput").orNull?.let { output ->
        args("-rf", "json", "-rff", "$output/jmh.json", "-o", "$output/jmh.txt")
    }
}

spotless {
    java {
        target("src/**/*.java")
        palantirJavaFormat(
            libs.versions.palantir.java.format
                .get(),
        )
        formatAnnotations()
        licenseHeaderFile(file("LICENSE_HEADER"))
    }
    kotlinGradle {
        target("*.gradle.kts")
        ktlint(libs.versions.ktlint.get())
    }
    format("markdown") {
        target("*.md", "docs/**/*.md")
        trimTrailingWhitespace()
        endWithNewline()
        lineEndings = com.diffplug.spotless.LineEnding.UNIX
    }
}
