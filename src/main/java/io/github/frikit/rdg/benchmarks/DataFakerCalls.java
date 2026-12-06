/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import io.github.frikit.rdg.benchmarks.Fixtures.User;
import java.util.List;
import java.util.Locale;
import java.util.Random;
import net.datafaker.Faker;

/**
 * DataFaker's workloads, on one prepared {@code Faker}. {@link Fakers#dataFakerValues()} and
 * {@link Fakers#dataFakerUsers()} make the instances.
 */
public final class DataFakerCalls implements Fakers.Values, Fakers.Users {

    private final Faker faker = new Faker(Locale.US, new Random(7L));

    public DataFakerCalls() {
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

    /** A user filled by hand, field by field: a semantic workload. */
    @Override
    public User user() {
        User user = new User();
        user.setFirstName(faker.name().firstName());
        user.setLastName(faker.name().lastName());
        user.setEmail(faker.internet().emailAddress());
        user.setAge(faker.number().numberBetween(18, 90));
        user.setCity(faker.address().city());
        user.setCountry(faker.address().country());
        return user;
    }

    /** DataFaker's own collection call, over users filled by {@link #user()}. */
    @Override
    public List<User> users(int size) {
        return faker.<User>collection(this::user).len(size).generate();
    }
}
