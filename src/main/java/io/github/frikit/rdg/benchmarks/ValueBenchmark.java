/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import io.github.frikit.rdg.generator.Generator;
import io.github.frikit.rdg.generator.GeneratorConfig;
import io.github.frikit.rdg.generator.Generators;
import java.util.Locale;
import java.util.Random;
import java.util.concurrent.TimeUnit;
import net.andreinc.mockneat.MockNeat;
import net.andreinc.mockneat.abstraction.MockUnitString;
import org.openjdk.jmh.annotations.Benchmark;
import org.openjdk.jmh.annotations.BenchmarkMode;
import org.openjdk.jmh.annotations.Mode;
import org.openjdk.jmh.annotations.OutputTimeUnit;
import org.openjdk.jmh.annotations.Scope;
import org.openjdk.jmh.annotations.State;

/**
 * One fake value per invocation: a first name, an email address, a street address, a full name and a phone number.
 * Each library prepares its generator once per thread, in US English ({@code Locale.US}; kotlin-faker in its
 * default, {@code en}); a library without an equivalent
 * call has no method for that workload, so its cell is blank. jfairy is measured with objects only: it has no call
 * for a single value, and {@code person().getFirstName()} builds a whole person.
 *
 * <p>Method names are {@code <workload>_<library>}; scripts/report.py reads them that way.
 */
@BenchmarkMode(Mode.Throughput)
@OutputTimeUnit(TimeUnit.SECONDS)
public class ValueBenchmark {

    @State(Scope.Thread)
    public static class RdgState {
        final GeneratorConfig config =
                GeneratorConfig.builder().locale(Locale.US).seed(7L).build();
        final Generator<String> firstName = Generators.ofFirstName(config);
        final Generator<String> email = Generators.ofEmail(config);
        final Generator<String> streetAddress = Generators.ofStreetAddress(config);
        final Generator<String> fullName = Generators.ofFullName(config);
        final Generator<String> phone = Generators.ofPhoneNumber(config);
    }

    @State(Scope.Thread)
    public static class DataFakerState {
        final net.datafaker.Faker faker = new net.datafaker.Faker(Locale.US, new Random(7L));
    }

    @State(Scope.Thread)
    public static class JavaFakerState {
        final com.github.javafaker.Faker faker = new com.github.javafaker.Faker(Locale.US, new Random(7L));
    }

    /** kotlin-faker, called from Java, in its default locale, {@code en}. */
    @State(Scope.Thread)
    public static class KotlinFakerState {
        final io.github.serpro69.kfaker.Faker faker = new io.github.serpro69.kfaker.Faker();
    }

    /** Mockneat's units are prepared once and asked for a value per call; Mockneat has no phone number unit. */
    @State(Scope.Thread)
    public static class MockNeatState {
        final MockNeat mock = MockNeat.threadLocal();
        final MockUnitString firstName = mock.names().first();
        final MockUnitString email = mock.emails();
        final MockUnitString streetAddress = mock.addresses().line1();
        final MockUnitString fullName = mock.names().full();
    }

    // ── first name ────────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public String firstName_rdg(RdgState state) {
        return state.firstName.generate();
    }

    @Benchmark
    public String firstName_dataFaker(DataFakerState state) {
        return state.faker.name().firstName();
    }

    @Benchmark
    public String firstName_javaFaker(JavaFakerState state) {
        return state.faker.name().firstName();
    }

    @Benchmark
    public String firstName_kotlinFaker(KotlinFakerState state) {
        return state.faker.getName().firstName();
    }

    @Benchmark
    public String firstName_mockNeat(MockNeatState state) {
        return state.firstName.get();
    }

    // ── email ─────────────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public String email_rdg(RdgState state) {
        return state.email.generate();
    }

    @Benchmark
    public String email_dataFaker(DataFakerState state) {
        return state.faker.internet().emailAddress();
    }

    @Benchmark
    public String email_javaFaker(JavaFakerState state) {
        return state.faker.internet().emailAddress();
    }

    @Benchmark
    public String email_kotlinFaker(KotlinFakerState state) {
        return state.faker.getInternet().email();
    }

    @Benchmark
    public String email_mockNeat(MockNeatState state) {
        return state.email.get();
    }

    // ── street address ────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public String streetAddress_rdg(RdgState state) {
        return state.streetAddress.generate();
    }

    @Benchmark
    public String streetAddress_dataFaker(DataFakerState state) {
        return state.faker.address().streetAddress();
    }

    @Benchmark
    public String streetAddress_javaFaker(JavaFakerState state) {
        return state.faker.address().streetAddress();
    }

    @Benchmark
    public String streetAddress_kotlinFaker(KotlinFakerState state) {
        return state.faker.getAddress().streetAddress();
    }

    @Benchmark
    public String streetAddress_mockNeat(MockNeatState state) {
        return state.streetAddress.get();
    }

    // ── full name ─────────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public String fullName_rdg(RdgState state) {
        return state.fullName.generate();
    }

    @Benchmark
    public String fullName_dataFaker(DataFakerState state) {
        return state.faker.name().fullName();
    }

    @Benchmark
    public String fullName_javaFaker(JavaFakerState state) {
        return state.faker.name().fullName();
    }

    @Benchmark
    public String fullName_kotlinFaker(KotlinFakerState state) {
        return state.faker.getName().name();
    }

    @Benchmark
    public String fullName_mockNeat(MockNeatState state) {
        return state.fullName.get();
    }

    // ── phone number ──────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public String phone_rdg(RdgState state) {
        return state.phone.generate();
    }

    @Benchmark
    public String phone_dataFaker(DataFakerState state) {
        return state.faker.phoneNumber().phoneNumber();
    }

    @Benchmark
    public String phone_javaFaker(JavaFakerState state) {
        return state.faker.phoneNumber().phoneNumber();
    }

    @Benchmark
    public String phone_kotlinFaker(KotlinFakerState state) {
        return state.faker.getPhoneNumber().phoneNumber();
    }
}
