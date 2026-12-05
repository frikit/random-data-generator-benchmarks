/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import org.junit.jupiter.api.DynamicTest;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestFactory;
import org.openjdk.jmh.annotations.Benchmark;
import org.openjdk.jmh.annotations.Level;
import org.openjdk.jmh.annotations.Param;
import org.openjdk.jmh.annotations.Setup;

/**
 * Every benchmark method does the work its workload names, so that no library is fast because it does less. Each is
 * called five times on freshly prepared state, a batch method once for each batch size JMH runs it with, and each
 * result must be complete:
 *
 * <ul>
 *   <li>a value, and every String field, is not empty;
 *   <li>no field is null, down to the deepest object, and every list has exactly {@link Fixtures#LIST_SIZE}
 *       elements; a batch has the size it was asked for;
 *   <li>no instance appears twice in one result, and no two objects of one class in it are equal;
 *   <li>every primitive field takes more than one value over the five results;
 *   <li>an email address, and the email of every semantic user, has an {@code @}; a structural user's has none, so a
 *       structural method cannot call a semantic generator;
 *   <li>the five results are not all the same.
 * </ul>
 *
 * <p>A semantic method is also run through the iterations of a fork, since realistic values come from lists that end:
 * eight iterations of 40,000 users, on a state that is prepared for each iteration the way JMH prepares it. No call
 * may fail, as one does when a generator has no new value left for a field it keeps unique.
 *
 * <p>And every class with a benchmark, as JMH lists them, is one that this test checks, and a state that is prepared
 * for each iteration holds one object.
 */
class WorkloadTest {

    private static final List<Class<?>> BENCHMARKS =
            List.of(ValueBenchmark.class, ObjectBenchmark.class, BulkBenchmark.class);
    static final int CALLS = 5;
    /** The iterations of one fork of a full run: three of warm-up and five measured (scripts/run.sh). */
    private static final int FORK_ITERATIONS = 8;
    /**
     * The users of one iteration. Eight iterations of them are more than one random-data-generator generator gave
     * before it had no new email address left when this was written (293,054), so a state that is not prepared again
     * for each iteration fails here.
     */
    private static final int USERS_PER_ITERATION = 40_000;

    @TestFactory
    Stream<DynamicTest> everyBenchmarkMethodDoesItsWorkload() {
        return benchmarkMethods()
                .flatMap(method -> parameterValues(method).stream().map(value -> {
                    String name = value == null ? name(method) : name(method) + ", " + value + " per batch";
                    return DynamicTest.dynamicTest(name, () -> check(method, value));
                }));
    }

    @TestFactory
    Stream<DynamicTest> everySemanticMethodLastsAFork() {
        return benchmarkMethods()
                .filter(method -> method.getName().startsWith("semantic"))
                .flatMap(method -> parameterValues(method).stream().map(value -> {
                    String name = value == null ? name(method) : name(method) + ", " + value + " per batch";
                    return DynamicTest.dynamicTest(name, () -> runFork(method, value));
                }));
    }

    @Test
    void everyMethodIsNamedWorkloadUnderscoreLibrary() {
        benchmarkMethods().forEach(method -> {
            String[] parts = method.getName().split("_");
            assertEquals(2, parts.length, method.getName() + " is not <workload>_<library>");
        });
    }

    /**
     * A state that is prepared again for each iteration holds one object. JMH's GC profiler counts what that setup
     * allocates in the B/op of the iteration, so a benchmark must not build there what it does not use.
     */
    @Test
    void aStatePreparedForEachIterationHoldsOneObject() {
        benchmarkMethods()
                .flatMap(method -> Arrays.stream(method.getParameterTypes()))
                .distinct()
                .filter(state -> Arrays.stream(state.getDeclaredMethods()).anyMatch(method -> {
                    Setup setup = method.getAnnotation(Setup.class);
                    return setup != null && setup.value() == Level.Iteration;
                }))
                .forEach(state -> {
                    List<String> prepared = Arrays.stream(state.getDeclaredFields())
                            .filter(field -> !Modifier.isStatic(field.getModifiers()) && !field.isSynthetic())
                            .map(Field::getName)
                            .toList();
                    assertEquals(
                            1,
                            prepared.size(),
                            state.getSimpleName() + " is prepared for each iteration and holds " + prepared);
                });
    }

