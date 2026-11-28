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

import pickle
import os
import subprocess
import numpy as np
from pathlib import Path
from . import core as sc
from . import amlset
from . import config
from .aml_fast import aml_fast as af
from .aml_fast.amlFastBitarrays import bitarray
from . import USE_CHAINS
from . import USE_FAST_CMANAGER
from . import USE_FAST_UCSEGMENT

# Names exported by `from ... import *`
__all__ = [
    "loadAtomizationFromFile",
    "loadAtomizationFromFileUsingBitarrays",
    "log",
    "logCrit",
    "logDebug",
    "logError",
    "logInfo",
    "logWarn",
    "saveAtomizationOnFile",
    "saveAtomizationOnFileUsingBitarrays",
]

# -----------------------------------------------------------------------------
# Logging


def log(level, *msg, **kwargs):
    if level >= config.verbosityLevel:
        print(*msg, **kwargs)


def logDebug(*msg, **kwargs):
    log(config.Verbosity.Debug, *msg, **kwargs)


def logInfo(*msg, **kwargs):
    log(config.Verbosity.Info, *msg, **kwargs)


def logWarn(*msg, **kwargs):
    log(config.Verbosity.Warn, *msg, **kwargs)


def logError(*msg, **kwargs):
    log(config.Verbosity.Error, *msg, **kwargs)


def logCrit(*msg, **kwargs):
    log(config.Verbosity.Crit, *msg, **kwargs)


# -----------------------------------------------------------------------------
# Saving


