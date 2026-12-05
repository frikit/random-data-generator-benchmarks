/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import io.github.frikit.rdg.benchmarks.Fixtures.Order;
import io.github.frikit.rdg.benchmarks.Fixtures.User;
import java.util.concurrent.TimeUnit;
import org.instancio.Instancio;
import org.openjdk.jmh.annotations.Benchmark;
import org.openjdk.jmh.annotations.BenchmarkMode;
import org.openjdk.jmh.annotations.Mode;
import org.openjdk.jmh.annotations.OutputTimeUnit;

/**
 * One object per invocation. Structural workloads fill a type from its field types alone: random-data-generator in
 * structural mode, Easy Random, k-random, Instancio, PODAM and JavaFixture, on the flat {@link User} and the nested
 * {@link Order}. The semantic workload fills a user with realistic values: random-data-generator's semantic mode,
 * DataFaker by hand and jfairy from a person. The two families are reported apart; they do different work.
 *
 * <p>Method names are {@code <workload>_<library>}; scripts/report.py reads them that way.
 */
@BenchmarkMode(Mode.Throughput)
@OutputTimeUnit(TimeUnit.SECONDS)
public class ObjectBenchmark {

    // ── structural, flat ──────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public User structuralUser_rdg(Libraries.RdgStructuralUser state) {
        return state.generator.generate();
    }

    @Benchmark
    public User structuralUser_easyRandom(Libraries.EasyRandomLibrary state) {
        return state.random.nextObject(User.class);
    }

    @Benchmark
    public User structuralUser_kRandomFork(Libraries.KRandomFork state) {
        return state.random.nextObject(User.class);
    }

    @Benchmark
    public User structuralUser_instancio(Libraries.InstancioLibrary state) {
        return Instancio.create(state.user);
    }

    @Benchmark
    public User structuralUser_podam(Libraries.Podam state) {
        return state.factory.manufacturePojo(User.class);
    }

    @Benchmark
    public User structuralUser_javaFixture(Libraries.JavaFixture state) {
        return state.fixture.create(User.class);
    }

    // ── structural, nested ────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public Order structuralOrder_rdg(Libraries.RdgStructuralOrder state) {
        return state.generator.generate();
    }

    @Benchmark
    public Order structuralOrder_easyRandom(Libraries.EasyRandomLibrary state) {
        return state.random.nextObject(Order.class);
    }

    @Benchmark
    public Order structuralOrder_kRandomFork(Libraries.KRandomFork state) {
        return state.random.nextObject(Order.class);
    }

    @Benchmark
    public Order structuralOrder_instancio(Libraries.InstancioLibrary state) {
        return Instancio.create(state.order);
    }

    @Benchmark
    public Order structuralOrder_podam(Libraries.Podam state) {
        return state.factory.manufacturePojo(Order.class);
    }

    @Benchmark
    public Order structuralOrder_javaFixture(Libraries.JavaFixture state) {
        return state.fixture.create(Order.class);
    }

    // ── semantic, flat ────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public User semanticUser_rdg(Libraries.RdgSemanticUser state) {
        return state.generator.generate();
    }

    @Benchmark
    public User semanticUser_dataFaker(Libraries.DataFaker state) {
        return state.faker.user();
    }

    @Benchmark
    public User semanticUser_jFairy(Libraries.JFairy state) {
        return state.user();
    }
}
