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

import importlib.util as _importlib_util
import os as _os

# The C extension is built by make.sh, it is not in the repository. Every module of
# aml_fast needs it, so say how to build it instead of failing on the first import
if _importlib_util.find_spec(__name__ + ".amlCompiledLibrary") is None:
    raise ImportError(
        "the AML C extension (aml_engine/aml_fast/amlCompiledLibrary*.so) is not built. "
        f"Build it with: bash {_os.path.join(_os.path.dirname(_os.path.dirname(__file__)), 'make.sh')} "
        "(see 'Compiling' in the README)"
    )

from .amlFastBitarrays import bitarray
bitarray.init()
