/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import com.devskiller.jfairy.Fairy;
import com.github.nylle.javafixture.Configuration;
import com.github.nylle.javafixture.Fixture;
import io.github.frikit.rdg.benchmarks.Fixtures.Order;
import io.github.frikit.rdg.benchmarks.Fixtures.User;
import io.github.frikit.rdg.generator.GeneratorConfig;
import io.github.frikit.rdg.generator.object.ObjectGenerationSemanticMode;
import io.github.frikit.rdg.generator.object.ObjectGenerator;
import io.github.krandom.KRandom;
import io.github.krandom.KRandomParameters;
import java.util.Locale;
import java.util.Random;
import org.instancio.Instancio;
import org.instancio.Model;
import org.instancio.settings.Keys;
import org.jeasy.random.EasyRandom;
import org.jeasy.random.EasyRandomParameters;
import org.openjdk.jmh.annotations.Scope;
import org.openjdk.jmh.annotations.State;
import uk.co.jemos.podam.api.PodamFactory;
import uk.co.jemos.podam.api.PodamFactoryImpl;
import uk.co.jemos.podam.api.RandomDataProviderStrategyImpl;

/**
 * Each object library prepared once per JMH thread, the way its documentation prepares it for repeated use, and set
 * to {@link Fixtures#LIST_SIZE} elements per list. The libraries that take a seed get 7; Instancio, PODAM and
 * JavaFixture run unseeded, since a seed on a prepared Instancio model makes every call return the same object.
 */
public final class Libraries {

    private Libraries() {}

    /** random-data-generator: structural (no field-name semantics) and semantic object generation. */
    @State(Scope.Thread)
    public static class Rdg {
        final ObjectGenerator<User> structuralUser = new ObjectGenerator<>(User.class, structural());
        final ObjectGenerator<Order> structuralOrder = new ObjectGenerator<>(Order.class, structural());
        final ObjectGenerator<User> semanticUser = new ObjectGenerator<>(User.class, semantic());

        private static GeneratorConfig structural() {
            return GeneratorConfig.builder()
                    .locale(Locale.US)
                    .seed(7L)
                    .objectMaxDepth(2)
                    .collectionSize(Fixtures.LIST_SIZE, Fixtures.LIST_SIZE)
                    .objectSemanticMode(ObjectGenerationSemanticMode.STRUCTURAL_ONLY)
                    .build();
        }

        private static GeneratorConfig semantic() {
            return GeneratorConfig.builder()
                    .locale(Locale.US)
                    .seed(7L)
                    .objectMaxDepth(2)
                    .collectionSize(Fixtures.LIST_SIZE, Fixtures.LIST_SIZE)
                    .build();
        }
    }

    @State(Scope.Thread)
    public static class EasyRandomLibrary {
        final EasyRandom random = new EasyRandom(
                new EasyRandomParameters().seed(7L).collectionSizeRange(Fixtures.LIST_SIZE, Fixtures.LIST_SIZE));
    }

    /** k-random ({@code io.github.k-random}), a fork of Easy Random; not kRandom, this library's predecessor. */
    @State(Scope.Thread)
    public static class KRandomFork {
        final KRandom random = new KRandom(
                new KRandomParameters().seed(7L).collectionSizeRange(Fixtures.LIST_SIZE, Fixtures.LIST_SIZE));
    }

    /** Prebuilt models: {@code Instancio.create(type)} would rebuild the specification on every call. */
    @State(Scope.Thread)
    public static class InstancioLibrary {
        final Model<User> user = Instancio.of(User.class).toModel();
        final Model<Order> order = Instancio.of(Order.class)
                .withSetting(Keys.COLLECTION_MIN_SIZE, Fixtures.LIST_SIZE)
                .withSetting(Keys.COLLECTION_MAX_SIZE, Fixtures.LIST_SIZE)
                .toModel();
    }

    /** {@code manufacturePojo}: {@code manufacturePojoWithFullData} did not finish on the nested bean. */
    @State(Scope.Thread)
    public static class Podam {
        final PodamFactory factory = podamFactory();

        private static PodamFactory podamFactory() {
            RandomDataProviderStrategyImpl strategy = new RandomDataProviderStrategyImpl();
            strategy.setDefaultNumberOfCollectionElements(Fixtures.LIST_SIZE);
            return new PodamFactoryImpl(strategy);
        }
    }

    @State(Scope.Thread)
    public static class JavaFixture {
        final Fixture fixture =
                new Fixture(Configuration.configure().collectionSizeRange(Fixtures.LIST_SIZE, Fixtures.LIST_SIZE));
    }

    /** DataFaker fills a user by hand, field by field: a semantic workload. */
    @State(Scope.Thread)
    public static class DataFaker {
        final net.datafaker.Faker faker = new net.datafaker.Faker(Locale.US, new Random(7L));

        User user() {
            User user = new User();
            user.setFirstName(faker.name().firstName());
            user.setLastName(faker.name().lastName());
            user.setEmail(faker.internet().emailAddress());
            user.setAge(faker.number().numberBetween(18, 90));
            user.setCity(faker.address().city());
            user.setCountry(faker.address().country());
            return user;
        }
    }

    /** jfairy builds a whole person per call; the user takes six of its values: a semantic workload. */
    @State(Scope.Thread)
    public static class JFairy {
        final Fairy fairy = Fairy.create(Locale.US);

        User user() {
            com.devskiller.jfairy.producer.person.Person person = fairy.person();
            User user = new User();
            user.setFirstName(person.getFirstName());
            user.setLastName(person.getLastName());
            user.setEmail(person.getEmail());
            user.setAge(person.getAge());
            user.setCity(person.getAddress().getCity());
            user.setCountry(person.getNationality().name());
            return user;
        }
    }
}