    /** JMH's annotation processor lists every benchmark in META-INF/BenchmarkList; none may be unchecked here. */
    @Test
    void everyBenchmarkClassIsChecked() throws IOException {
        Set<String> listed = new TreeSet<>();
        try (InputStream list = WorkloadTest.class.getResourceAsStream("/META-INF/BenchmarkList")) {
            assertNotNull(list, "JMH's META-INF/BenchmarkList is missing");
            // Each line is "JMH S <length> <benchmark class> S <length> <generated class> ...".
            Matcher matcher = Pattern.compile("(?m)^JMH S \\d+ (\\S+) ")
                    .matcher(new String(list.readAllBytes(), StandardCharsets.UTF_8));
            while (matcher.find()) {
                listed.add(matcher.group(1));
            }
        }
        Set<String> checked = BENCHMARKS.stream().map(Class::getName).collect(Collectors.toCollection(TreeSet::new));
        assertEquals(listed, checked, "a benchmark class is missing from WorkloadTest.BENCHMARKS");
    }

    static Stream<Method> benchmarkMethods() {
        return BENCHMARKS.stream()
                .flatMap(type -> Arrays.stream(type.getDeclaredMethods()))
                .filter(method -> method.isAnnotationPresent(Benchmark.class))
                .sorted((left, right) -> name(left).compareTo(name(right)));
    }

    static String name(Method method) {
        return method.getDeclaringClass().getSimpleName() + "." + method.getName();
    }

    /**
     * The values JMH runs a method with: those of the {@link Param} field of its states, or one {@code null} when no
     * state has such a field.
     */
    static List<String> parameterValues(Method method) {
        List<String> values = new ArrayList<>();
        for (Class<?> state : method.getParameterTypes()) {
            for (Field field : state.getDeclaredFields()) {
                Param param = field.getAnnotation(Param.class);
                if (param != null) {
                    assertTrue(values.isEmpty(), name(method) + " has more than one @Param field");
                    values.addAll(List.of(param.value()));
                }
            }
        }
        return values.isEmpty() ? Collections.singletonList(null) : values;
    }

    /** As many iterations as a fork has, on one set of states, each of {@link #USERS_PER_ITERATION} users. */
    private static void runFork(Method method, String parameterValue) throws Exception {
        Object benchmark = method.getDeclaringClass().getDeclaredConstructor().newInstance();
        Object[] arguments = new Object[method.getParameterCount()];
        for (int i = 0; i < arguments.length; i++) {
            arguments[i] = state(method.getParameterTypes()[i], parameterValue);
        }
        int usersPerCall = parameterValue == null ? 1 : Integer.parseInt(parameterValue);
        for (int iteration = 1; iteration <= FORK_ITERATIONS; iteration++) {
            for (Object state : arguments) {
                setUp(state, Level.Iteration);
            }
            for (int users = 0; users < USERS_PER_ITERATION; users += usersPerCall) {
                try {
                    assertNotNull(method.invoke(benchmark, arguments), name(method) + " returned null");
                } catch (InvocationTargetException failure) {
                    throw new AssertionError(
                            name(method) + " failed in iteration " + iteration + " of " + FORK_ITERATIONS + ", after "
                                    + ((iteration - 1) * USERS_PER_ITERATION + users) + " users of this fork: "
                                    + failure.getCause(),
                            failure.getCause());
                }
            }
        }
    }

    private static void check(Method method, String parameterValue) throws Exception {
        Object benchmark = method.getDeclaringClass().getDeclaredConstructor().newInstance();
        Object[] arguments = new Object[method.getParameterCount()];
        Integer batchSize = null;
        for (int i = 0; i < arguments.length; i++) {
            arguments[i] = state(method.getParameterTypes()[i], parameterValue);
            setUp(arguments[i], Level.Iteration);
            if (arguments[i] instanceof BulkBenchmark.Batch batch) {
                batchSize = batch.size;
            }
        }
        String workload = method.getName().substring(0, method.getName().indexOf('_'));
        Result.Kind kind = workload.startsWith("semantic")
                ? Result.Kind.SEMANTIC
                : workload.startsWith("structural") ? Result.Kind.STRUCTURAL : Result.Kind.VALUE;
        Map<String, Set<Object>> primitives = new HashMap<>();
        List<String> fingerprints = new ArrayList<>();
        for (int call = 0; call < CALLS; call++) {
            Object result = method.invoke(benchmark, arguments);
            assertNotNull(result, name(method) + " returned null");
            Result checked = new Result(name(method), kind, primitives);
            if (result instanceof String value) {
                assertFalse(value.isEmpty(), name(method) + " returned an empty value");
                assertFalse(value.isBlank(), name(method) + " returned a blank value");
                if (workload.equals("email")) {
                    assertTrue(value.contains("@"), name(method) + " returned no email address: " + value);
                }
            } else if (result instanceof List<?> batch && batchSize != null) {
                assertEquals(batchSize, batch.size(), name(method) + " returned a batch of another size");
                for (Object element : batch) {
                    checked.complete(element, name(method));
                }
            } else {
                checked.complete(result, name(method));
            }
            fingerprints.add(fingerprint(result));
        }
        assertTrue(
                new HashSet<>(fingerprints).size() > 1, name(method) + " returned the same result " + CALLS + " times");
        primitives.forEach((field, values) -> assertTrue(
                values.size() > 1, name(method) + ": " + field + " had the same value in all results: " + values));
    }

