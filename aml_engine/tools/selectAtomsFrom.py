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

from .. import CSegment
from .. import lowerOrEqual
from .. import amlset
import random

# Names exported by `from ... import *`
__all__ = [
    "calculateDiscriminants",
    "prioritizeByOutOfContextSet",
    "reduceAtomization",
    "selectAtomsFromNegativeDuples",
    "selectAtomsFromNegativeDuplesAndExplicit",
    "selectAtomsFromNegativeDuplesInTermSpace",
]


def prioritizeByOutOfContextSet(atoms, OutK):
    random.shuffle(atoms)
    atoms.sort(key=lambda at: len(at.ucs & OutK))
    return atoms


def selectAtomsFromNegativeDuplesAndExplicit(atoms, negativeDuples, startWith, repeat, contextConstantSet, verbose=True):
    assert isinstance(contextConstantSet, CSegment)

    if len(atoms) == 0:
        return atoms, [], False

    negativeDuplesCopy = negativeDuples.copy()
    random.shuffle(negativeDuplesCopy)

    asetCopy = atoms.copy()
    random.shuffle(asetCopy)

    OutK = contextConstantSet.copy()
    asetCopy = prioritizeByOutOfContextSet(asetCopy, OutK)

    selection = startWith.copy()
    if selection:
        raise NotImplementedError()

    while asetCopy:
        at = asetCopy[0]
        asetCopy = asetCopy[1:]

        discriminative = False
        aux = []
        for nDuple in negativeDuplesCopy:
            if not lowerOrEqual(nDuple.L, nDuple.R, [at]):
                discriminative = True
            else:
                aux.append(nDuple)
        negativeDuplesCopy = aux

        if discriminative:
            selection.append(at)
            newOutK = OutK - at.ucs
            if len(newOutK) != len(OutK) and negativeDuplesCopy:
                OutK = newOutK
                asetCopy = prioritizeByOutOfContextSet(asetCopy, OutK)

        if not negativeDuplesCopy:
            break

    if negativeDuplesCopy:
        inconsistent = True
    else:
        inconsistent = False

    if verbose:
        print(
            "atom set reduced from ",
            len(atoms),
            "to ",
            len(selection),
            "using a negative duple set of size",
            len(negativeDuples),
        )

    if repeat:
        if len(atoms) != len(selection):
            if verbose:
                print("repeat..")
            selection, rest, inconsistent = selectAtomsFromNegativeDuples(
                selection,
                negativeDuples,
                startWith,
                repeat,
                verbose,
            )
            asetCopy.extend(rest)

    return selection, asetCopy, inconsistent


def selectAtomsFromNegativeDuples(atoms, negativeDuples, startWith, repeat=False, verbose=True):
    if len(atoms) == 0:
        return atoms, [], False

    random.shuffle(negativeDuples)

    inconsistent = False
    asetCopy = atoms.copy()

    random.shuffle(asetCopy)

    selection = startWith.copy()
    for nDuple in negativeDuples:
        if lowerOrEqual(nDuple.L, nDuple.R, selection):
            discriminated = False
            for j, at in enumerate(asetCopy):
                if not lowerOrEqual(nDuple.L, nDuple.R, [at]):
                    selection.append(asetCopy[j])
                    del asetCopy[j]

                    discriminated = True
                    break

            if not discriminated:
                inconsistent = True

    if verbose:
        print(
            "atom set reduced from ",
            len(atoms),
            "to ",
            len(selection),
            "using a negative duple set of size",
            len(negativeDuples),
        )

    if repeat:
        if len(atoms) != len(selection):
            if verbose:
                print("repeat..")
            selection, rest, inconsistent = selectAtomsFromNegativeDuples(
                selection, negativeDuples, startWith, repeat, verbose
            )
            asetCopy.extend(rest)

    return selection, asetCopy, inconsistent


def selectAtomsFromNegativeDuplesInTermSpace(negativeDuples, startWith=None, precalculatedDiscriminants=True, repeat=False, verbose=True):
    if startWith is None:
        startWith = amlset()
    negs = negativeDuples.copy()
    prevSubset = None
    subset = startWith.copy()
    prevLen = -1
    while len(subset) != prevLen:
        prevLen = len(subset)
        subset = startWith.copy()
        random.shuffle(negs)
        fPositives = 0
        for i, duple in enumerate(negs):
            if precalculatedDiscriminants:
                disc = duple.disc
            else:
                disc = duple.wL.las - duple.wR.las
            if not (prevSubset is None):
                disc = disc & prevSubset  # Do not use &=
            if not bool(disc & subset):
                if not bool(disc):
                    fPositives += 1
                else:
                    one = random.choice(tuple(disc))
                    subset.add(one)

        print("subset of", len(subset), "selected. False positives:", fPositives) 
        if not repeat:
            break

        prevSubset = subset

    return subset

def calculateDiscriminants(negativeDuples):
    print("calculating discriminats")
    for duple in negativeDuples:
        duple.disc = duple.wL.las - duple.wR.las

def reduceAtomization(atomization, negativeDuples, reductionTarget=10, startWith=None, precalculatedDiscriminants=True, repeat=False, verbose=True):
    if startWith is None:
        startWith = amlset()
    selection = startWith.copy()
    totalSize = len(atomization)

    if precalculatedDiscriminants:
        calculateDiscriminants(negativeDuples)

    k = 0
    while True:
        # Instead of calculating a single subset, an array of subsets can be computed in parallel
        k += 1
        subselection = selectAtomsFromNegativeDuplesInTermSpace(negativeDuples, startWith, precalculatedDiscriminants, repeat, verbose)
        selection |= subselection
        if verbose:
            print("-------------------------------------------------------------------- subsets:", k, "size",  len(selection))
        if (len(selection) > totalSize/reductionTarget):
            return selection,  [atomization[i] for i in selection]
