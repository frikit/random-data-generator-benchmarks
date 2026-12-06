/*
 * Copyright (c) 2026 random-data-generator contributors
 *
 * Licensed under the MIT License. See LICENSE in the project root for license information.
 */
package io.github.frikit.rdg.benchmarks;

import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.Collections;
import java.util.Enumeration;
import java.util.List;

/**
 * One library, loaded a second time so that the resources it reads are its own.
 *
 * <p>JavaFaker and DataFaker both read their locale files from the root of the class path, through the loader of
 * their own classes, and 192 paths are in both jars, {@code /en/name.yml} and {@code /en/address.yml} among them. On
 * one class path the first jar wins, so one of the two would be measured on the other's files. This loader defines the
 * classes of one library's packages itself, and the one class that calls the library for the benchmarks, and it
 * answers a resource lookup from the library's jar before it asks its parent. Every other class comes from the
 * parent, so what the caller returns, and the interface it implements, are the benchmarks' own.
 */
final class IsolatedLibrary extends ClassLoader {

    private final String libraryPackages;
    private final String caller;
    private final URLClassLoader jar;

    /**
     * @param library a class in the root package of the library; its package and its jar are the library's
     * @param caller the class that calls the library; it is defined here too, so that it links to these classes
     */
    IsolatedLibrary(Class<?> library, Class<?> caller) {
        super(caller.getClassLoader());
        this.libraryPackages = library.getPackageName() + ".";
        this.caller = caller.getName();
        this.jar = new URLClassLoader(
                new URL[] {library.getProtectionDomain().getCodeSource().getLocation()}, null);
    }

    /** A new instance of the caller, which links to the library as this loader defines it. */
    <T> T newCaller(Class<T> type) {
        try {
            return type.cast(loadClass(caller).getConstructor().newInstance());
        } catch (ReflectiveOperationException failure) {
            throw new IllegalStateException("Cannot prepare " + caller + " in its own class loader", failure);
        }
    }

    @Override
    protected Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
        if (!name.startsWith(libraryPackages) && !name.equals(caller)) {
            return super.loadClass(name, resolve);
        }
        synchronized (getClassLoadingLock(name)) {
            Class<?> type = findLoadedClass(name);
            if (type == null) {
                type = define(name);
            }
            if (resolve) {
                resolveClass(type);
            }
            return type;
        }
    }

    private Class<?> define(String name) throws ClassNotFoundException {
        URL file = getResource(name.replace('.', '/') + ".class");
        if (file == null) {
            throw new ClassNotFoundException(name);
        }
        try (InputStream content = file.openStream()) {
            byte[] bytes = content.readAllBytes();
            return defineClass(name, bytes, 0, bytes.length);
        } catch (IOException failure) {
            throw new ClassNotFoundException(name, failure);
        }
    }

    /** The library's jar first: a path that it has is never answered from another jar. */
    @Override
    public URL getResource(String name) {
        URL own = jar.findResource(name);
        return own != null ? own : super.getResource(name);
    }

    @Override
    public Enumeration<URL> getResources(String name) throws IOException {
        List<URL> own = Collections.list(jar.findResources(name));
        return own.isEmpty() ? super.getResources(name) : Collections.enumeration(own);
    }
}
