pluginManagement {
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        // Until random-data-generator-core is on Maven Central, the build uses the core development version that
        // scripts/install_core.sh builds from coreRevision (gradle.properties) and installs to Maven local.
        // Nothing else may come from Maven local.
        if (providers.gradleProperty("coreVersion").get().contains("-dev.")) {
            exclusiveContent {
                forRepository { mavenLocal() }
                filter { includeModule("io.github.frikit", "random-data-generator-core") }
            }
        }
        mavenCentral()
    }
}

val currentJava =
    org.gradle.api.JavaVersion
        .current()
if (!currentJava.isCompatibleWith(org.gradle.api.JavaVersion.VERSION_21)) {
    throw org.gradle.api.GradleException(
        "random-data-generator-benchmarks requires Java 21+ to build. Current runtime: " +
            System.getProperty("java.version") +
            " at " +
            System.getProperty("java.home") +
            ". Set JAVA_HOME to a JDK 21 installation and retry.",
    )
}

// The core development version must be the one scripts/install_core.sh built from coreRevision: its version names
// that commit, and its marker names the commit and the jar's SHA-256, so a jar installed some other way fails here.
val coreVersion = providers.gradleProperty("coreVersion").get()
if (coreVersion.contains("-dev.")) {
    val coreRevision = providers.gradleProperty("coreRevision").get()
    if (!Regex("""[0-9]+\.[0-9]+\.[0-9]+-dev\.${Regex.escape(coreRevision.take(12))}""").matches(coreVersion)) {
        throw org.gradle.api.GradleException(
            "coreVersion $coreVersion must be <X.Y.Z>-dev.<the first 12 characters of coreRevision $coreRevision>, " +
                "with X.Y.Z core's next release (gradle.properties).",
        )
    }
    val coreDirectory =
        File(System.getProperty("user.home"), ".m2/repository/io/github/frikit/random-data-generator-core/$coreVersion")
    val coreJar = coreDirectory.resolve("random-data-generator-core-$coreVersion.jar")
    val coreMarker = coreDirectory.resolve("rdg-core-revision.txt")
    val installed =
        if (coreJar.isFile && coreMarker.isFile) {
            val digest =
                java.security.MessageDigest
                    .getInstance("SHA-256")
                    .digest(coreJar.readBytes())
                    .joinToString("") { byte -> "%02x".format(byte) }
            coreMarker.readText().trim() == "$coreRevision $digest"
        } else {
            false
        }
    if (!installed) {
        throw org.gradle.api.GradleException(
            "Maven local has no random-data-generator-core $coreVersion built from coreRevision $coreRevision " +
                "(gradle.properties). Run scripts/install_core.sh and retry.",
        )
    }
}

rootProject.name = "random-data-generator-benchmarks"
