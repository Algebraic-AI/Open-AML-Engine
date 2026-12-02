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

# Optional: install aml_engine with pip, so it can be imported from anywhere.
# Not needed to run the examples, which import aml_engine from this folder.
#
#   pip install .                          # release mode
#   AML_BUILD_MODE=fast pip install .      # debug, release or fast (see README)
#
# The C library is compiled with aml_engine/aml_fast/build_amlFastLibrary.py,
# the same script used by make.sh, so it is also left built in this folder.

import os
import shutil
import subprocess
import sys
import sysconfig

from setuptools import Extension, find_packages, setup
from setuptools.command.build_ext import build_ext

HERE = os.path.dirname(os.path.abspath(__file__))
AML_FAST_DIR = os.path.join(HERE, "aml_engine", "aml_fast")
MODULE_NAME = "amlCompiledLibrary"
BUILD_MODES = ("debug", "release", "fast")


class BuildAmlFastLibrary(build_ext):
    """Compile the C library with build_amlFastLibrary.py and copy it into the package."""

    def build_extension(self, ext):
        mode = os.environ.get("AML_BUILD_MODE", "release")
        if mode not in BUILD_MODES:
            raise ValueError(f"AML_BUILD_MODE={mode!r} is not supported, use one of {', '.join(BUILD_MODES)}")

        try:
            subprocess.run(
                [sys.executable, "build_amlFastLibrary.py", mode], cwd=AML_FAST_DIR, check=True
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Building the AML C library failed ({mode} mode), see the compiler output above") from e

        built = os.path.join(AML_FAST_DIR, MODULE_NAME + sysconfig.get_config_var("EXT_SUFFIX"))
        if not os.path.isfile(built):
            raise RuntimeError(f"Building the AML C library did not produce {built}")

        target = self.get_ext_fullpath(ext.name)
        if os.path.abspath(target) != os.path.abspath(built):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(built, target)


setup(
    name="open-aml-engine",
    version="2.0",
    description="Algebraic Machine Learning engine",
    license="GPL-3.0-or-later",
    packages=find_packages(include=["aml_engine", "aml_engine.*"]),
    install_requires=["cffi", "numpy"],
    # Only declares the module; BuildAmlFastLibrary compiles it
    ext_modules=[Extension("aml_engine.aml_fast." + MODULE_NAME, sources=[])],
    cmdclass={"build_ext": BuildAmlFastLibrary},
    zip_safe=False,
)
