/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import io.github.frikit.rdg.benchmarks.Fixtures.User;
import java.util.List;

/**
 * JavaFaker and DataFaker as the benchmarks call them: each in its own {@link IsolatedLibrary}, so that each reads
 * the locale files of its own jar, and each behind an interface, since a class of that loader cannot be named here.
 * A benchmark method makes one interface call, and the whole workload runs inside: {@link JavaFakerCalls} and
 * {@link DataFakerCalls} hold the calls that are measured.
 */
public final class Fakers {

    private Fakers() {}

    /** One loader per library and JVM, made when the library is first asked for, so that neither needs the other. */
    private static final class JavaFakerLibrary {
        static final IsolatedLibrary LOADER =
                new IsolatedLibrary(com.github.javafaker.Faker.class, JavaFakerCalls.class);
    }

    private static final class DataFakerLibrary {
        static final IsolatedLibrary LOADER = new IsolatedLibrary(net.datafaker.Faker.class, DataFakerCalls.class);
    }

    /** The workloads of {@link ValueBenchmark}. */
    public interface Values {
        String firstName();

        String email();

        String streetAddress();

        String fullName();

        String phone();
    }

    /** The semantic workloads of {@link ObjectBenchmark} and {@link BulkBenchmark}. */
    public interface Users {
        User user();

        List<User> users(int size);
    }

    /** A JavaFaker {@code Faker} of its own, seeded with 7. */
    static Values javaFaker() {
        return JavaFakerLibrary.LOADER.newCaller(Values.class);
    }

    /** A DataFaker {@code Faker} of its own, seeded with 7. */
    static Values dataFakerValues() {
        return DataFakerLibrary.LOADER.newCaller(Values.class);
    }

    /** A DataFaker {@code Faker} of its own, seeded with 7. */
    static Users dataFakerUsers() {
        return DataFakerLibrary.LOADER.newCaller(Users.class);
    }

    /**
     * Refuses an instance made with {@code new}: its library would read whatever jar is first on the class path.
     * Public, since the caller that asks is defined by another loader and so is not in this package at run time.
     */
    public static void requireIsolated(Object caller) {
        if (!(caller.getClass().getClassLoader() instanceof IsolatedLibrary)) {
            throw new IllegalStateException(
                    caller.getClass().getSimpleName() + " must come from Fakers, which loads its library apart");
        }
    }
}
