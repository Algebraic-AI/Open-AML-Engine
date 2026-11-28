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

import random

from ..core import lowerOrEqual
from .. import USE_BITARRAYS
from ..io import loadAtomizationFromFile, loadAtomizationFromFileUsingBitarrays

# Names exported by `from ... import *`
__all__ = [
    "atomizationToText",
    "atomSetToLatex",
    "discriminantAtomSubset",
    "reduceAtomSet",
]


def reduceAtomSet(atoms, nDuples):
    asetCopy = atoms.copy()
    random.shuffle(asetCopy)
    nDuplesCopy = nDuples.copy()
    random.shuffle(nDuplesCopy)

    result = []
    for nDuple in nDuplesCopy:
        if lowerOrEqual(nDuple.L, nDuple.R, result):
            for at in asetCopy:
                if not at.ucs.isdisjoint(nDuple.L):
                    if at.ucs.isdisjoint(nDuple.R):
                        result.append(at)
                        break

    return result


def discriminantAtomSubset(atoms, nDuples):
    result = []
    for at in atoms:
        for nDuple in nDuples:
            if not at.ucs.isdisjoint(nDuple.L):
                if at.ucs.isdisjoint(nDuple.R):
                    result.append(at)
                    break
    return result


def atomizationToText(filePathAndName):
    # Each loader only reads files saved with the matching amlset (bitarray or set)
    if USE_BITARRAYS:
        _, loadedAtomization = loadAtomizationFromFileUsingBitarrays(filePathAndName)
    else:
        _, loadedAtomization = loadAtomizationFromFile(filePathAndName)
    with open(filePathAndName + ".txt", "w") as f:
        for at in loadedAtomization:
            line = ""
            for c in at.ucs:
                line += str(c) + ","
            line += "\n"
            f.write(line)


def atomSetToLatex(rename, cmanager, atoms):
    atoms.sort(key=lambda at: len(at.ucs))

    reversedNameDictionary = cmanager.getReversedNameDictionary()
    allstring = r"\[ ["

    n = 1
    for at in atoms:
        auxStr = ""
        atomList = list(at.ucs.copy())
        atomList.sort()
        for c in atomList:
            # The dictionary is keyed by the constant index
            if c not in reversedNameDictionary:
                raise KeyError(f"constant {c} has no name in the constant manager")
            auxStr += rename[reversedNameDictionary[c]]

        auxStr = r"\phi_{" + auxStr + "}"

        if allstring != r"\[ [":
            allstring += ","

        if len(allstring) > 120 * n:
            n += 1
            allstring += r"\]\["

        allstring += auxStr

    allstring += r"] \]"
    return allstring
