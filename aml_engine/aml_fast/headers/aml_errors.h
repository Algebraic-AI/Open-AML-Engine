/*
 * ----------------------------------------------------------------------------
 *
 *        A L G E B R A I C   A I
 *
 * Copyright (C) 2026 Algebraic AI
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 * ----------------------------------------------------------------------------
 */

#ifndef AML_ERRORS_H
#define AML_ERRORS_H

#include <stdio.h>
#include <stdlib.h>

// An error in the C extension stops the program with a message naming the file,
// line and function. The message goes to stderr, which is not buffered, so it is
// not lost when the output is redirected to a file; stdout is flushed first so
// the message comes after everything printed before it.

#define AML_FAIL(...)                                                               \
    do {                                                                            \
        fflush(stdout);                                                             \
        fprintf(stderr, "\033[1;31m[%s:%d %s] ", __FILE__, __LINE__, __func__);     \
        fprintf(stderr, __VA_ARGS__);                                               \
        fprintf(stderr, "\033[0m\n");                                               \
        abort();                                                                    \
    } while (0)

#define IF_THEN_ABORT(check, ...)      \
    do {                               \
        if (check) AML_FAIL(__VA_ARGS__); \
    } while (0)

#define TODO(message) AML_FAIL("%s", "not implemented: " message)

// calloc that stops with a message when out of memory. Use it instead of arrays
// on the stack sized by the data, which overflow the stack (segfault) when large
static inline void* aml_calloc(size_t count, size_t size)
{
    void* ptr = calloc(count ? count : 1, size);
    if (!ptr) AML_FAIL("out of memory allocating %zu x %zu bytes", count, size);
    return ptr;
}

#endif
