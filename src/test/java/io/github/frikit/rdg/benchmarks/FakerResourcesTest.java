/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotSame;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.io.File;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;
import org.junit.jupiter.api.DynamicTest;
import org.junit.jupiter.api.TestFactory;
import org.openjdk.jmh.annotations.Level;

/**
 * JavaFaker and DataFaker each read their locale files from the same paths of the class path (192 of them are in
 * both jars, {@code en/name.yml} and {@code en/address.yml} among them), so on one class path one of them would read
 * the other's files and be measured on data it does not ship. Each must therefore return, in the benchmarks' class path, exactly what it
 * returns with the other's jar taken away: every benchmark method of the library, called five times on freshly
 * prepared state with its seed of 7, in both class paths.
 */
class FakerResourcesTest {

    @TestFactory
    Stream<DynamicTest> eachFakerReturnsWhatItReturnsWithoutTheOther() {
        return Stream.of(
                DynamicTest.dynamicTest("JavaFaker", () -> sameWithout("javaFaker", net.datafaker.Faker.class)),
                DynamicTest.dynamicTest("DataFaker", () -> sameWithout("dataFaker", com.github.javafaker.Faker.class)));
    }

    private static void sameWithout(String library, Class<?> other) throws Exception {
        URL otherJar = other.getProtectionDomain().getCodeSource().getLocation();
        List<URL> classPath = new ArrayList<>();
        for (String entry : System.getProperty("java.class.path").split(File.pathSeparator)) {
            URL url = new File(entry).toURI().toURL();
            if (!url.equals(otherJar)) {
                classPath.add(url);
            }
        }
        List<String> together = seededResults(library);
        assertFalse(together.isEmpty(), "no benchmark method of " + library);
        try (URLClassLoader alone =
                new URLClassLoader(classPath.toArray(URL[]::new), ClassLoader.getPlatformClassLoader())) {
            assertThrows(ClassNotFoundException.class, () -> alone.loadClass(other.getName()));
            Class<?> test = alone.loadClass(FakerResourcesTest.class.getName());
            assertNotSame(FakerResourcesTest.class, test);
            Method results = test.getDeclaredMethod("seededResults", String.class);
            results.setAccessible(true);
            List<?> separate = (List<?>) results.invoke(null, library);
            assertEquals(separate.size(), together.size());
            for (int i = 0; i < together.size(); i++) {
                assertEquals(separate.get(i), together.get(i), library + " reads files that are not its own");
            }
        }
    }

    /** What every benchmark method of one library returns in five calls, each method on freshly prepared state. */
    static List<String> seededResults(String library) throws Exception {
        List<String> results = new ArrayList<>();
        for (Method method : WorkloadTest.benchmarkMethods()
                .filter(method -> method.getName().endsWith("_" + library))
                .toList()) {
            for (String parameterValue : WorkloadTest.parameterValues(method)) {
                Object benchmark =
                        method.getDeclaringClass().getDeclaredConstructor().newInstance();
                Object[] arguments = new Object[method.getParameterCount()];
                for (int i = 0; i < arguments.length; i++) {
                    arguments[i] = WorkloadTest.state(method.getParameterTypes()[i], parameterValue);
                    WorkloadTest.setUp(arguments[i], Level.Iteration);
                }
                for (int call = 1; call <= WorkloadTest.CALLS; call++) {
                    String where = WorkloadTest.name(method)
                            + (parameterValue == null ? "" : ", " + parameterValue + " per batch") + ", call " + call;
                    results.add(where + ": " + WorkloadTest.fingerprint(method.invoke(benchmark, arguments)));
                }
            }
        }
        return results;
    }
}
