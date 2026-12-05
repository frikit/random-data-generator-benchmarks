/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import com.github.javafaker.Faker;
import java.util.Locale;
import java.util.Random;

/** JavaFaker's workloads, on one prepared {@code Faker}. {@link Fakers#javaFaker()} makes the instances. */
public final class JavaFakerCalls implements Fakers.Values {

    private final Faker faker = new Faker(Locale.US, new Random(7L));

    public JavaFakerCalls() {
        Fakers.requireIsolated(this);
    }

    @Override
    public String firstName() {
        return faker.name().firstName();
    }

    @Override
    public String email() {
        return faker.internet().emailAddress();
    }

    @Override
    public String streetAddress() {
        return faker.address().streetAddress();
    }

    @Override
    public String fullName() {
        return faker.name().fullName();
    }

    @Override
    public String phone() {
        return faker.phoneNumber().phoneNumber();
    }
}