    /**
     * A JMH state at the start of a fork, prepared as JMH prepares it: its no-argument constructor, the value of its
     * {@link Param}, then its {@link Setup} methods of {@link Level#Trial}. Those of {@link Level#Iteration} are the
     * caller's to run, before each iteration.
     */
    static Object state(Class<?> type, String parameterValue) throws Exception {
        Object state = type.getDeclaredConstructor().newInstance();
        for (Field field : type.getDeclaredFields()) {
            if (field.isAnnotationPresent(Param.class)) {
                field.setInt(state, Integer.parseInt(parameterValue));
            }
        }
        setUp(state, Level.Trial);
        return state;
    }

    /** Runs a state's {@link Setup} methods of one level; no state here prepares anything for each invocation. */
    static void setUp(Object state, Level level) throws Exception {
        for (Method method : state.getClass().getDeclaredMethods()) {
            Setup setup = method.getAnnotation(Setup.class);
            if (setup != null) {
                assertTrue(
                        setup.value() != Level.Invocation,
                        state.getClass().getSimpleName() + "." + method.getName() + " is set up for each invocation");
                if (setup.value() == level) {
                    method.invoke(state);
                }
            }
        }
    }

    /** The checks of one result: what it has seen so far, so that no instance or equal object appears twice. */
    private static final class Result {
        enum Kind {
            VALUE,
            STRUCTURAL,
            SEMANTIC
        }

        private final String method;
        private final Kind kind;
        private final Map<String, Set<Object>> primitives;
        private final Set<Object> instances = Collections.newSetFromMap(new IdentityHashMap<>());
        private final Set<String> objects = new HashSet<>();

        Result(String method, Kind kind, Map<String, Set<Object>> primitives) {
            this.method = method;
            this.kind = kind;
            this.primitives = primitives;
        }

        /** Every getter down to the deepest object is filled, and every list has {@link Fixtures#LIST_SIZE} elements. */
        void complete(Object value, String where) throws Exception {
            assertNotNull(value, where + ": an element is null");
            assertTrue(instances.add(value), where + ": one " + value.getClass().getSimpleName() + " appears twice");
            assertTrue(
                    objects.add(value.getClass().getName() + fingerprint(value)),
                    where + ": two equal " + value.getClass().getSimpleName() + " objects in one result");
            for (Method getter : getters(value.getClass())) {
                Object field = getter.invoke(value);
                String path = where + " " + value.getClass().getSimpleName() + "." + getter.getName();
                if (getter.getReturnType().isPrimitive()) {
                    primitives
                            .computeIfAbsent(
                                    value.getClass().getSimpleName() + "." + getter.getName(), key -> new HashSet<>())
                            .add(field);
                    continue;
                }
                assertNotNull(field, path + " is null");
                if (field instanceof String text) {
                    assertFalse(text.isEmpty(), path + " is empty");
                    if (getter.getName().equals("getEmail")) {
                        boolean email = text.contains("@");
                        if (kind == Kind.SEMANTIC) {
                            assertTrue(email, path + " is no email address: " + text);
                        } else if (kind == Kind.STRUCTURAL) {
                            assertFalse(email, path + " is an email address in a structural workload: " + text);
                        }
                    }
                } else if (field instanceof Collection<?> list) {
                    assertEquals(Fixtures.LIST_SIZE, list.size(), path + " has another size");
                    for (Object element : list) {
                        complete(element, path);
                    }
                } else if (!(field instanceof BigDecimal)) {
                    complete(field, path);
                }
            }
        }
    }

    private static List<Method> getters(Class<?> type) {
        return Arrays.stream(type.getDeclaredMethods())
                .filter(method -> Modifier.isPublic(method.getModifiers()) && method.getParameterCount() == 0)
                .filter(method -> method.getName().startsWith("get"))
                .sorted((left, right) -> left.getName().compareTo(right.getName()))
                .toList();
    }

    /** The values of a result, so that two results with the same values compare equal. */
    static String fingerprint(Object value) throws Exception {
        if (value == null || value instanceof String || value instanceof BigDecimal || value instanceof Number) {
            return String.valueOf(value);
        }
        if (value instanceof Collection<?> list) {
            StringBuilder joined = new StringBuilder("[");
            for (Object element : list) {
                joined.append(fingerprint(element)).append(',');
            }
            return joined.append(']').toString();
        }
        StringBuilder joined = new StringBuilder("{");
        for (Method getter : getters(value.getClass())) {
            joined.append(getter.getName())
                    .append('=')
                    .append(fingerprint(getter.invoke(value)))
                    .append(';');
        }
        return joined.append('}').toString();
    }
}
