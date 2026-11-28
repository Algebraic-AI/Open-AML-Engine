# ----------------------------------------------------------------------------
#
#        A L G E B R A I C   A I
#
# Copyright (C) 2026 Algebraic AI
# SPDX-License-Identifier: GPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ----------------------------------------------------------------------------

from cffi import FFI
from setuptools import Distribution, Extension
import os
import shutil
import sys

# Compilation modes. Python adds "-DNDEBUG -O2" to every extension build, so
# "-UNDEBUG" is needed to keep asserts enabled, and "-O*" here overrides "-O2".
COMMON_FLAGS = ["-Wall", "-Wextra", "-Wshadow", "-fopenmp"]
MODE_FLAGS = {
    # Unoptimized, full debug info, asserts enabled. For gdb and crash hunting.
    "debug": ["-O0", "-g3", "-fno-omit-frame-pointer", "-UNDEBUG"],
    # Optimized, portable to any x86-64 CPU with AVX2, asserts enabled. Default.
    "release": ["-O3", "-march=x86-64-v3", "-g", "-UNDEBUG"],
    # Highest performance, tuned to the CPU that builds it, asserts disabled.
    # The binary may not run on a different CPU.
    "fast": ["-O3", "-march=native", "-mtune=native", "-g0", "-DNDEBUG"],
}

# Read input arguments to pick the compilation mode
mode = "release"  # default
for cmd in sys.argv[1:]:
    if cmd in MODE_FLAGS:
        mode = cmd
    else:
        print("Argument", cmd, "not supported. Argument ignored.")

print("Compilation mode:", mode, " ".join(MODE_FLAGS[mode]))

# C sources (.c) live in SOURCE_DIR and header files (.h) in HEADER_DIR. Object
# files (.o) go to BUILD_DIR; the compiled module (.so) and the C code generated
# by cffi stay in this folder.
SOURCE_DIR = "src"
HEADER_DIR = "headers"
BUILD_DIR = "build"
MODULE_NAME = "amlCompiledLibrary"

# Remove objects from a previous build so modes are never mixed
shutil.rmtree(BUILD_DIR, ignore_errors=True)

ffibuilder = FFI()

with open(os.path.join(HEADER_DIR, "build_amlFastLibrary_externalFunctions.h")) as f:
    cdef_text = f.read()

with open(os.path.join(HEADER_DIR, "amlFast_bitarrays.h")) as f:
    cdef_text += "\n"
    cdef_text += f.read()

with open(os.path.join(HEADER_DIR, "cmanager.h")) as f:
    cdef_text += "\n"
    cdef_text += f.read()

with open(os.path.join(HEADER_DIR, "ucsegment.h")) as f:
    cdef_text += "\n"
    cdef_text += f.read()

with open(os.path.join(HEADER_DIR, "lcsegment.h")) as f:
    cdef_text += "\n"
    cdef_text += f.read()

with open(os.path.join(HEADER_DIR, "setfinder.h")) as f:
    cdef_text += "\n"
    cdef_text += f.read()

ffibuilder.cdef(cdef_text)

SOURCES = [
    "amlFast_bitarrays.c",
    "aml_fast.c",
    "aml_tools.c",
    "cbar_buffer.c",
    "bitarrays.c",
    "cbar.c",
    "hashMap.c",
    "cmanager.c",
    "ucsegment.c",
    "lcsegment.c",
    "setfinder.c",
]
BUILD_OPTIONS = dict(
    include_dirs=[HEADER_DIR],
    extra_compile_args=COMMON_FLAGS + MODE_FLAGS[mode],
    extra_link_args=["-fopenmp"],
)

ffibuilder.set_source(
    MODULE_NAME,
    """
    #include "build_amlFastLibrary_externalFunctions.h"
    #include "amlFast_bitarrays.h"
    #include "cmanager.h"
    #include "ucsegment.h"
    #include "lcsegment.h"
    #include "setfinder.h"
    """,
)

# Write the cffi wrapper code, then compile it with the sources. setuptools
# is called directly (rather than ffibuilder.compile) so that object files go
# to BUILD_DIR instead of next to their .c files.
ffibuilder.emit_c_code(MODULE_NAME + ".c")
ext = Extension(
    MODULE_NAME,
    sources=[MODULE_NAME + ".c"] + [os.path.join(SOURCE_DIR, f) for f in SOURCES],
    **BUILD_OPTIONS,
)
dist = Distribution({"ext_modules": [ext]})
build_ext = dist.get_command_obj("build_ext")
build_ext.build_temp = BUILD_DIR
build_ext.build_lib = "."
build_ext.force = True
dist.run_command("build_ext")
