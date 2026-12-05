/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import io.github.frikit.rdg.benchmarks.Fixtures.User;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;
import org.instancio.Instancio;
import org.openjdk.jmh.annotations.Benchmark;
import org.openjdk.jmh.annotations.BenchmarkMode;
import org.openjdk.jmh.annotations.Mode;
import org.openjdk.jmh.annotations.OutputTimeUnit;
import org.openjdk.jmh.annotations.Param;
import org.openjdk.jmh.annotations.Scope;
import org.openjdk.jmh.annotations.State;

/**
 * A batch of users per invocation, 100 and 1000. One rule for every library: its own list call on its prepared
 * state where it has one (random-data-generator {@code generateList}, Easy Random and k-random {@code objects},
 * Instancio {@code ofList(model)}), otherwise a loop of single calls into an {@link ArrayList}.
 *
 * <p>Method names are {@code <workload>_<library>}; scripts/report.py reads them that way.
 */
@BenchmarkMode(Mode.Throughput)
@OutputTimeUnit(TimeUnit.SECONDS)
public class BulkBenchmark {

    @State(Scope.Benchmark)
    public static class Batch {
        @Param({"100", "1000"})
        public int size;
    }

    // ── structural ────────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public List<User> structuralUsers_rdg(Libraries.Rdg state, Batch batch) {
        return state.structuralUser.generateList(batch.size);
    }

    @Benchmark
    public List<User> structuralUsers_easyRandom(Libraries.EasyRandomLibrary state, Batch batch) {
        return state.random.objects(User.class, batch.size).toList();
    }

    @Benchmark
    public List<User> structuralUsers_kRandomFork(Libraries.KRandomFork state, Batch batch) {
        return state.random.objects(User.class, batch.size);
    }

    @Benchmark
    public List<User> structuralUsers_instancio(Libraries.InstancioLibrary state, Batch batch) {
        return Instancio.ofList(state.user).size(batch.size).create();
    }

    @Benchmark
    public List<User> structuralUsers_podam(Libraries.Podam state, Batch batch) {
        List<User> users = new ArrayList<>(batch.size);
        for (int i = 0; i < batch.size; i++) {
            users.add(state.factory.manufacturePojo(User.class));
        }
        return users;
    }

    @Benchmark
    public List<User> structuralUsers_javaFixture(Libraries.JavaFixture state, Batch batch) {
        List<User> users = new ArrayList<>(batch.size);
        for (int i = 0; i < batch.size; i++) {
            users.add(state.fixture.create(User.class));
        }
        return users;
    }

    // ── semantic ──────────────────────────────────────────────────────────────────────────────────────

    @Benchmark
    public List<User> semanticUsers_rdg(Libraries.Rdg state, Batch batch) {
        return state.semanticUser.generateList(batch.size);
    }

    @Benchmark
    public List<User> semanticUsers_dataFaker(Libraries.DataFaker state, Batch batch) {
        List<User> users = new ArrayList<>(batch.size);
        for (int i = 0; i < batch.size; i++) {
            users.add(state.faker.user());
        }
        return users;
    }

    @Benchmark
    public List<User> semanticUsers_jFairy(Libraries.JFairy state, Batch batch) {
        List<User> users = new ArrayList<>(batch.size);
        for (int i = 0; i < batch.size; i++) {
            users.add(state.user());
        }
        return users;
    }
}