def saveAtomizationOnFile(atomization, cmanager, filePathAndName):
    """
    Save 'atomization' and 'cmanager' to 'filePathAndName'.aml.
    It only works if amlset is an alias for set. If using bitarrays,
    use saveAtomizationOnFileUsingBitarrays instead.
    """
    print("Saving in file as", filePathAndName)
    try:
        git_call = subprocess.run(
            ["git", "log", "-1", '--pretty=format:"%H"'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        git_hash = git_call.stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Not in a git repository, or git is not installed
        git_hash = "UNKNOWN HASH"

    with open(filePathAndName + ".atemp", "wb") as output:
        # Pickle version using git hash
        pickle.dump(git_hash, output, pickle.HIGHEST_PROTOCOL)
        # Pickle constant manager
        cmanager.embeddingConstants = set(cmanager.embeddingConstants)
        pickle.dump(cmanager, output, pickle.HIGHEST_PROTOCOL)
        cmanager.embeddingConstants = amlset(cmanager.embeddingConstants)
        for at in atomization:
            if sc.UCSegment == sc.UCSegment_impl_wChains:
                if at.ucs.cmanager is not None and at.ucs.cmanager != cmanager:
                    raise ValueError()
                at.ucs.cmanager = None
                pickle.dump(at, output, pickle.HIGHEST_PROTOCOL)
                at.ucs.cmanager = cmanager
            else:
                pickle.dump(at, output, pickle.HIGHEST_PROTOCOL)

    os.rename(filePathAndName + ".atemp", filePathAndName + ".aml")


def loadAtomizationFromFile(filePathAndName):
    """
    Load 'cmanager' and 'atomization' from 'filePathAndName'.aml.
    It only works if amlset is an alias for set. If using bitarrays,
    use loadAtomizationFromFileUsingBitarrays instead.
    """
    print("Loading file", filePathAndName)
    git_hash = "UNKNOWN HASH"
    try:
        with open(filePathAndName + ".aml", "rb") as inputfile:
            git_hash = pickle.load(inputfile)
            if isinstance(git_hash, str):
                cmanager = pickle.load(inputfile)
            else:
                cmanager = git_hash
            cmanager.embeddingConstants = amlset(cmanager.embeddingConstants)
            loadedAtomization = []
            while True:
                try:
                    at = pickle.load(inputfile)
                    if sc.UCSegment == sc.UCSegment_impl_wChains:
                        at.ucs.cmanager = cmanager
                    at.unionUpdateEntrance = -1
                    loadedAtomization.append(at)

                except EOFError:
                    break
    except ModuleNotFoundError:
        # The file was pickled with a version of the code whose modules no
        # longer exist: report the version it was saved with and stop
        COLOR_RED = "\033[1;31m"
        COLOR_RESET = "\033[0m"
        print(f"{COLOR_RED}File saved with version: {git_hash}{COLOR_RESET}")
        raise
    return cmanager, loadedAtomization


def saveAtomizationOnFileUsingBitarrays(atomization, cmanager, filePathAndName):  # fmt:skip
    """
    Save 'atomization' and 'cmanager' to 'filePathAndName'.aml.
    It only works if amlset is an alias for bitarray. If using bitarrays,
    use saveAtomizationOnFile instead.
    """
    try:
        git_call = subprocess.run(
            ["git", "log", "-1", '--pretty=format:"%H"'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        git_hash = git_call.stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        # Not in a git repository, or git is not installed
        git_hash = "UNKNOWN HASH"

    # Set up paths and extensions
    filename = Path(filePathAndName + ".aml")
    filename_temp = Path(filePathAndName + ".atemp")
    print("Saving in file as", filename)

    # Create buffer with ucs
    if USE_CHAINS:
        segments = [bitarray(at.ucs.isolatedConstants) for at in atomization]
    else:
        segments = [bitarray(at.ucs) for at in atomization]
    handles = [s._segment_handle[0] for s in segments]
    length_buffer = af.caml.segment_getAllSegmentsBufferLength(
        handles, len(atomization)
    )
    buffer = np.empty([length_buffer], dtype=np.byte)
    buffer_ptr = af.ffi.cast("char *", buffer.ctypes.data)
    af.caml.segment_getAllSegmentsBuffer(
        buffer_ptr,
        handles,
        len(atomization),
    )

    with open(filename_temp, "wb") as output:
        # Pickle version using git hash
        pickle.dump(git_hash, output, pickle.HIGHEST_PROTOCOL)
        # Pickle constant manager
        if not USE_FAST_CMANAGER:
            cmanager.embeddingConstants = set(cmanager.embeddingConstants)
            pickle.dump(cmanager, output, pickle.HIGHEST_PROTOCOL)
            cmanager.embeddingConstants = amlset(cmanager.embeddingConstants)
        else:
            pickle.dump(cmanager, output, pickle.HIGHEST_PROTOCOL)
        pickle.dump(len(atomization), output, pickle.HIGHEST_PROTOCOL)
        if USE_CHAINS:
            for at in atomization:
                if at.ucs.cmanager is not cmanager and at.ucs.cmanager is not None:
                    raise ValueError()

        gens = [at.gen for at in atomization]
        Gs = [at.G for at in atomization]
        pickle.dump(gens, output, pickle.HIGHEST_PROTOCOL)
        pickle.dump(Gs, output, pickle.HIGHEST_PROTOCOL)
        if USE_CHAINS:
            if USE_FAST_UCSEGMENT:
                chains = [at.ucs._getChains() for at in atomization]
            elif sc.UCSegment == sc.UCSegment_impl_wChains:
                chains = [at.ucs.chains for at in atomization]
            else:
                raise ValueError()
            pickle.dump(chains, output, pickle.HIGHEST_PROTOCOL)

        # Pickle ucs buffer
        pickle.dump(buffer, output, pickle.HIGHEST_PROTOCOL)

    filename_temp.rename(filename)


def loadAtomizationFromFileUsingBitarrays(filePathAndName):
    """
    Load 'cmanager' and 'atomization' from 'filePathAndName'.aml.
    It only works if amlset is an alias for bitarray. If using sets,
    use loadAtomizationFromFile instead.
    """
    git_hash = "UNKNOWN HASH"
    try:
        filename = Path(filePathAndName + ".aml")
        print("Loading file", filename)
        # Read file
        with open(filename, "rb") as inputfile:
            git_hash = pickle.load(inputfile)
            if isinstance(git_hash, str):
                cmanager = pickle.load(inputfile)
            else:
                cmanager = git_hash
            if not USE_FAST_CMANAGER:
                cmanager.embeddingConstants = amlset(cmanager.embeddingConstants)
            atomization_len = pickle.load(inputfile)
            atomization = []
            gens = pickle.load(inputfile)
            Gs = pickle.load(inputfile)
            if USE_CHAINS:
                chains = pickle.load(inputfile)
            buffer = pickle.load(inputfile)

        # Read data into bitarrays
        segments = [bitarray() for _ in range(atomization_len)]
        handles = [b._segment_handle for b in segments]
        buffer_ptr = af.ffi.cast("char *", buffer.ctypes.data)
        af.caml.segment_buildFromBuffer(
            buffer_ptr,
            handles,
            bitarray.gsm,
        )

        # Assign bitarrays to atoms ucs
        for k in range(atomization_len):
            at = sc.Atom(0, 0, set(segments[k]))
            at.gen = gens[k]
            at.G = Gs[k]
            if USE_CHAINS:
                at.ucs.cmanager = cmanager
                if USE_FAST_UCSEGMENT:
                    at.ucs._setChains(chains[k])
                elif sc.UCSegment == sc.UCSegment_impl_wChains:
                    at.ucs.chains = chains[k]
                else:
                    raise ValueError()
            atomization.append(at)
    except ModuleNotFoundError:
        # The file was pickled with a version of the code whose modules no
        # longer exist: report the version it was saved with and stop
        COLOR_RED = "\033[1;31m"
        COLOR_RESET = "\033[0m"
        print(f"{COLOR_RED}File saved with version: {git_hash}{COLOR_RESET}")
        raise

    return cmanager, atomization


