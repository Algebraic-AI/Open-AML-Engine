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

import faulthandler
import sys

# The C extension stops the program on an error (abort or segfault). Make sure the
# output so far and the Python traceback are not lost, also when redirected to a file
faulthandler.enable()
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

# The engine's own recursion is shallow (amldl expressions, nested t-vectors).
# Allow some headroom over Python's default of 1000, never lowering a higher limit
sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000))

USE_CHAINS = True
USE_BITARRAYS = True
USE_TRACEHELPER = True
USE_FAST_CMANAGER = True
USE_FAST_UCSEGMENT = True
USE_FAST_LCSEGMENT = True

if USE_BITARRAYS:
    from .aml_fast.amlFastBitarrays import bitarray
    amlset = bitarray
else:
    amlset = set

if not USE_CHAINS:
    if USE_FAST_LCSEGMENT:
        raise ValueError("Incompatible USE_FAST_LCSEGMENT with USE_CHAINS=False")
    if USE_FAST_UCSEGMENT:
        raise ValueError("Incompatible USE_FAST_UCSEGMENT with USE_CHAINS=False")

from .core import *
from .learners import *
from .io import *
from .tools import *
from . import amldl

# Consistency checks for debugging: aml_engine.internal.<name>
from . import internal