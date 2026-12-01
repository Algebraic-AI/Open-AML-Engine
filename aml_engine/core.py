# -*- coding: utf-8 -*-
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

"""
Created on Fri Dec 11 12:33:49 2020

@author: Fernando
"""

import random
import traceback

from .aml_fast.aml_fast import runCompiled, SetFinder_delete
from . import amlset
from .io import logDebug, logInfo, logWarn, logError
from . import USE_BITARRAYS
from . import USE_CHAINS
from . import USE_FAST_CMANAGER
from . import USE_FAST_UCSEGMENT
from . import USE_FAST_LCSEGMENT

# Names exported by `from ... import *`
__all__ = [
    "Atom",
    "atomizationCopy",
    "atomsIn",
    "atomsNotIn",
    "calculateLowerAtomicSegment",
    "ConstantManager",
    "ConstantManager_impl",
    "ConstantManager_impl_wChains",
    "CSegment",
    "CSegment_impl_wChains",
    "Duple",
    "enforce",
    "fullCross",
    "fullCrossingProduct",
    "Holder",
    "interpretTerm",
    "LCS",
    "LCSegment",
    "LCSegment_impl_wChains",
    "lowerOrEqual",
    "Model",
    "printAtomSetWithNames",
    "printCSpectrum",
    "printGENSpectrum",
    "printGSpectrum",
    "printLSpectrum",
    "removeRedundantAtoms",
    "removeRedundantAtomsSegregatingCurrentGeneration",
    "removeRepeatedAtoms",
    "separateCurrentGeneration",
    "separateDiscriminant",
    "SetFinder",
    "sparseCross",
    "termSpace",
    "TraceHelper",
    "Tracer",
    "UCSegment",
    "UCSegment_impl_wChains",
    "WrappedTerm",
]


def _lenUpTo2(s):
    """len(s) capped at 2. Bitarrays stop counting early with len_upto2."""
    return s.len_upto2() if USE_BITARRAYS else min(len(s), 2)


# -----------------------------------------------------------------------------


class Atom:
    """
    Individual atom from an atomization model.

    Vars:
    ucs (UCSegment) : representation of the upper constant segment of the atom
    gen (int)       : iteration at which the atom was created
    G   (int)       : amount of crossings needed to produce the atom
    ID  (int)       : unique identifier
    """

    IDS = 0

    def __init__(self, epoch, generation, ucsparam):
        """
        Note that the 'ucsparam' is copied when creating an atom.
        """

        self.ucs = UCSegment(ucsparam)
        self.epoch = epoch
        self.gen = generation
        self.redundancyChecked = False
        self.G = 0
        self.trace = None
        self.unionUpdateEntrance = -1
        Atom.IDS += 1
        self.ID = Atom.IDS

    def __setstate__(self, state):
        # An unpickled atom keeps its ID: raise the counter so new atoms get higher
        # ones (TraceHelper and redundancy removal assume IDs are unique)
        self.__dict__.update(state)
        Atom.IDS = max(Atom.IDS, self.ID)

    def __eq__(self, other):
        if self is other: 
            return True 
        return self.ucs == other.ucs

    def __repr__(self):
        if USE_CHAINS:
            if USE_FAST_UCSEGMENT:
                return (
                    f"ucs: {self.ucs.isolatedConstants}\n"
                    f"chains: {self.ucs._getChains()}\n"
                    f"trace: {self.trace}\n"
                )
            else:
                return (
                    f"ucs: {self.ucs.isolatedConstants}\n"
                    f"chains: {self.ucs.chains}\n"
                    f"trace: {self.trace}\n"
                )
        else:
            return f"ucs: {self.ucs}\n" f"trace: {self.trace}\n"

    def __str__(self):
        if USE_CHAINS:
            return f"Atom(c: {', '.join(str(x) for x in self.ucs.isolatedConstants)} / ch: {self.ucs.chains})"
        else:
            return f"Atom({', '.join(str(x) for x in self.ucs)})"

    def copy(self):
        ret = Atom(self.epoch, self.gen, self.ucs)
        ret.G = self.G
        return ret

    def atomUnion(self, at, epoch):
        """Return the union of this atom and `at`, the atom whose upper constant
        segment is the union of both (written phi ▽ psi in the paper). This is how
        crossing builds new atoms. G counts the crossings that led to the atom.
        """
        ret = Atom(epoch, max(self.gen, at.gen), [])
        ret.ucs = self.ucs | at.ucs
        ret.G = max(self.G + 1, at.G)

        if isinstance(self.ucs, UCSegment_impl_wChains):
            if (self.ucs._cache is not None) and (at.ucs._cache is not None):
                if self.ucs._cache_lastDefConstantOrChain == at.ucs._cache_lastDefConstantOrChain:  # fmt:skip
                    ret.ucs._cache = self.ucs._cache | at.ucs._cache
                    ret.ucs._cache_lastDefConstantOrChain = self.ucs._cache_lastDefConstantOrChain  # fmt:skip
        return ret

    def ucsToNames(self, reversedNameDictionary):
        """Return the constants of the upper segment, sorted, with each one replaced by
        its name when it has one.
        """
        lucs = list(self.ucs)
        lucs.sort(key=lambda idx: idx)
        ret = []
        for indx in lucs:
            sindx = "@" + str(indx)
            if sindx in reversedNameDictionary:
                ret.append(reversedNameDictionary[sindx])
            else:
                ret.append(indx)

        return ret

    def printAtomWithPrefixAndNames(self, prefix, reversedNameDictionary):
        """Print the atom with its constant names, size, epoch and generation."""
        print(
            prefix,
            "Atom  ",
            self.ucsToNames(reversedNameDictionary),
            "Length:",
            len(self.ucs),
            "ep:",
            self.epoch,
            "gen:",
            self.gen,
        )

    def toPinningTerm(self, C):
        """Return the pinning term of the atom: the term made of every constant in C
        that is not in the upper segment of the atom (paper, Appendix D.3). It is
        used to add atoms of the union model to the dual.
        """
        assert isinstance(C, CSegment)
        pTerm = C - self.ucs
        if len(pTerm) == 0:
            raise ValueError("zero atom")
        return pTerm

    def isSizeOne(self):
        """True if the upper segment of the atom has exactly one constant."""
        if isinstance(self.ucs, amlset):
            return _lenUpTo2(self.ucs) == 1
        else:
            return self.ucs.isSizeOne()

    def __hash__(self):
        if isinstance(self.ucs, set):
            return hash(frozenset(self.ucs))
        else:
            return hash(self.ucs)


class Duple:
    """
    It represents a logic sentence of the embedding: `Left < Right`.
    It takes two terms for the left and right side of the inclusion operator.

    Vars:
    L,R (LCSegment)   : left and right terms of the Duple
    positive (bool)   : True  for positive duples (inclusion)
                        false for negative duples (exclusion)
    generation (int)  : to store generation at which it was created
    region (int)      : can be used to group duples
    hypothesis (bool) : when True the Duple is only used during training
                        if it does not create an inconsistency
    """

    def __init__(self, L, R, positive, generation, region, hypothesis=False):
        assert isinstance(L, LCSegment)
        assert isinstance(R, LCSegment)
        self.L = L
        self.R = R
        self.positive = positive
        self.generation = generation
        self.region = region
        self.hypothesis = hypothesis
        self.wL = None
        self.wR = None
        self.lastUnionUpdate = -1

    def __repr__(self):
        return f"{self.L} :: {self.R} - {self.positive}, {self.generation}, {self.generation}, {self.region}, {self.hypothesis}"

    def copy(self):
        return Duple(self.L, self.R, self.positive, self.generation, self.region, self.hypothesis)  # fmt:skip


# -----------------------------------------------------------------------------


class ConstantManager_impl:
    """
    Hold information about the model's constants.
    Establish mapping between indices and embedding constants

    Vars:
    definedWithName (Dict[str:int]) : map from names to internal indices
                                      used by the engine {name -> index}
    embeddingConstants (amlset)     : set with indices created/used
    """

    def __init__(self):
        self.lastDefConstantOrChain = -1
        self.definedWithName = {}
        self.reversedNameDict = {}
        self.embeddingConstants = amlset()

    def __eq__(self, other):
        a = self.lastDefConstantOrChain == other.lastDefConstantOrChain
        b = self.definedWithName == other.definedWithName
        c = self.embeddingConstants == other.embeddingConstants
        return a and b and c

    def setNewConstantIndex(self):
        """
        Create a new constant.
        Return the index of the new constant.
        """

        self.lastDefConstantOrChain += 1
        self.embeddingConstants.add(self.lastDefConstantOrChain)
        return self.lastDefConstantOrChain

    def setNewConstantIndexWithName(self, name):
        """
        Create a new constant and store its name in 'definedWithName".
        Return the index of the new constant.
        """

        c = self.setNewConstantIndex()
        self.definedWithName[name] = c
        self.reversedNameDict[c] = name
        return c

    def isInChain(self, cindx):
        """Without chains no constant belongs to a chain."""
        return False

    def getConstantSet(self):
        """
        Return the indices of all created constants as a CSegment.
        """

        return CSegment(self.embeddingConstants)

    def indexOfName(self, name):
        """
        Return the index of the constant or chain named 'name', or None if no
        constant or chain has that name. Same as definedWithName.get(name), in
        constant time.
        """
        return self.definedWithName.get(name)

    def getReversedNameDictionary(self):
        """
        Return a map from constants' indices to constants' names.
        """

        return self.reversedNameDict

    def updateConstantsTo(self, atomization, unionModel, storedPositives, verbose=True):
        """
        Remove unused constants from the ConstantManager.
        Removes constants not present in 'atomization',
        'unionModel', or in 'storedPositives'.
        """

        logInfo("Removing unused constants in ConstantManager")
        standing = CSegment()

        for at in atomization:
            standing |= CSegment(at.ucs)

        for at in unionModel:
            standing |= CSegment(at.ucs)

        for duple in storedPositives:
            standing |= duple.L
            standing |= duple.R

        if isinstance(standing, amlset):
            toDelete = self.embeddingConstants - standing
        else:
            toDelete = self.embeddingConstants - standing.constants

        logInfo(f"- Standing: {len(standing)}")
        logInfo(f"- Deleting: {len(toDelete)}")
        if bool(toDelete):
            self.embeddingConstants &= standing


class CSegment_impl_wChains:
    """
    Representation of a set of constants, where some can be chains.
    It needs a constant manager.

    Vars:
    constants         (amlset) : indices of all constants, including
                                 constants for particular values in chains
    chainAsDictionary          : full description of values in chains
                                 mapping {chain index -> List[Tuple(value in chain, constant index)]}
    """

    def __init__(self, param=None, copy=True):
        self.constants = amlset()
        self.chainsAsDictionary = None

        if isinstance(param, (set, amlset)) or isinstance(param, list):
            self.constants = amlset(param)
        elif isinstance(param, LCSegment):
            self.constants = param.constants.copy()
        elif isinstance(param, UCSegment):
            self.constants = param.getConstantSet()
        elif param is None:
            self.constants = amlset()

    def getChainDictionary(self, cmanager):
        """
        Return chainsAsDictionary (cached).
        """

        if not self.chainsAsDictionary is None:
            return self.chainsAsDictionary

        self.chainsAsDictionary = {}
        valuesOfConstInChains = cmanager.valuesOfConstInChains
        for c in self.constants:
            if cmanager.isInChain(c):
                chain, value = valuesOfConstInChains[c]
                if chain not in self.chainsAsDictionary:
                    self.chainsAsDictionary[chain] = []
                self.chainsAsDictionary[chain].append([value, c])

        for chain, pairlist in self.chainsAsDictionary.items():
            aux = {}
            pairlist.sort(key=lambda pair: -pair[0])
            ucs = amlset()
            auxlist = []
            for value, c in pairlist:
                ucs.add(c)
                aux[value] = ucs.copy()
                auxlist.append([value, aux[value]])
            self.chainsAsDictionary[chain] = [aux, auxlist]

        return self.chainsAsDictionary

    def copy(self):
        return CSegment(self.constants)

    def __iter__(self):
        return iter(self.constants)

    def __contains__(self, c):
        return c in self.constants

    def __sub__(self, other):
        if isinstance(other, CSegment) or isinstance(other, LCSegment):
            return CSegment(self.constants - other.constants, False)
        elif isinstance(other, UCSegment):
            return CSegment(self.constants - other.getConstantSet(), False)
        elif isinstance(other, amlset):
            return CSegment(self.constants - other, False)
        else:
            raise NotImplementedError()

    def __isub__(self, other):
        if isinstance(other, CSegment) or isinstance(other, LCSegment):
            self.constants -= other.constants
        elif isinstance(other, UCSegment):
            self.constants -= other.getConstantSet()
        else:
            raise NotImplementedError()
        return self

    def __ior__(self, other):
        if isinstance(other, CSegment) or isinstance(other, LCSegment):
            self.constants |= other.constants
        elif isinstance(other, UCSegment):
            self.constants |= other.getConstantSet()
        elif isinstance(other, amlset):
            self.constants |= other
        else:
            raise NotImplementedError()
        return self

    def __or__(self, other):
        if isinstance(other, CSegment) or isinstance(other, LCSegment):
            return CSegment(self.constants | other.constants, False)
        elif isinstance(other, UCSegment):
            return CSegment(self.constants | other.getConstantSet(), False)
        else:
            raise NotImplementedError()

    def __and__(self, other):
        assert isinstance(other, CSegment)
        return CSegment(self.constants & other.constants, False)

    def __len__(self):
        return len(self.constants)

    def __eq__(self, other):
        return self.constants == other.constants


class LCSegment_impl_wChains:
    """
    Representation of a lower constant segment, where some can be chains.
    Mainly used to describe terms.
    It needs a constant manager.

    Vars:
    constants (amlset)          : indices of all constants, including
                                  constants for particular values in chains
    chain (List[Tuple(int, float, int)]) : list of tuples with (chain index, value in chain, constant index)
    cmanager  (ConstantManager) : establish connection between indices and embedding
    """

    def __init__(self, param=None, cmanager=None):
        self.chains = []
        self.constants = amlset()
        self.cmanager = cmanager

        if (
            isinstance(param, (set, amlset))
            or isinstance(param, list)
            or isinstance(param, tuple)
        ):
            auxc = []
            for p in param:
                if isinstance(p, int):
                    if self.cmanager is None:
                        raise NotImplementedError("cmanager property cannot be None")
                    if self.cmanager.isInChain(p):
                        chain, value = self.cmanager.valuesOfConstInChains[p]
                        self.chains.append([chain, value, p])
                    auxc.append(p)
                else:
                    # we assume here tuple or list
                    if len(p) != 2:
                        raise NotImplementedError("Elements of a chain need to be defined as 2-tuples (chain index, value in chain)")  # fmt:skip

                    c = self.cmanager.getOrSetConstantIndexFromChainAndValue(p[0], p[1])
                    self.chains.append([p[0], p[1], c])
                    auxc.append(c)
        
            auxc.sort(key=lambda i: i)
            self.constants = amlset(auxc)
            self.chains.sort(key=lambda pair: pair[0])

        elif isinstance(param, LCSegment):
            self.cmanager = param.cmanager
            self.constants = param.constants.copy()
            if param.cmanager.static:
                self.chains = param.chains.copy()
            else:
                self.chains = []
                for chain in param.chains:
                    c = self.cmanager.getOrSetConstantIndexFromChainAndValue(chain[0], chain[1])  # fmt:skip
                    if c != chain[2]:
                        self.constants.remove(chain[2])
                        self.constants.add(c)
                    self.chains.append([chain[0], chain[1], c])

        elif param is None:
            self.constants = amlset()

    def __repr__(self):
        return f"{self.constants} ({self.chains})"

    def copy(self):
        return LCSegment(self)

    def issubset(self, other):
        """True if this term is a subset of `other`. A chain constant (chain, value)
        is covered by `other` when `other` has the same chain with a value greater
        than or equal to it.
        """
        assert isinstance(other, LCSegment)

        if len(other.chains) == 0:
            return self.constants.issubset(other.constants)

        if len(self.chains) == 0:
            return self.constants.issubset(other.constants)
        else:
            i = 0
            aux = self.constants.copy()
            for chain, value, c in self.chains:
                if i == len(other.chains):
                    return False
                else:
                    ochain, ovalue, oc = other.chains[i]
                    while ochain < chain:
                        i += 1
                        if i == len(other.chains):
                            return False

                        ochain, ovalue, oc = other.chains[i]
                    if chain == ochain:
                        if value > ovalue:
                            return False
                        else:
                            aux.remove(c)

                    elif ochain > chain:
                        return False

            return aux.issubset(other.constants)

    def __iter__(self):
        return iter(self.constants)

    def __contains__(self, c):
        return c in self.constants

    def __sub__(self, other):
        if isinstance(other, CSegment) or isinstance(other, LCSegment):
            return CSegment(self.constants - other.constants)
        elif isinstance(other, UCSegment):
            return CSegment(self.constants - other.getConstantSet())
        else:
            raise NotImplementedError()

    def __or__(self, other):
        assert isinstance(other, LCSegment)
        aux = LCSegment(self)
        aux |= other
        return aux

    def __ior__(self, other):
        """Union with another term. For a chain present in both, the entry with the
        larger value is kept.
        """
        assert isinstance(other, LCSegment)
        self.constants |= other.constants

        if len(other.chains) > 0:
            aux = []
            i = 0
            j = 0
            while i < len(other.chains) or j < len(self.chains):
                if i == len(other.chains):
                    aux.extend(self.chains[j:])
                    break

                if j == len(self.chains):
                    aux.extend(other.chains[i:])
                    break

                ochain, ovalue, oc = other.chains[i]
                chain, value, c = self.chains[j]

                if chain < ochain:
                    aux.append([chain, value, c])
                    j += 1
                elif ochain < chain:
                    aux.append([ochain, ovalue, oc])
                    i += 1
                else:
                    if value >= ovalue:
                        aux.append([chain, value, c])
                    else:
                        aux.append([ochain, ovalue, oc])
                    j += 1
                    i += 1

            self.chains = aux

        return self

    def __isub__(self, other):
        raise NotImplementedError()

    def __len__(self):
        return len(self.constants)

    def __eq__(self, other):
        return self.constants == other.constants

    def __hash__(self):
        if isinstance(self.constants, set):
            return hash(frozenset(self.constants))
        else:
            return hash(self.constants)


class UCSegment_impl_wChains:
    """
    Representation of an upper constant segment, where some can be chains.
    Mainly used to describe terms.
    It needs a constant manager.

    Vars:
    isolatedConstants (amlset) : indices of individual constants, not including
                                 constants in chains
    chain (List[Tuple(int, float, int)]) : list of tuples with (chain index, value in chain, constant index)
    cmanager  (ConstantManager) : establish connection between indices and embedding
    """

    def __init__(self, param):
        self.cmanager = None
        self.chains = []
        self.isolatedConstants = amlset()
        self._cache = None
        self._cache_lastDefConstantOrChain = -1

        if isinstance(param, (set, amlset)):
            self.isolatedConstants = amlset(param)
        elif isinstance(param, list):
            self.isolatedConstants = amlset(param)
        elif isinstance(param, tuple):
            assert len(param) %  4 == 0
            for i in range(0, len(param), 4):
                p = param[i:i+4]
                if self.cmanager is None:
                    self.cmanager = p[0]
                else:
                    assert self.cmanager is p[0]
                self.chains.append([p[1], p[2], p[3]])
            self.chains.sort(key=lambda pair: pair[0])

        elif isinstance(param, UCSegment):
            self.cmanager = param.cmanager
            self.chains = param.chains.copy()
            self.isolatedConstants = param.isolatedConstants.copy()
        else:
            raise NotImplementedError()

    def __setattr__(self, attr, value):
        # The cached constant set depends on these: drop it when they change
        if attr in ("isolatedConstants", "chains"):
            object.__setattr__(self, "_cache", None)
        object.__setattr__(self, attr, value)

    def getGeneratingConstantSet(self, cmanager):
        """Return the constants that generate the segment: the isolated constants plus
        one constant per chain entry (the constant of its threshold value).
        """
        aux = self.isolatedConstants.copy()
        for chain, value, c in self.chains:
            aux.add(c)
        return aux

    def getConstantSet(self):
        """Return every constant of the segment. A chain entry (chain, value) stands
        for all the constants of that chain with a value greater than or equal to
        `value`. The result is cached until new constants are defined.
        """
        if self.cmanager is None:
            aux = self.isolatedConstants.copy()
            if len(self.chains) > 0:
                raise ValueError()
        else:
            if self._cache is None or self.cmanager.lastDefConstantOrChain != self._cache_lastDefConstantOrChain:  # fmt:skip
                aux = self.isolatedConstants.copy()
                for chain, value, c in self.chains:
                    aux |= self.cmanager.getCSof(chain, value)

                # mark expensive operation
                logWarn("*", end="", flush=True)
                # raise NotImplementedError()

                self._cache = aux.copy()
                self._cache_lastDefConstantOrChain = self.cmanager.lastDefConstantOrChain  # fmt:skip
            else:
                aux = self._cache.copy()

        return aux

    def isSizeOne(self):
        """True if the segment has exactly one generating constant."""
        return _lenUpTo2(self.isolatedConstants) + len(self.chains) == 1

    def copy(self):
        return UCSegment(self)

    def issubset(self, other):
        """True if every constant of this segment is in `other`: the isolated constants
        are a subset and, for each chain, `other` has the same chain with a value
        lower than or equal to this one.
        """
        assert isinstance(other, UCSegment)

        if other.cmanager is None and not self.cmanager is None:
            other.cmanager = self.cmanager

        if not self.isolatedConstants.issubset(other.isolatedConstants):
            return False

        # Each chain of this segment must also be in `other`
        if len(other.chains) == 0:
            return len(self.chains) == 0

        i = 0
        for chain, value, c in self.chains:
            ochain, ovalue, oc = other.chains[i]
            while ochain < chain:
                i += 1
                if i == len(other.chains):
                    return False
                ochain, ovalue, oc = other.chains[i]
            if chain == ochain:
                if value < ovalue:
                    return False
            else:
                return False

        return True

    def isdisjoint(self, other):
        """True if no constant of the term `other` is in this segment. A chain constant
        of the term is in the segment when the segment has that chain with a value
        lower than or equal to it.
        """
        assert isinstance(other, LCSegment)

        if other.cmanager is None and not self.cmanager is None:
            other.cmanager = self.cmanager

        if not self.isolatedConstants.isdisjoint(other.constants):
            return False

        loc = len(other.chains)
        if loc > 0:
            i = 0
            for chain, value, c in self.chains:
                if chain < loc and other.chains[chain][0] == chain:
                    i = chain

                ochain, ovalue, oc = other.chains[i]
                while ochain < chain:
                    i += 1
                    if i == loc:
                        return True
                    ochain, ovalue, oc = other.chains[i]
                if chain == ochain:
                    if value <= ovalue:
                        return False

        return True

    def __or__(self, other):
        assert isinstance(other, UCSegment)
        aux = UCSegment(self)
        aux |= other
        return aux

    def __ior__(self, other):
        """Union of upper segments (the upper segment of phi ▽ psi). For a chain present
        in both, the lower value is kept, since it covers more constants.
        """
        assert isinstance(other, UCSegment)

        self.isolatedConstants |= other.isolatedConstants

        if self.cmanager is None:
            self.cmanager = other.cmanager

        if len(other.chains) > 0:
            aux = []
            i = 0
            j = 0
            while i < len(other.chains) or j < len(self.chains):
                if i == len(other.chains):
                    aux.extend(self.chains[j:])
                    break

                if j == len(self.chains):
                    aux.extend(other.chains[i:])
                    break

                ochain, ovalue, oc = other.chains[i]
                chain, value, c = self.chains[j]

                if chain < ochain:
                    aux.append([chain, value, c])
                    j += 1
                elif ochain < chain:
                    aux.append([ochain, ovalue, oc])
                    i += 1
                else:
                    if value <= ovalue:
                        if value == ovalue and c != oc:
                            raise ValueError()
                        aux.append([chain, value, c])
                    else:
                        aux.append([ochain, ovalue, oc])
                    j += 1
                    i += 1

            self.chains = aux

        return self

    def __and__(self, other):
        """Return the constants of the CSegment `other` that are in this segment,
        expanding the chain entries.
        """
        assert isinstance(other, CSegment)
        aux = self.isolatedConstants & other.constants
        if len(self.chains) > 0:
            otherAsDict = other.getChainDictionary(self.cmanager)
            for chain, value, c in self.chains:
                if chain in otherAsDict:
                    ucsdict, pairs = otherAsDict[chain]
                    if value in ucsdict:
                        aux |= ucsdict[value]
                    else:
                        auxucs = None
                        for ovalue, ucs in pairs:
                            if value <= ovalue:
                                auxucs = ucs
                            else:
                                break
                        if auxucs is not None:
                            aux |= auxucs

        return aux

    def __iand__(self, other):
        assert isinstance(other, CSegment)
        self.isolatedConstants &= other.constants
        if len(self.chains) > 0:
            raise NotImplementedError()
        return self

    def __sub__(self, other):
        assert isinstance(other, LCSegment)
        aux = UCSegment(self)
        aux -= other
        return aux

    def __isub__(self, other):
        """Remove the constants of the term `other`. A chain entry is removed when
        `other` has the same chain with a value greater than or equal to it.
        """
        assert isinstance(other, LCSegment)
        self.isolatedConstants -= other.constants

        if len(other.chains) > 0:
            # this code runs only in the ucs substraction of by quotient
            aux = []
            i = 0
            for chain, value, c in self.chains:
                if i == len(other.chains):
                    aux.append([chain, value, c])
                else:
                    ochain, ovalue, oc = other.chains[i]
                    while ochain < chain:
                        i += 1
                        if i == len(other.chains):
                            aux.append([chain, value, c])
                            break
                        ochain, ovalue, oc = other.chains[i]
                    if chain == ochain:
                        if value > ovalue:
                            aux.append([chain, value, c])
                    elif ochain > chain:
                        aux.append([chain, value, c])

            self.chains = aux

        return self

    def __iter__(self):
        constants = self.getConstantSet()
        return iter(constants)

    def __contains__(self, c):
        constants = self.getConstantSet()
        return c in constants

    def __len__(self):
        constants = self.getConstantSet()
        return len(constants)

    def __hash__(self):
        if True:
            if isinstance(self.isolatedConstants, set):
                return hash((frozenset(self.isolatedConstants), str(self.chains)))
            else:
                return hash((self.isolatedConstants, str(self.chains)))
        else:
            # debug
            constants = self.getConstantSet()
            return hash(frozenset(constants))

    def __bool__(self):
        return bool(self.chains) or bool(self.isolatedConstants)

    def __eq__(self, other):
        assert isinstance(other, UCSegment)
        if True:
            return (self.isolatedConstants == other.isolatedConstants) and (self.chains == other.chains)  # fmt:skip
        else:
            constants = self.getConstantSet()
            oconstants = other.getConstantSet()
            return constants == oconstants


class ConstantManager_impl_wChains:
    """
    Hold information about the model's constants, where some can be chains.
    Establish mapping between indices and embedding constants

    Vars:
    definedWithName (Dict[str:int]) : map from names to internal indices
                                      used by the engine {name -> index}
    embeddingConstants          (amlset)        : set with indices created/used
    constOfChains   (Dict[int:Dict[float:int]]): mapping
                                      {chain index -> {chain value -> constant index}}
    valuesOfConstInChains (Dict[int:Tuple(int, float)]) : mapping
                                     {constant index -> (chain index, chain value)}
    """

    def __init__(self):
        self.lastDefConstantOrChain = -1
        self.definedWithName = {}
        self.reversedNameDict = {}
        self.embeddingConstants = amlset()
        self.constOfChains = {}
        self.valuesOfConstInChains = {}
        self.static = True

    def __eq__(self, other):
        if other is None:
            return False
        if not (self.lastDefConstantOrChain == other.lastDefConstantOrChain):
            return False
        if not (self.definedWithName == other.definedWithName):
            return False
        if not (self.embeddingConstants == other.embeddingConstants):
            return False
        if not (self.constOfChains == other.constOfChains):
            return False
        if not (self.valuesOfConstInChains == other.valuesOfConstInChains):
            return False
        return True

    def __repr__(self):
        return f"{self.lastDefConstantOrChain}, {self.definedWithName}, {self.embeddingConstants}, {self.constOfChains}, {self.valuesOfConstInChains}"

    def setNewChainIndex(self):
        """
        Create a new chain".
        Return the index of the new chain.
        """

        self.lastDefConstantOrChain += 1
        self.constOfChains[self.lastDefConstantOrChain] = {}
        return self.lastDefConstantOrChain

    def setNewConstantIndex(self):
        """
        Create a new constant".
        Return the index of the new constant.
        """

        self.lastDefConstantOrChain += 1
        self.embeddingConstants.add(self.lastDefConstantOrChain)
        return self.lastDefConstantOrChain

    def setNewConstantIndexWithName(self, name):
        """
        Create a new constant and store its name in 'definedWithName".
        Return the index of the new constant.
        """

        c = self.setNewConstantIndex()
        self.definedWithName[name] = c
        self.reversedNameDict[c] = name
        return c

    def setNewChainIndexWithName(self, name):
        """
        Create a new chain and store its name in 'definedWithName".
        Return the index of the new chain.
        """

        c = self.setNewChainIndex()
        self.definedWithName[name] = c
        self.reversedNameDict[c] = name
        return c

    def setNewConstantInAChainIndex(self, chain, value):
        """
        Create a new constant in 'chain' with 'value'.
        Update constOfChains and valuesOfConstInChains.
        Return the index of the new constant.
        """

        self.lastDefConstantOrChain += 1
        self.embeddingConstants.add(self.lastDefConstantOrChain)
        self.valuesOfConstInChains[self.lastDefConstantOrChain] = [chain, value]
        self.constOfChains[chain][value] = self.lastDefConstantOrChain
        return self.lastDefConstantOrChain

    def isInChain(self, cindx):
        """True if the constant cindx belongs to a chain."""
        return cindx in self.valuesOfConstInChains

    def getCSof(self, chain, value):
        """
        Given a 'chain' and a 'value' return the indices of all constants
        in the same chain whose value is greater or equal than 'value'.
        """

        aux = [idx for val, idx in self.constOfChains[chain].items() if val >= value]
        return amlset(aux)

    def getUCSof(self, cindx):
        """
        Return a new UCSegment representing the constant with index 'cindx',
        with its associated chain and value.
        """

        chain, value = self.valuesOfConstInChains[cindx]
        return UCSegment((self, chain, value, cindx))

    def getConstantInChain(self, chain, value):
        """
        Return the index of the constant associated to 'chain' and 'value'.
        """

        return self.constOfChains[chain][value]

    def getOrSetConstantIndexFromChainAndValue(self, chain, value):
        """
        Return the index of the constant associated to 'chain' and 'value'.
        If it does not exist, create a new constant and return its index.
        """

        ret = self.constOfChains[chain].get(value, -1)
        if ret == -1:
            return self.setNewConstantInAChainIndex(chain, value)
        else:
            return ret

    def getConstantSet(self):
        """Return the indices of all created constants as a CSegment."""
        return CSegment(self.embeddingConstants)

    def indexOfName(self, name):
        """
        Return the index of the constant or chain named 'name', or None if no
        constant or chain has that name. Same as definedWithName.get(name), in
        constant time.
        """
        return self.definedWithName.get(name)

    def getReversedNameDictionary(self):
        """Return a map from constant indices to constant names."""
        return self.reversedNameDict

    def updateConstantsTo(self, atomization, unionModel, storedPositives, verbose=True):
        """
        Remove unused constants from the ConstantManager.
        Removes constants not present in 'atomization',
        'unionModel', or in 'storedPositives'.
        """

        logInfo("Removing unused constants in ConstantManager")

        standing = CSegment()

        for at in atomization:
            standing |= CSegment(at.ucs.getGeneratingConstantSet(self))

        for at in unionModel:
            standing |= CSegment(at.ucs.getGeneratingConstantSet(self))

        for duple in storedPositives:
            standing |= duple.L
            standing |= duple.R

        toDelete = self.embeddingConstants - standing.constants
        self.static = False

        logInfo(f"- Standing: {len(standing)}")
        logInfo(f"- Deleting: {len(toDelete)}")

        if bool(toDelete):
            for ch, value in self.constOfChains.items():
                newdict = {}
                for val, cidx in value.items():
                    if cidx not in toDelete:
                        newdict[val] = cidx
                self.constOfChains[ch] = newdict

            for c in toDelete:
                if c in self.valuesOfConstInChains:
                    del self.valuesOfConstInChains[c]

            self.embeddingConstants &= standing.constants


# -----------------------------------------------------------------------------

if USE_CHAINS:
    CSegment = CSegment_impl_wChains
    if not USE_FAST_UCSEGMENT:
        UCSegment = UCSegment_impl_wChains
    else:
        from .aml_fast.amlFastUCSegment import UCSegment_impl_wChains_fast

        UCSegment = UCSegment_impl_wChains_fast
    if not USE_FAST_LCSEGMENT:
        LCSegment = LCSegment_impl_wChains
    else:
        from .aml_fast.amlFastLCSegment import LCSegment_impl_wChains_fast

        LCSegment = LCSegment_impl_wChains_fast

    if not USE_FAST_CMANAGER:
        ConstantManager = ConstantManager_impl_wChains
    else:
        from .aml_fast.amlFastCmanager import ConstantManager_impl_wChains_fast

        ConstantManager = ConstantManager_impl_wChains_fast
    LCS = lambda x, y: LCSegment(x, y)
else:
    UCSegment = amlset
    LCSegment = amlset
    CSegment = amlset
    if not USE_FAST_CMANAGER:
        ConstantManager = ConstantManager_impl
    else:
        from .aml_fast.amlFastCmanager import ConstantManager_impl_fast

        ConstantManager = ConstantManager_impl_fast
    LCS = lambda x, y: LCSegment(x)


# -----------------------------------------------------------------------------


def atomizationCopy(atomSet):
    """Deep copy of an atomization"""
    ret = []
    for at in atomSet:
        ret.append(at.copy())
    return ret


def interpretTerm(term, reversedNameDictionary):
    """Return the constants of a term as names; constants without a name are shown
    as "<index>!".
    """
    ret = []
    for indx in term:
        if indx in reversedNameDictionary:
            ret.append(reversedNameDictionary[indx])
        else:
            ret.append(f"{indx}!")
    return ret


def lowerOrEqual(left, right, atomization):
    """
    Return True if the term 'left' is contained in the term 'right'.
    If the lower atomic segment of a term A is a subset
    of the lower atomic segment of another term B, then the term A
    is contained in B.
    If A has some atom that B lacks, then A is not contained in B.
    """

    for at in atomization:
        if not at.ucs.isdisjoint(left):
            if at.ucs.isdisjoint(right):
                return False
    return True


def separateDiscriminant(leftTerm, rightTerm, atomization, delay=True):
    """Split an atomization for the duple leftTerm <= rightTerm.

    Returns (discriminant, nonDiscriminant, lasRightTerm):
    discriminant: atoms under leftTerm but not under rightTerm,
        La(L) - La(R) (paper, Eq. 6). The duple holds iff it is empty.
    nonDiscriminant: all other atoms.
    lasRightTerm: atoms under rightTerm, La(R) (paper, Eq. 5).
    With delay, La(R) is only computed when the discriminant is not empty.
    """
    discriminant = []
    nonDiscriminant = []
    lasRightTerm = []
    # to avoid computing unnecesary isDisjoint operations
    lasR_delayed = []

    for at in atomization:
        if not at.ucs.isdisjoint(leftTerm):
            if at.ucs.isdisjoint(rightTerm):
                discriminant.append(at)
            else:
                nonDiscriminant.append(at)
                lasRightTerm.append(at)
        else:
            nonDiscriminant.append(at)
            if (not delay) or bool(discriminant):
                if not at.ucs.isdisjoint(rightTerm):
                    lasRightTerm.append(at)
            else:
                lasR_delayed.append(at)

    if bool(discriminant) and bool(lasR_delayed):
        for at in lasR_delayed:
            if not at.ucs.isdisjoint(rightTerm):
                lasRightTerm.append(at)

    return discriminant, nonDiscriminant, lasRightTerm


def atomsNotIn(atomization, term):
    """
    Return the atoms in 'atomization' that do not form part of
    the lower atomic segment of 'term'.
    """

    ret = []
    for at in atomization:
        if at.ucs.isdisjoint(term):
            ret.append(at)
    return ret


def atomsIn(atomization, term):
    """
    Return the atoms in 'atomization' that form part of
    the lower atomic segment of 'term'.
    """

    ret = []
    for at in atomization:
        if not at.ucs.isdisjoint(term):
            ret.append(at)
    return ret


def fullCrossingProduct(setL, setR, epoch):
    """
    Product operation for full crossing
    """

    ret = []
    for atL in setL:
        for atR in setR:
            nAt = atL.atomUnion(atR, epoch)
            ret.append(nAt)

    return ret




def fullCross(discriminant, nonDiscriminant, lasRightTerm, atomization, constants, epoch, binary):  # fmt:skip
    """
    Performs full crossing of a Duple (leftTerm, rightTerm) over atomization.
    It removes repeted and redundant atoms during training.
    Takes as input the result from separateDiscriminant
        (discriminant, nonDiscriminant, lasRightTerm)
            = separateDiscriminant(leftTerm, rightTerm, atomization)

    Vars:
    binary (bool) : optimization when leftTerm only has one constant and is
                    common for all duples
    """

    assert isinstance(constants, CSegment)
    if not bool(discriminant):
        return atomization

    ret = nonDiscriminant.copy()

    if binary:
        auxR = [at for at in lasRightTerm if at.isSizeOne()]
    else:
        auxR = lasRightTerm

    removed_repeated = 0
    removed_redundant = 0
    logInfo("Calculating full crossing")
    for idx, atL in enumerate(discriminant):
        for atR in auxR:
            nAt = atL.atomUnion(atR, epoch)
            ret.append(nAt)

        if len(ret) >= 1000000:
            ret_size = len(ret)
            ret = removeRepeatedAtoms(ret, verbose=False)
            removed_repeated += ret_size - len(ret)
            ret_size = len(ret)
            ret = removeRedundantAtoms(ret, constants, False, verbose=False)
            removed_redundant += ret_size - len(ret)
            logInfo(f"{idx} / {len(discriminant)} ", end="", flush=True)

    ret_size = len(ret)
    ret = removeRepeatedAtoms(ret, verbose=False)
    removed_repeated += ret_size - len(ret)
    ret_size = len(ret)
    ret = removeRedundantAtoms(ret, constants, True, verbose=False)  # mark as checked
    removed_redundant += ret_size - len(ret)
    logInfo(
        f"From {len(ret) + removed_repeated + removed_redundant}"
        f" to {len(ret) + removed_redundant} (repetition)"
    )
    logInfo(f"From {len(ret) + removed_redundant} to {len(ret)} (redundancy)")

    return ret


def sparseCross(tr, disc, noDisc, lasR, atomSet, model, enforceSixthAxiom=False):
    """Sparse Crossing of a duple (paper, Appendix D.2): like fullCross, but each
    atom of the discriminant is crossed only with the subset of La(R) needed to
    keep its trace unchanged (see Tracer.sparseCrossingProduct). Takes the
    output of separateDiscriminant.
    """
    if not bool(disc):
        return atomSet

    ret = noDisc.copy()
    ret.extend(tr.sparseCrossingProduct(disc, lasR, atomSet, model.epoch, enforceSixthAxiom))
    return ret


def removeRepeatedAtoms(atomization, verbose=True):
    """
    Remove repeated atoms with the same upper constant segment.
    From a pair o repeated atoms, it preserves the one with the most recent generation.
    """

    hashDict = {}
    ret = []
    for at in atomization:
        key = at.__hash__()
        if key in hashDict:
            found = False
            for at2 in hashDict[key]:
                if at.ucs == at2.ucs:  # hashes can collide
                    at2.epoch = min(at2.epoch, at.epoch)
                    at2.gen = max(at2.gen, at.gen)
                    found = True
                    break
            if not found:
                hashDict[key].add(at)
                ret.append(at)
        else:
            hashDict[key] = set([at])
            ret.append(at)

    if verbose:
        logInfo(f"From {len(atomization)} to {len(ret)}")
    return ret


def _removeRedundantAtoms_innermost(las, constants, atFromId, atms, thisAset):
    """Return the atoms of thisAset that are not redundant with the atoms already
    collected in atms (smaller atoms). For each atom, it finds the collected
    atoms whose upper segment is inside its own, and the atom is redundant
    when their union covers its upper segment.
    """
    assert isinstance(constants, CSegment)
    ret = []
    for at in thisAset:
        survives = True

        if not at.redundancyChecked:
            aux = atms.copy()
            compUcs = constants - at.ucs
            for c in compUcs:
                if c in las:
                    aux -= las[c]
                    if not bool(aux):
                        break

            if bool(aux):
                ucs = CSegment(at.ucs)
                for atId in aux:
                    ucs -= atFromId[str(atId)].ucs
                    if not bool(ucs):
                        survives = False
                        break

        if survives:
            ret.append(at)

    return ret


def _removeRedundantAtoms_inner(thisAset, prevAset, las, constants, atFromId, atms, markAsChecked):  # fmt:skip
    """Filter the redundant atoms of one size group (thisAset) and register the
    survivors, with their lower atomic segments, for the next, larger groups.
    """
    assert isinstance(constants, CSegment)
    if len(prevAset) == 0:
        ret = thisAset.copy()
    else:
        ret = _removeRedundantAtoms_innermost(las, constants, atFromId, atms, thisAset)

    for at in ret:
        if markAsChecked:
            at.redundancyChecked = True
        atms.add(at.ID)
        atFromId[str(at.ID)] = at
        for c in at.ucs:
            if not c in las:
                las[c] = amlset([])
            las[c].add(at.ID)
    return ret


def removeRedundantAtoms(atomization, constants, markAsChecked, verbose=True):
    """
    Return a new atomization containing the non redundant atoms in 'atomization'.
    An atom is redundant with respecto to an atomization if
    it can be formed as the union of other atoms in the atomization.
    """

    assert isinstance(constants, CSegment)
    if len(atomization) == 0:
        return []

    atomization.sort(key=lambda at: len(at.ucs))
    currentLength = len(atomization[0].ucs)

    las = {}
    atFromId = {}
    atms = amlset([])

    ret = []
    thisAset = []
    prevAset = []
    for at in atomization:
        length = len(at.ucs)
        if length > currentLength:
            currentLength = length
            ret.extend(
                _removeRedundantAtoms_inner(
                    thisAset, prevAset, las, constants, atFromId, atms, markAsChecked
                )
            )
            prevAset.extend(thisAset)
            thisAset = [at]
        else:
            thisAset.append(at)

    ret.extend(
        _removeRedundantAtoms_inner(thisAset, prevAset, las, constants, atFromId, atms, markAsChecked)  # fmt:skip
    )

    if verbose:
        logInfo(f"From {len(atomization)} to {len(ret)}")
    return ret


def separateCurrentGeneration(atoms, currentGen):
    """Split atoms into (atoms of generation currentGen, the rest)."""
    thisGen = []
    prevGen = []
    for at in atoms:
        if at.gen == currentGen:
            thisGen.append(at)
        else:
            prevGen.append(at)
    return thisGen, prevGen


def removeRedundantAtomsSegregatingCurrentGeneration(
    atoms, constants, gen, verbose=True
):
    """Remove redundant atoms separately among the atoms of generation `gen` and
    among the rest, so new atoms are not removed for being redundant with old
    ones (and vice versa).
    """
    assert isinstance(constants, CSegment)
    thisGen, prevGen = separateCurrentGeneration(atoms, gen)
    ret = removeRedundantAtoms(prevGen, constants, True, verbose)
    ret.extend(removeRedundantAtoms(thisGen, constants, True, verbose))
    return ret


def printAtomSetWithNames(prefix, atoms, cmanager, sortFirst=True, generation=-1):
    """Print the atoms (optionally only those of one generation), sorted by size
    and number of crossings, with constant names.
    """
    if sortFirst:
        atoms.sort(key=lambda at: at.G)
        atoms.sort(key=lambda at: len(at.ucs))

    reversedNameDictionary = cmanager.getReversedNameDictionary()
    print(prefix, "Atom Set ")
    for at in atoms:
        if generation == -1 or at.gen == generation:
            at.printAtomWithPrefixAndNames(prefix + "...", reversedNameDictionary)
    print("")

@runCompiled()
def calculateLowerAtomicSegment(atoms, constantSet, asPositionTrueAsObjectFalse):
    """Return the lower atomic segment La(c) of every constant c in constantSet, as
    a dict {c: atoms ϕ with ϕ < c}. The atoms are given by their position in
    `atoms` when asPositionTrueAsObjectFalse is True, or as Atom objects
    otherwise. The La of a term is the union of the La of its constants
    (paper, Eq. 3).
    """
    # assert asPositionTrueAsObjectFalse == True, "LAS must use positions"
    las = {}
    n = len(atoms)
    for x, at in enumerate(atoms):
        print(f"\rProgress: {x}/{n} ({(x/n)*100:.1f}%)", end='', flush=True)
        for indx in at.ucs & constantSet:
            if indx not in las:
                if asPositionTrueAsObjectFalse:
                    las[indx] = amlset()
                else:
                    las[indx] = set()
            if asPositionTrueAsObjectFalse:
                las[indx].add(x)
            else:
                las[indx].add(at)
    print("\rDone!                             ")

    return las


def printGSpectrum(atomSet, resFile=None):
    """Print how many atoms there are for each number of crossings G."""
    atList = []
    for at in atomSet:
        atList.append([at.G, at])
    atList.sort(key=lambda x: x[0])

    totalAtoms = len(atomSet)
    atms = 0
    G = 0
    print("G spectrum:")
    while atms < totalAtoms:
        atAtG = []
        for i, x in enumerate(atList):
            if x[0] == G:
                atAtG.append(x[1])
            else:
                atList = atList[i:]
                break

        if len(atAtG) > 0:
            aux = ["  G", G, "atoms", len(atAtG)]
            print(*aux)
            if resFile is not None:
                resFile.write("<GSPEC>" + str(aux) + "\n")
        atms += len(atAtG)
        G += 1


def printLSpectrum(atomSet, resFile=None):
    """Print how many atoms there are for each upper segment size."""
    def EUCS_len(ucs):  # effective UCS
        """Size of an upper segment, counting each chain entry once."""
        if hasattr(ucs, "getGeneratingConstantSet"):
            return len(ucs.getGeneratingConstantSet(None))
        else:
            return len(ucs)

    atList = []
    for at in atomSet:
        atList.append([EUCS_len(at.ucs), at])
    atList.sort(key=lambda x: x[0])

    totalAtoms = len(atomSet)
    atms = 0
    L = 1
    print("L spectrum:")
    while atms < totalAtoms:
        atAtL = []
        for i, x in enumerate(atList):
            if x[0] == L:
                atAtL.append(x[1])
            else:
                atList = atList[i:]
                break
        if len(atAtL) > 0:
            aux = ["  L", L, "atoms", len(atAtL)]
            print(*aux)
            if resFile is not None:
                resFile.write("<LSPEC>" + str(aux) + "\n")
        atms += len(atAtL)
        L += 1


def printGENSpectrum(atomSet, resFile=None):
    """Print how many atoms there are for each generation."""
    atList = []
    for at in atomSet:
        atList.append([at.gen, at])
    atList.sort(key=lambda x: x[0])

    totalAtoms = len(atomSet)
    atms = 0
    GEN = 0
    print("GEN spectrum:")
    while atms < totalAtoms:
        atAtGEN = []
        for i, x in enumerate(atList):
            if x[0] == GEN:
                atAtGEN.append(x[1])
            else:
                atList = atList[i:]
                break

        if len(atAtGEN) > 0:
            aux = ["  GEN", GEN, "atoms", len(atAtGEN)]
            # print(*aux)
            print("  GEN " + str(GEN) + " atoms " + str(len(atAtGEN)) + "   ", end="")
            if resFile is not None:
                resFile.write("<LSPEC>" + str(aux) + "\n")
        atms += len(atAtGEN)
        GEN += 1
    print()


def printCSpectrum(atomSet, cmanager, resFile=None):
    """Print the size of the lower atomic segment of each constant."""
    print("C Spectrum")
    constants = cmanager.getConstantSet()
    reversedNameDictionary = cmanager.getReversedNameDictionary()
    las = calculateLowerAtomicSegment(atomSet, constants, True)
    for c in constants:
        if c in las:
            lenc = len(las[c])
        else:
            lenc = 0
        if c in reversedNameDictionary:
            print("  C", reversedNameDictionary[c], "atoms", lenc)
        else:
            print("  C", c, "atoms", lenc)


# -----------------------------------------------------------------------------




class WrappedTerm:
    """A term together with data computed for it during a batch: its trace in the
    master, its free trace (its trace in the dual) and, when kept in a Holder,
    its index and the indexes of its subset and superset terms.
    """
    def __init__(self, term):
        self.term = term
        self.trace = None
        self.freeTrace = None
        self.cpointer = 0  # c extensions helper field
        # for holder ----------
        self.indx = -1 
        self.subsets = None 
        self.supersets = None 
        self.index_ind = -1

    def clean(self):
        """Forget the per-batch data (traces); keep the term and the Holder links."""
         # do not clean term, subsets, supersets, indx, disjointAtoms, highestAtIDComparedAgainst
        self.trace = None
        self.freeTrace = None
        self.cpointer = 0
        self.index_ind = -1

class SetFinder:
    """Binary decision tree that finds terms with the same constants.

    Each internal node splits on one constant (terms that contain it go to A,
    the rest to B); each leaf holds one wrapped term. Used to store each
    distinct term only once. find has a C version (config.compiledFunc.SetFinder_find)
    that builds the same tree in C; a tree must be built by one version only.
    """
    def __init__(self, ref=None):
        self.A = None
        self.B = None
        self.c = None
        self.refwt = ref
        self.version = None  # "Python" or "C", set by the first find
        self.cfinder = None  # C version: the tree
        self.wrappedTerms = []  # C version: the stored terms, by index

    def __del__(self):
        if self.cfinder is not None:
            SetFinder_delete(self)

    def useVersion(self, version):
        """Record which version builds the tree; the two cannot be mixed."""
        if self.version is None:
            self.version = version
        elif self.version != version:
            raise RuntimeError(
                f"This SetFinder was built by the {self.version} version of find and cannot be "
                f"continued by the {version} version: do not change "
                "config.compiledFunc.SetFinder_find while a SetFinder is in use"
            )

    @runCompiled(name="SetFinder_find")
    def find(self, termOrWt):
        """Return (wrapped term, found). If an equal term is already stored, return it
        with found=True; otherwise store the new term and return it with
        found=False.
        """
        self.useVersion("Python")
        return self._find(termOrWt)

    def _find(self, termOrWt):
        assert isinstance(termOrWt, LCSegment) or isinstance(termOrWt, WrappedTerm)
        if isinstance(termOrWt, WrappedTerm):
            term = termOrWt.term
            wt = termOrWt
        else:
            term = termOrWt
            wt = None
        if self.c is not None:
            # Pass the wrapped term down, so a new term is stored with the caller's wrapper
            if self.c in term:
                return self.A._find(termOrWt)
            else:
                return self.B._find(termOrWt)
        elif self.refwt is None:
            self.refwt = WrappedTerm(term) if wt is None else wt
            return self.refwt, False
        else:
            if wt is self.refwt:
                return self.refwt, True
            dif = self.refwt.term - term
            if dif:
                ldif = list(dif)
                self.c = ldif[0]
                self.A = SetFinder(self.refwt)
                self.B = SetFinder(WrappedTerm(term)) if wt is None else SetFinder(wt) 
                self.refwt = None
                return self.B.refwt, False

            dif = term - self.refwt.term
            if dif:
                ldif = list(dif)
                self.c = ldif[0]
                self.A = SetFinder(WrappedTerm(term)) if wt is None else SetFinder(wt) 
                self.B = SetFinder(self.refwt)
                self.refwt = None
                return self.A.refwt, False
            else:
                return self.refwt, True

    def count(self):
        """Number of distinct terms stored."""
        if self.refwt:
            return 1
        if self.A:
            return self.A.count() + self.B.count()
        return 0

class Holder:
    """Keeps the distinct terms of the dataset across batches, each one with the
    indexes of the stored terms that are its subsets and supersets. With
    compareTerms False, only the terms passed in forceCompareWith are compared.
    """
    def __init__(self, compareTerms=True):
        self.elements = []
        self.sf = SetFinder(None)
        self.compareTerms = compareTerms

    def add(self, termOrWt, forceCompareWith=[]):
        """Add a term (or wrapped term) unless an equal one is stored, and return the
        stored wrapped term. New terms get their subset and superset links.
        """
        wt, found = self.sf.find(termOrWt)
        if not found:
            wt.indx = len(self.elements)
            wt.subsets = amlset()
            wt.supersets = amlset()
            if self.compareTerms:
                compare = self.elements
            else:
                compare = forceCompareWith
            for wti in compare:
                if wti.term.issubset(wt.term):
                    wt.subsets.add(wti.indx)
                    wti.supersets.add(wt.indx)
                if wt.term.issubset(wti.term):
                    wti.subsets.add(wt.indx)
                    wt.supersets.add(wti.indx)

            self.elements.append(wt)
            # leave this one even if self.compareTerms is False
            wt.subsets.add(wt.indx)
            wt.supersets.add(wt.indx)
            
        return wt

class termSpace:
    """The distinct terms (as WrappedTerm) of the duples of the current batch,
    with their traces and free traces.
    """
    def __init__(self):
        self.elements = []
        self.sf = SetFinder(None)

    def add(self, term):
        """Add a term unless an equal one is stored; return the stored WrappedTerm."""
        wt, found = self.sf.find(term)
        if not found:
            self.elements.append(wt)
        return wt

    @runCompiled()
    def traceAll(self, tr, atoms, verbose=True):
        """Compute the trace of every term in the master `atoms` (paper, Algorithm 3):
        the intersection of the traces of the atoms in its lower atomic segment.
        """
        logInfo("Calculating traces")
        for wt in self.elements:
            wt.trace = tr.getTraceOfTerm(wt.term, atoms)

    @runCompiled()
    def freeTraceAll(self, tr, verbose=True, onlyAtomIndicators=False):
        """Compute the free trace of every term: its trace in the freest model, which
        equals La([t]) in the dual (paper, Theorem 34). Used to build the dual and
        check consistency.
        """
        logInfo("Calculating free traces")
        for wt in self.elements:
            wt.freeTrace = tr.getFreeTraceOfTerm(wt.term)

    def freeTraceAllFromHolder(self, holder, tr, verbose=True):
        """Like freeTraceAll, but adds the dual atoms coming from the terms kept in
        the Holder.
        """
        self.freeTraceAll(tr, verbose, onlyAtomIndicators=True)
        for i, wt in enumerate(self.elements):
            #wt.freeTrace = tr.getFreeTraceOfTermFromHolder(holder, wt.term)
            wt.freeTrace |= tr.getFreeTraceOfTermFromHolder(holder, wt.term)

    @runCompiled()
    def freeTraceAll_B(self, tr):
        """Variant of freeTraceAll that computes the part of the free traces coming
        from pinning terms through the lower atomic segments of the constants: the
        dual atom of the pinning term of psi is in La([t]) when t has no constant
        of Uc(psi) (paper, Appendix D.9, step 6).
        """
        logInfo("Calculating free traces B")

        atomIndicators = tr.atomIndicators
        tr.atomIndicators = []
        self.freeTraceAll(tr)
        tr.atomIndicators = atomIndicators

        constLowAtomicSegment = {}
        assert (UCSegment != UCSegment_impl_wChains_fast)
        if UCSegment == UCSegment_impl_wChains:
            constToLCS = {}
            for i in range(len(tr.atomIndicators)):
                atucs = tr.atomIndicators[i].ucs
                if atucs.cmanager is None:
                    ucs = atucs.isolatedConstants
                    if len(atucs.chains) > 0:
                        raise ValueError()
                else:
                    ucs = amlset()
                    ucs |= atucs.isolatedConstants
                    for chain, value, c in atucs.chains:
                        if c not in constToLCS:
                            constToLCS[c] = atucs.cmanager.getCSof(chain, value)
                        ucs |= constToLCS[c]

                for c in ucs:
                    if c in constLowAtomicSegment:
                        constLowAtomicSegment[c].add(i)
                    else:
                        constLowAtomicSegment[c] = amlset([i])
        else:
            for i in range(len(tr.atomIndicators)):
                for c in tr.atomIndicators[i].ucs:
                    if c in constLowAtomicSegment:
                        constLowAtomicSegment[c].add(i)
                    else:
                        constLowAtomicSegment[c] = amlset([i])

        shift = len(tr.indicators)
        allAtIndicators = amlset([i for i in range(len(tr.atomIndicators))])
        for wt in self.elements:
            term = wt.term
            atinds = amlset()
            for c in term:
                if c in constLowAtomicSegment:
                    atinds |= constLowAtomicSegment[c]
            atinds = allAtIndicators - atinds
            wt.freeTrace = list(wt.freeTrace)
            for i in atinds:
                wt.freeTrace.append(i + shift)
            wt.freeTrace = amlset(wt.freeTrace)

    @runCompiled()
    def updateTraces(self, tr, newAtoms):
        """Update the traces of the terms after newAtoms are added to the master: a
        term under a new atom intersects its trace with the trace of that atom.
        """
        for wt in self.elements:
            for at in newAtoms:
                if not at.ucs.isdisjoint(wt.term):
                    wt.trace &= tr.getTraceOfAtom(at)

    def returnFreeTraces(self, tr):
        """Release the free traces of the terms."""
        for wt in self.elements:
            wt.freeTrace = None
            wt.freeTrace_ba = None

    @runCompiled()
    def calculateLowerAtomicSegments(self, atoms, lasOfConstants=None):
        """Compute wt.las, the lower atomic segment of every term, as positions in
        `atoms`. With lasOfConstants it is built as the union of the La of its
        constants (paper, Eq. 3).
        """
        logInfo("Calculating lower atomic segments of terms")
        n = len(self.elements)
        if lasOfConstants is None:
            for j, wt in enumerate(self.elements):
                print(f"\rProgress: {j}/{n} ({(j/n)*100:.1f}%)", end='', flush=True)
                wt.las = amlset([i for i, at in enumerate(atoms) if not at.ucs.isdisjoint(wt.term)])
        else:
            for j, wt in enumerate(self.elements):
                print(f"\rProgress: {j}/{n} ({(j/n)*100:.1f}%)", end='', flush=True)
                wt.las = amlset()
                for c in wt.term:
                    if c in lasOfConstants:
                        wt.las |= lasOfConstants[c]


# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------


class TraceHelper:
    """Lookup tables that speed up Sparse Crossing and trace-invariant
    simplification.

    For each atom i of the dual, tD[i] holds the IDs of the master atoms whose
    trace does not contain i (the tD(i) of paper Algorithms 7 and 8). maxTrace
    is the set of all atoms of the dual.
    """
    def __init__(self, constants, numIndicators):
        self.maxTrace = amlset([i for i in range(numIndicators)])
        self.tD = [None] * len(self.maxTrace)
        self.las = {}
        self.atomIDs = amlset()
        self.constants = constants
        self.fastTable = None
        self.fastTableIDs = None
        self.lasMaxID = -1

        for i in self.maxTrace:
            self.tD[i] = amlset([])
        for c in constants:
            self.las[c] = amlset([])

    def atomFromId(self, ID):
        """Return the atom with the given ID (binary search in fastTable)."""
        left = 0
        right = len(self.fastTableIDs) - 1
        while left <= right:
            mid = (left + right) // 2
            ftID = self.fastTableIDs[mid]
            if ftID == ID:
                return self.fastTable[mid]
            elif ftID < ID:
                left = mid + 1
            else:
                right = mid - 1

        raise KeyError(f"ID {ID} not found")
        
    def IDstoIndexes(self, inputBitarray):
        """Convert a set of sorted atom IDs into positions in fastTable."""
        result = amlset()
        n = len(self.fastTableIDs) - 1
        prev_mid = 0
        for ID in inputBitarray:
            l = prev_mid
            r = n
            found = False
            while l <= r:
                mid = (l + r) // 2
                ftID = self.fastTableIDs[mid]
                if ftID == ID:
                    # if self.fastTable[mid].ID != ID:
                    #    raise ValueError
                    result.add(mid)
                    prev_mid = mid + 1  # Move left bound forward for next search
                    found = True
                    break
                elif ftID < ID:
                    l = mid + 1
                else:
                    r = mid - 1
            if not found:
                raise KeyError(f"ID {ID} not found")
        return result

    def update(self, atoms, tracer, complete):
        """Register `atoms` (sorted by ID) as the current atoms and add the new ones to
        the tD tables. With complete True, atoms not in `atoms` are forgotten.
        Returns the IDs of `atoms`.
        """
        atoms.sort(key=lambda at: at.ID)
        self.fastTable = atoms.copy()
        self.fastTableIDs = [at.ID for at in atoms]
        ids = amlset(self.fastTableIDs)

        newatoms = ids - self.atomIDs

        if complete:
            self.atomIDs = ids
        else:
            self.atomIDs |= ids

        laset = len(atoms)
        for at in atoms:
            ID = at.ID
            if ID in newatoms:
                for i in tracer.getCotraceOfAtom(at, self.maxTrace):
                    self.tD[i].add(ID)

        return ids


class Tracer:
    """The dual of a batch and the trace function built on it (paper, Appendix
    D.3-D.5).

    The atoms of the dual are called indicators. They are numbered in two
    groups:
    - self.indicators: indicator sets, terms built from the right-hand sides of
      the negative duples (paper, Appendix D.9, Algorithm 4).
    - self.atomIndicators: atoms of the union model; each one stands for the
      dual atom of its pinning term (paper, Appendix D.8). Their indexes come
      after those of self.indicators.
    A trace is a set of indicator indexes. self.period changes whenever the
    dual changes, so traces cached in the atoms can be invalidated.
    """
    def __init__(self, period, cmanager):
        self.indicators = []
        self.atomIndicators = []
        self.discardedIndicators = amlset()
        self.period = period
        self.storeTraces = True
        self.checkStoreTraces = False
        self.warnOnTraceViolation = True
        self.warningSent = False
        self.cmanager = cmanager
        self.traceHelper = None

        self.constToFreeTraces = {}
        self.constToStoredTraces = {}
        self.constToSurrogate = {}
        self.recalculateConstantTraces = False
        # for holder:
        self.indicatorsAsHolderIndexes = None

    def LCS(self, param):
        """Build a term (LCSegment) from a list of constants."""
        if USE_CHAINS:
            return LCSegment(param, self.cmanager)
        else:
            return LCSegment(param)

    def numIndicators(self):
        """Number of atoms of the dual."""
        return len(self.indicators) + len(self.atomIndicators)

    @runCompiled()
    def considerPositiveDuples(self, pduples):
        """Close the indicator sets under the positive duples (paper, Algorithm 4):
        while R is a subset of an indicator set, add the constants of L to it.
        """
        logInfo("Extending the indicators with the positive duples...")
        for i in range(len(self.indicators)):
            self.indicators[i] = self.indicators[i].copy()

        for i in range(len(self.indicators)):
            modified = True
            while modified:
                modified = False
                for pDuple in pduples:
                    if pDuple.R.issubset(self.indicators[i]):
                        sizeBefore = len(self.indicators[i])
                        self.indicators[i] |= pDuple.L
                        sizeAfter = len(self.indicators[i])
                        modified = modified or (sizeAfter > sizeBefore)

        self.period += 1

    def ensureIndicatorsAreUnique(self):
        """Remove repeated indicator sets."""
        logInfo(f"Number of indicators {self.numIndicators()}")
        if LCSegment == set:
            self.indicators = {frozenset(s) for s in self.indicators}
            self.indicators = [amlset(s) for s in self.indicators]
        else:
            self.indicators = list(frozenset(self.indicators))
        self.period += 1
        logInfo(f"Number of unique indicators {self.numIndicators()}")

    def createIndicators(self, pduples, nduples):
        """Build the indicator sets of the dual from a batch: one per right-hand side
        of a negative duple, closed under the positive duples, without repetitions
        (paper, Appendix D.9, steps 1-4).
        """
        self.indicators = [duple.R for duple in nduples] # no copy required
        self.period += 1
        self.ensureIndicatorsAreUnique()
        self.considerPositiveDuples(pduples)
        self.ensureIndicatorsAreUnique()

    def createAtomIndicators(self, atoms, cmanager=None, usePinningTerm=False):
        """Add the atoms of the union model to the dual, one dual atom per atom (its
        pinning term). With usePinningTerm, the pinning terms are added as
        indicator sets instead.
        """
        for at in atoms:
            if usePinningTerm:
                # TODO: reuse CS for better performance
                CS = cmanager.getConstantSet()
                ptm = at.toPinningTerm(CS)
                self.indicators.append(ptm)
            else:
                self.atomIndicators.append(at)
        self.period += 1

    def createIndicatorsFromHolder(self, holder, pduples, nduples):
        """Like createIndicators, but works on the terms kept in the Holder, using
        their subset links to find the positive duples that extend each indicator
        set.
        """
        logInfo(f"Indicators from holder")

        positives = [duple.wR.indx for duple in pduples]
        positives.sort()
        positives = amlset(positives)

        negatives = [duple.wR.indx for duple in nduples]
        negatives.sort()
        negatives = amlset(negatives)
        negativesList = [holder.elements[indx] for indx in negatives]

        inDuples = [None]*len(holder.elements)
        for i, w in enumerate(holder.elements):
            w.index_ind = -1
            assert w.indx == i

        for i, duple in enumerate(pduples):
            if inDuples[duple.wR.indx] is None:
                inDuples[duple.wR.indx] = amlset([i])     
            else:
                inDuples[duple.wR.indx].add(i) 
            assert holder.elements[duple.wR.indx] is duple.wR

        indicators = []
        for base_wR in negativesList:
            wR = base_wR
            modified = True
            while modified:
                modified = False
                aux = wR.subsets & positives
                pDups = amlset()
                for indx in aux:
                    pDups |= inDuples[indx]
                if bool(pDups):
                    pDups = [pduples[i] for i in pDups]
                    term = wR.term.copy()
                    aux = [wR]
                    for pDuple in pDups:
                        term |= pDuple.L
                        aux.append(pDuple.wL)
                    extended_wR = holder.add(term, forceCompareWith=aux)
                    modified = modified or (extended_wR != wR)
                    wR = extended_wR
            indicators.append(wR.indx)

        indicators.sort()
        self.indicatorsAsHolderIndexes = amlset(indicators)
        indicators = [holder.elements[indx] for indx in self.indicatorsAsHolderIndexes]
        for i, w in enumerate(indicators):
            w.index_ind = i
        indicators = [w.term for w in indicators]
        
        self.indicators = indicators
        self.period += 1

    def getCotraceOfAtom(self, at, maxtrace):
        """Return the cotrace of an atom: the atoms of the dual (from maxtrace) that
        are not in its trace. Cached in at.trace for the current period.
        """
        if not at.trace is None:
            if self.period < at.trace[1]:
                raise ValueError("getCotraceOfAtom failure")

            if self.period == at.trace[1] and at.trace[2] == True:
                return at.trace[0]
        
        cotrace = maxtrace - self.getTraceOfAtom(at)

        if self.storeTraces:
            # False Trace, True Cotrace 
            at.trace = [amlset(cotrace), self.period, True] 

        return cotrace

    def getTraceOfAtom(self, at):
        """Return the trace of an atom (paper, Algorithm 2): the union of the free
        traces La([c]) of the constants c in its upper segment. Traces of atoms
        only depend on the dual. Cached in at.trace for the current period.
        """
        def EUCS(ucs):  # effective UCS
            """Generating constants of an upper segment (expanding chains)."""
            if hasattr(ucs, "getGeneratingConstantSet"):
                return ucs.getGeneratingConstantSet(self.cmanager)
            else:
                return ucs

        if not at.trace is None:
            if self.period < at.trace[1]:
                raise ValueError("getTraceOfAtom failure")

            if self.period == at.trace[1] and at.trace[2] == False:
                return at.trace[0]

        aux = amlset([])
        for c in EUCS(at.ucs):
            aux |= self.getFreeTraceOfConstant(c)

        if self.storeTraces:
            # False Trace, True Cotrace 
            at.trace = [amlset(aux), self.period, False] 
        return aux


    def getFreeTraceOfTerm(self, term):
        """Return the free trace of a term, La([t]) in the dual (paper, Appendix D.9,
        step 6): indicator sets that contain all constants of the term, plus
        union-model atoms that share no constant with it.
        """
        assert isinstance(term, LCSegment)
        assert not bool(self.discardedIndicators)

        aux = []
        for i in range(len(self.indicators)):
            assert isinstance(self.indicators[i], LCSegment)
            if term.issubset(self.indicators[i]):
                aux.append(i)

        shift = len(self.indicators)
        for i, ind in enumerate(self.atomIndicators):
            if ind.ucs.isdisjoint(term):
                aux.append(i + shift)

        return amlset(aux)

    def getFreeTraceOfTermOverSubsetOfIndicators(self, term, subset, shift):
        """Same as getFreeTraceOfTerm, restricted to the indicator indexes in
        `subset`. `shift` is the index of the first union-model atom.
        """
        assert isinstance(term, LCSegment)
        assert not bool(self.discardedIndicators)

        # shift = len(self.indicators)
        aux = []
        for i in subset:
            if i < shift:
                if term.issubset(self.indicators[i]):
                    aux.append(i)
            else:
                if self.atomIndicators[i - shift].ucs.isdisjoint(term):
                    aux.append(i)

        return amlset(aux)

    def getFreeTraceOfTermFromHolder(self, holder, term):
        """Indicator sets that contain the term, found through its superset links in
        the Holder.
        """
        assert isinstance(term, LCSegment)
        assert not bool(self.discardedIndicators)
        assert self.indicatorsAsHolderIndexes is not None

        wT, found = holder.sf.find(term)
        assert found

        aux = []
        inIndicators = wT.supersets & self.indicatorsAsHolderIndexes
        for i in inIndicators:
            index_ind = holder.elements[i].index_ind
            assert index_ind != -1
            assert self.indicators[index_ind] is holder.elements[i].term
            if True:
                assert term.issubset(self.indicators[index_ind])
            aux.append(index_ind)

        return amlset(aux)

    def getTraceOfTerm(self, term, atoms):
        """Return the trace of a term in the model `atoms` (paper, Algorithm 3): the
        intersection of the traces of the atoms in its lower atomic segment.
        """
        assert isinstance(term, LCSegment)
        assert not bool(self.discardedIndicators)

        trace = amlset([i for i in range(self.numIndicators())])
        for at in atoms:
            if not at.ucs.isdisjoint(term):
                trace &= self.getTraceOfAtom(at)

        if self.checkStoreTraces:
            ftrace = self.getFreeTraceOfTerm(term)
            if not ftrace.issubset(trace):
                for at in atoms:
                    at.trace = None

                trace = amlset([i for i in range(self.numIndicators())])
                for at in atoms:
                    if not at.ucs.isdisjoint(term):
                        trace &= self.getTraceOfAtom(at)

                if ftrace.issubset(trace):
                    logError("Problem in the cache system")

                raise ValueError("getTraceOfTerm error")

        return trace

    @runCompiled()
    def selectAllUsefulIndicators(
        self, nduplesIn, reversedNameDictionary, verbose=True
    ):
        """
        Select all indicators that discriminate any negative Duple.
        This subset still discriminates the dual of the negative duples,
        i.e. there's at least one indicator in the discriminator of the traces
        of those duples.
        """

        if bool(self.discardedIndicators):
            raise ValueError("selectAllUsefulIndicators error discardedIndicators")

        take = amlset([])
        nrels = []
        deletedHypotheses = 0
        for nDuple in nduplesIn:
            if nDuple.wL is None:
                tL = self.getFreeTraceOfTerm(nDuple.L)
            else:
                tL = nDuple.wL.freeTrace

            if nDuple.wR is None:
                tR = self.getFreeTraceOfTerm(nDuple.R)
            else:
                tR = nDuple.wR.freeTrace

            useful = tR - tL - self.discardedIndicators
            if not bool(useful):
                if nDuple.hypothesis:
                    deletedHypotheses += 1
                elif self.warnOnTraceViolation and not self.warningSent:
                    self.warningSent = True
                    logError("SelectAllUsefulIndicators error")
                    logError(interpretTerm(nDuple.R, reversedNameDictionary), tR)
                    logError(interpretTerm(nDuple.L, reversedNameDictionary), tL)
                    tb = traceback.format_exc()
                    logError(tb)
                    raise ValueError("inconsistent training set: the negative duple logged above follows from the positive duples, so no model can satisfy it")
                    nrels.append(nDuple)
            else:
                take |= useful
                nrels.append(nDuple)

        if deletedHypotheses > 0:
            logDebug(f"Hypotheses deleted: {deletedHypotheses}")

        self.discardedIndicators = amlset([i for i in range(self.numIndicators())]) - take  # fmt:skip

        logInfo(f"Number of indicators after selecting useful {len(take)}")

        return nrels

    @runCompiled()
    def reduceIndicators(
        self, nduplesIn, reversedNameDictionary, singles, verbose=True
    ):
        """
        Recursively select a subset of indicators until a minimum
        (not optimal) is reached.
        This subset still discriminates the dual of the negative duples,
        i.e. there's at least one indicator in the discriminator of the traces
        of those duples.
        """

        take = amlset([])
        duplesOut = amlset([])
        nduples = nduplesIn.copy()
        random.shuffle(nduples)

        for i, nDuple in enumerate(nduples):
            if nDuple.wL is None:
                tL = self.getFreeTraceOfTerm(nDuple.L)
            else:
                tL = nDuple.wL.freeTrace

            if nDuple.wR is None:
                tR = self.getFreeTraceOfTerm(nDuple.R)
            else:
                tR = nDuple.wR.freeTrace

            tDisc = tR - tL - self.discardedIndicators
            if not bool(tDisc):
                if self.warnOnTraceViolation and not self.warningSent:
                    self.warningSent = True
                    logError("ReduceIndicators error")
                    logError(interpretTerm(nDuple.R, reversedNameDictionary), tR)
                    logError(interpretTerm(nDuple.L, reversedNameDictionary), tL)
                    tb = traceback.format_exc()
                    logError(tb)
                    raise ValueError("inconsistent training set: the negative duple logged above follows from the positive duples, so no model can satisfy it")
            elif tDisc.isdisjoint(singles):
                aux = tuple(tDisc)
                if len(aux) == 1:
                    singles.add(aux[0])
                    duplesOut.add(i)
                elif tDisc.isdisjoint(take):
                    take.add(random.choice(aux))
            else:
                duplesOut.add(i)

        take |= singles

        aux = amlset([i for i in range(len(nduples))]) - duplesOut
        nduples = [nduples[i] for i in aux]

        # Rewrite the same line in place on every recursion level
        logInfo(
            f"\rNumber of unique indicators after reduction {len(take)}\033[K",
            end="",
            flush=True,
        )

        discardedIndicators = amlset([i for i in range(self.numIndicators())]) - take

        # if 1.05 * len(take) < self.numIndicators() - len(self.discardedIndicators):
        if len(discardedIndicators) > len(self.discardedIndicators) and nduples:
            self.discardedIndicators = discardedIndicators
            self.reduceIndicators(nduples, reversedNameDictionary, singles, verbose)
        else:
            self.discardedIndicators = discardedIndicators
            logInfo("", flush=True)

    def removeDiscardedIndicators(self):
        """Remove from the dual the indicators marked in discardedIndicators and
        renumber the rest.
        """
        shift = len(self.indicators)

        self.atomIndicators = [
            self.atomIndicators[i - shift]
            for i in range(len(self.indicators), self.numIndicators())
            if i not in self.discardedIndicators
        ]

        self.indicators = [
            self.indicators[i]
            for i in range(len(self.indicators))
            if i not in self.discardedIndicators
        ]

        self.discardedIndicators = amlset([])
        self.period += 1

    def sparseCrossingProduct(self, setL, setR, atomSet, epoch, enforceSixthAxiom=False):
        """Product operation for Sparse Crossing (paper, Appendix D.2, Algorithm 7).

        Each atom phi of the discriminant setL is replaced by atoms phi ▽ psi, with
        psi in La(R) = setR, chosen at random until the trace of phi is preserved:
        Tr(phi) = intersection of Tr(phi ▽ psi). Starting with the cotrace of phi
        (the atoms of the dual not in its trace), each step picks one of its dual
        atoms eta and an atom psi whose trace also lacks eta (tD(eta)), and removes
        the cotrace of psi. Returns the new atoms.

        With enforceSixthAxiom, an atom phi with an empty cotrace, which would be
        removed without replacement, is crossed with one atom of setR, so its
        constants keep at least one atom.
        """
        if self.traceHelper is None:
            tD = [None] * self.numIndicators()
            setR.sort(key=lambda at: at.ID)
            maxTrace = amlset([i for i in range(self.numIndicators())])
            for atR in setR:
                for i in self.getCotraceOfAtom(atR, maxTrace):
                    if tD[i] is None:
                        tD[i] = []
                    tD[i].append(atR)
        else:
            tD = [-1] * self.numIndicators()
            # better to prepropcess the whole atomSet to avoid unsorted add in tD
            self.traceHelper.update(atomSet, self, False)
            maxTrace = self.traceHelper.maxTrace

        setR.sort(key=lambda at: at.ID)
        setRIDs = amlset([at.ID for at in setR])

        ret = []
        setLIDS = amlset()
        for atL in setL:
            cotrL = self.getCotraceOfAtom(atL, maxTrace)
            if self.traceHelper is not None:
                setLIDS.add(atL.ID)

            out = cotrL.copy()
            picked = False
            while bool(out):
                eta = random.choice(tuple(out))
                if self.traceHelper is not None:
                    if tD[eta] == -1:
                        self.traceHelper.tD[eta] &= self.traceHelper.atomIDs
                        tD[eta] = tuple(self.traceHelper.tD[eta] & setRIDs)
                tDeta = tD[eta]
                if tDeta:
                    atR = random.choice(tDeta)
                    if self.traceHelper is not None:
                        atR = self.traceHelper.atomFromId(atR)
                    cotrR = self.getCotraceOfAtom(atR, maxTrace)
                    out -= cotrR
                    nAt = atL.atomUnion(atR, epoch)
                    if self.storeTraces:
                        nAt.trace = [cotrL & cotrR, self.period, True]
                    ret.append(nAt)
                    picked = True

                elif self.warnOnTraceViolation and not self.warningSent:
                    raise ValueError("sparseCrossingProduct trace error")
                    self.warningSent = True
                    out = out - amlset([eta])
                else:
                    out = out - amlset([eta])

            # Sixth axiom: keep the constants of atL with at least one atom
            if enforceSixthAxiom and not picked:
                if not setR:
                    raise ValueError("sparseCrossingProduct: cannot enforce the sixth axiom, La(R) is empty")
                atR = random.choice(setR)
                nAt = atL.atomUnion(atR, epoch)
                if self.storeTraces:
                    nAt.trace = [cotrL & self.getCotraceOfAtom(atR, maxTrace), self.period, True]
                ret.append(nAt)

        if self.traceHelper is not None:
            self.traceHelper.atomIDs -= setLIDS
        return ret

    def getFreeTraceOfConstant(self, c):
        """Return the free trace La([c]) of a constant, cached for the current period."""
        if self.recalculateConstantTraces:
            ctrace = self.getFreeTraceOfTerm(self.LCS([c]))
        else:
            if c in self.constToFreeTraces:
                aux = self.constToFreeTraces[c]
                if self.period == aux[1]:
                    ctrace = aux[0]
                else:
                    ctrace = self.getFreeTraceOfTerm(self.LCS([c]))
                    self.constToFreeTraces[c] = [ctrace, self.period]
            else:
                ctrace = self.getFreeTraceOfTerm(self.LCS([c]))
                self.constToFreeTraces[c] = [ctrace, self.period]
        return ctrace

    def getStoredComplementedDifTraceOfConstant(self, c):
        """Return the complement of the trace of constant c in the master, as stored
        by storeTracesOfConstants for the current period.
        """
        if c in self.constToStoredTraces:
            aux = self.constToStoredTraces[c]
            if self.period == aux[2]:
                ctrace = aux[1]
            else:
                raise ValueError("getStoredComplementedDifTraceOfConstant Error A")
        else:
            raise ValueError("getStoredComplementedDifTraceOfConstant Error B")
        return ctrace

    def getGeneratorConstantsForAtom(self, at, constants):
        """Return the generating constants of an atom that are in `constants`. With
        chains, a chain constant is replaced by its surrogate constant when it has
        one.
        """
        assert isinstance(constants, CSegment)
        if USE_CHAINS:
            ret = at.ucs.isolatedConstants.copy()
            for chain, value, c in at.ucs.chains:
                cSurr = self.constToSurrogate.get(c)
                if cSurr is not None:
                    ret.add(cSurr)
                else:
                    ret.add(c)
            ret &= constants.constants
        else:
            ret = constants & at.ucs
        return ret

    @runCompiled()
    def simplifyFromConstants(self, constants, atoms, generation, verbose=True, enforceSixthAxiom=False):
        """Trace-invariant simplification (paper, Appendix D.7, Algorithm 8): return a
        subset of `atoms` that keeps the trace of every constant unchanged.

        For each constant c, starting from the complement of its trace, it picks a
        dual atom eta not yet covered and an atom under c whose trace lacks eta
        (preferring atoms already selected), until the trace of c is reproduced.
        Since traces of terms are intersections of traces of constants, all traces
        are preserved, and so are the negative duples.

        With enforceSixthAxiom, every constant keeps at least one atom.
        """
        assert isinstance(constants, CSegment)

        if self.traceHelper is not None:
            self.traceHelper.update(atoms, self, False)
            maxTrace = self.traceHelper.maxTrace

            tD = [None] * len(maxTrace)
            for eta in maxTrace:
                self.traceHelper.tD[eta] &= self.traceHelper.atomIDs 
                tD[eta] =  self.traceHelper.IDstoIndexes(self.traceHelper.tD[eta] )
            
            maxID = self.traceHelper.lasMaxID
            for x, at in enumerate(atoms):            
                if at.ID > self.traceHelper.lasMaxID:
                    cgenerators = self.getGeneratorConstantsForAtom(at, constants)
                    # for c in at.ucs & constants:
                    for c in cgenerators:
                        self.traceHelper.las[c].add(at.ID) 
                    maxID = max(maxID, at.ID)
            self.traceHelper.lasMaxID = maxID

            las = {}
            for c in constants:
                self.traceHelper.las[c] &= self.traceHelper.atomIDs
                las[c] = self.traceHelper.IDstoIndexes(self.traceHelper.las[c])

        else:
            maxTrace = amlset([i for i in range(self.numIndicators())])
            tD = [None] * len(maxTrace)
            for i in maxTrace:
                tD[i] = amlset([])

            las = {}
            for c in constants:
                las[c] = amlset([])
            for x, at in enumerate(atoms):
                for i in self.getCotraceOfAtom(at, maxTrace):
                    tD[i].add(x)
                cgenerators = self.getGeneratorConstantsForAtom(at, constants)
                # for c in at.ucs & constants:
                for c in cgenerators:
                    las[c].add(x) 
        # ------------------------------------------------------------

        constantList = list(constants)
        random.shuffle(constantList)

        selectedPos = amlset([])
        xcount = 0
        for c in constantList:
            out = self.getStoredComplementedDifTraceOfConstant(c).copy()

            lasc = las[c]

            # Sixth axiom: leave at least one atom per constant
            if enforceSixthAxiom and not out:
                if lasc and not (lasc & selectedPos):
                    selectedPos.add(random.choice(tuple(lasc)))

            while bool(out):
                xcount += 1
                eta = random.choice(tuple(out))
                candidates = tD[eta] & lasc

                if len(candidates) == 0:
                    if self.warnOnTraceViolation and not self.warningSent:
                        logWarn(f"Trace warning: no atom of constant {c} can keep indicator {eta} in its trace")
                        self.warningSent = True

                    out = out - amlset([eta])
                    continue

                aux = candidates & selectedPos
                if not bool(aux):
                    x = random.choice(tuple(candidates))
                    at = atoms[x]
                    selectedPos.add(x)
                else:
                    x = random.choice(tuple(aux))
                    at = atoms[x]

                out -= self.getCotraceOfAtom(at, maxTrace)

        # ------------------------------------------------------------
        selected = [atoms[x] for x in selectedPos]
        if not self.traceHelper is None:
             # call even if not in chache mode
            self.traceHelper.update(selected, self, True)

        if verbose:
            logInfo(f"Trace simplification: {len(atoms)} to {len(selected)} > {xcount}")

        return selected

    def simplifyFromTerms(self, constants, atoms, generation, verbose=True):
        """Like simplifyFromConstants, but keeps unchanged the traces of the terms in
        self.space instead of the traces of the constants. Usually gives a smaller
        result, but only preserves the traces of those terms.
        """
        assert isinstance(constants, CSegment)

        maxTrace = amlset([i for i in range(self.numIndicators())])
        tD = [None] * len(maxTrace)
        for i in maxTrace:
            tD[i] = amlset([])
        las = {}
        for c in constants:
            las[c] = amlset([])
        for x, at in enumerate(atoms):
            for i in self.getCotraceOfAtom(at, maxTrace):
                tD[i].add(x)
            # las here are real and not just a generating set for las
            for c in at.ucs & constants:
                las[c].add(x)

        # ------------------------------------------------------------

        termList = self.space.elements.copy()
        random.shuffle(termList)

        selectedIds = amlset([])

        for wt in termList:
            las_term = amlset()
            for c in wt.term:
                las_term |= las[c]

            ttrace = wt.trace
            out = maxTrace - ttrace

            while bool(out):
                eta = random.choice(tuple(out))
                # eta = max(tuple(out))
                candidates = tD[eta] & las_term
                if len(candidates) == 0:
                    if self.warnOnTraceViolation and not self.warningSent:
                        logWarn(f"Trace warning: no atom of the term can keep indicator {eta} in its trace")
                        self.warningSent = True

                    out = out - amlset([eta])
                    continue

                aux = candidates & selectedIds
                if not bool(aux):
                    x = random.choice(tuple(candidates))
                    at = atoms[x]
                    selectedIds.add(x)
                else:
                    at = atoms[random.choice(tuple(aux))]

                out -= self.getCotraceOfAtom(at, maxTrace)

        selected = []
        for x in selectedIds:
            selected.append(atoms[x])

        if not self.traceHelper is None:
            self.traceHelper.update(selected, self, True)

        if verbose:
            logInfo(f"Trace simplification from term: {len(atoms)} to {len(selected)} >")

        return selected

    def enforcePositiveTraceConstraint(self, duple, atoms, cmanager, epoch, generation):
        """Check the positive trace constraint Tr(R) subset of Tr(L) for the positive
        duple r (paper, Appendix D.5). If it is broken, return a new atom under a
        single constant c of R whose trace removes part of Tr(R) - Tr(L)
        (paper, Algorithm 5). Returns [] when the constraint holds. Called
        repeatedly until no new atoms are needed.
        """
        if duple.positive == False:
            raise ValueError("Not a positive Duple")

        if duple.wL is None:
            trL = self.getTraceOfTerm(duple.L, atoms)
        else:
            trL = duple.wL.trace

        if duple.wR is None:
            trR = self.getTraceOfTerm(duple.R, atoms)
            R = duple.R
        else:
            trR = duple.wR.trace
            R = duple.wR.term

        ret = []
        out = trR - trL
        lout = len(out)
        shift = -1
        if lout != 0:
            cR = list(R)  # .copy()
            if len(cR) == 0:
                raise ValueError("enforcePositiveTraceConstraint inconsistent")

            random.shuffle(cR)
            while lout != 0:
                if len(cR) == 0:
                    if self.warnOnTraceViolation and not self.warningSent:
                        self.warningSent = True
                        logError("enforcePositiveTraceConstraint trace error")

                    break

                c = cR[-1]
                del cR[-1]
                if True:
                    if shift == -1:
                        shift = len(self.indicators)
                    out = self.getFreeTraceOfTermOverSubsetOfIndicators(self.LCS([c]), out, shift)  # fmt:skip
                else:
                    out &= self.getFreeTraceOfConstant(c)
                if len(out) < lout:
                    lout = len(out)

                    if cmanager.isInChain(c):
                        ucs = cmanager.getUCSof(c)
                        at = Atom(epoch, generation, ucs)
                    else:
                        at = Atom(epoch, generation, [c])
                    ret.append(at)

                    # This break statement is optional
                    break

        return ret

    def enforceNegativeTraceConstraint(self, duple, atoms, cmanager, epoch, generation):
        """Check the negative trace constraint Tr(R) not a subset of Tr(L) for the
        negative duple r (paper, Appendix D.5). If it is broken, return a new atom
        under a single constant c of L that is not in R, chosen so that the
        constraint holds once Tr(L) is intersected with La([c])
        (paper, Algorithm 5). Returns [] when the constraint holds.
        """
        if duple.positive == True:
            raise ValueError("Not a negative Duple")

        if duple.wL is None:
            trL = self.getTraceOfTerm(duple.L, atoms)
            L = duple.L
        else:
            trL = duple.wL.trace
            L = duple.wL.term

        if duple.wR is None:
            trR = self.getTraceOfTerm(duple.R, atoms)
            R = duple.R
        else:
            trR = duple.wR.trace
            R = duple.wR.term

        ret = []
        out = trR - trL
        lout = len(out)
        if lout == 0:
            extraC = list(L - R)
            if len(extraC) == 0:
                raise ValueError("enforceNegativeTraceConstraint inconsistent")

            random.shuffle(extraC)
            while lout == 0:
                if len(extraC) == 0:
                    raise ValueError("enforceNegativeTraceConstraint trace error")
                    break

                c = extraC[-1]
                del extraC[-1]
                out = trR - (trL & self.getFreeTraceOfConstant(c))
                if len(out) > 0:
                    lout = len(out)
                    if cmanager.isInChain(c):
                        ucs = cmanager.getUCSof(c)
                        at = Atom(epoch, generation, ucs)
                    else:
                        at = Atom(epoch, generation, [c])
                    ret.append(at)

                    # This break statement is optional
                    break

        return ret

    def enforceNegativeTraceConstraintByQuotient(self, duple, atoms, cmanager, epoch, generation, las):  # fmt:skip
        """Alternative to enforceNegativeTraceConstraint. Instead of adding an atom
        with a single constant c, it tries atoms of the master under c with the
        constants of R removed, keeping those with the largest remaining fraction
        of their upper segment that fix the constraint. Falls back to the single
        constant atom. `las` is the lower atomic segment of each constant.
        """
        if duple.positive == True:
            raise TypeError("Not a negative Duple")

        if duple.wL is None:
            trL = self.getTraceOfTerm(duple.L, atoms)
            L = duple.L
        else:
            trL = duple.wL.trace
            L = duple.wL.term

        if duple.wR is None:
            trR = self.getTraceOfTerm(duple.R, atoms)
            R = duple.R
        else:
            trR = duple.wR.trace
            R = duple.wR.term

        ret = []
        out = trR - trL
        lout = len(out)
        if lout == 0:
            extraC = list(L - R)
            if len(extraC) == 0:
                raise ValueError("enforceNegativeTraceConstraintByQuotient inconsistent")  # fmt:skip

            random.shuffle(extraC)
            while lout == 0:
                if len(extraC) == 0:
                    if self.warnOnTraceViolation and not self.warningSent:
                        self.warningSent = True
                        raise ValueError("enforceNegativeTraceConstraintByQuotient trace error")  # fmt:skip

                    break

                c = extraC[-1]
                del extraC[-1]
                # -------------------------------------------------------------
                subAts = []
                maxSize = 0

                if c in las:
                    candidates = las[c].copy()
                else:
                    candidates = None

                while candidates:
                    at = random.choice(tuple(candidates))
                    candidates -= set([at])
                    # assert c in at.ucs

                    ucs = at.ucs - R
                    if len(ucs) > 1:
                        # if len(ucs) >= maxSize:
                        if len(ucs) / len(at.ucs) >= maxSize:
                            nAt = Atom(epoch, generation, ucs)

                            out = trR - (trL & self.getTraceOfAtom(nAt))
                            if len(out) > 0:
                                lout = len(out)
                                if len(ucs) / len(at.ucs) > maxSize:
                                    maxSize = len(ucs) / len(at.ucs)
                                    subAts = []

                                if len(ucs) / len(at.ucs) == maxSize:
                                    subAts.append(nAt)

                ret.extend(subAts)
                # -------------------------------------------------------------
                if len(subAts) == 0:
                    out = trR - (trL & self.getFreeTraceOfConstant(c))
                    if len(out) > 0:
                        lout = len(out)

                        if cmanager.isInChain(c):
                            raise NotImplementedError()

                        at = Atom(epoch, generation, [c])
                        ret.append(at)

        return ret

    @runCompiled()
    def storeTracesOfConstants(self, constants, atoms, verbose=True):
        """Store the trace of each constant in `constants` over the master `atoms`,
        with its complement, for simplifyFromConstants.

        With chains, the constants of a chain are processed in increasing value:
        the trace of a constant is the trace of the previous one intersected with
        the traces of the atoms at its value, and the stored complement only holds
        what changed from the previous constant. Chain constants not in
        `constants` get as surrogate the next one in the chain.
        """
        logInfo("Traces of constants...")
        maxtrace  = amlset([i for i in range(self.numIndicators())])
        if USE_CHAINS:
            glas = {}
            # sort every chain in cmanager
            sortedChains = {}
            constsInChains = []
            for c, pair in self.cmanager.valuesOfConstInChains.items():
                constsInChains.append(c)
                glas[c] = amlset()
                chain, value = pair
                if chain not in sortedChains:
                    sortedChains[chain] = []
                sortedChains[chain].append([value, c])

            constsInChains.sort()
            constsInChains = amlset(constsInChains)
            for chain, pairlist in sortedChains.items():
                pairlist.sort(key=lambda pair: pair[0])

            isolatedConstants = self.cmanager.getConstantSet().constants - constsInChains

            # generating lower atomic seegment of all the constants in the atoms
            for i, at in enumerate(atoms):
                for chain, value, c in at.ucs.chains:
                    glas[c].add(i) 

            # effcient query
            queryc = {}
            for c in constants.constants:
                queryc[c] = True

            for idx, (ch, pairlist) in enumerate(sortedChains.items(), 1):
                print(f"traces of constants: {(100 * idx / len(sortedChains)):.1f}% ({idx} of {len(sortedChains)})", end='\r')
                
                trace = maxtrace.copy()
                diftrace = maxtrace.copy()
                toSurrogate = amlset()
                for val, c in pairlist:
                    inRequestedSet = (c in queryc)
                    term = self.LCS([c])
                    withAtoms = False
                    for i in glas[c]:
                        at = atoms[i]
                        if not at.ucs.isdisjoint(term):
                            diftrace &= self.getTraceOfAtom(at)
                            withAtoms = True

                    if inRequestedSet:
                        # cotrace = (maxtrace - diftrace) - (maxtrace - prevtrace) = prevtrace - diftrace
                        cotrace = trace - diftrace
                        trace &= diftrace
                        self.constToStoredTraces[c] = [
                            trace.copy(),
                            cotrace,
                            self.period,
                        ]
                        diftrace = maxtrace.copy()
                        for sC in toSurrogate:
                            self.constToSurrogate[sC] = c
                        toSurrogate = amlset()
                    elif withAtoms:
                        toSurrogate.add(c)

                        # assert self.constToStoredTraces[c][0] == self.getTraceOfTerm(self.LCS([c]), atoms)

            for c in isolatedConstants & constants.constants:
                trace = self.getTraceOfTerm(self.LCS([c]), atoms)
                self.constToStoredTraces[c] = [
                    trace,
                    maxtrace - trace,
                    self.period,
                ]
        else:
            for c in constants:
                trace = self.getTraceOfTerm(self.LCS([c]), atoms)
                self.constToStoredTraces[c] = [
                    trace,
                    maxtrace - trace,
                    self.period,
                ]
        logInfo("Traces of constants done                                ")


# -----------------------------------------------------------------------------


class Model:
    """An atomized model: its atoms (atomization), the constant manager, and the
    epoch (number of crossings) and generation (number of batches) counters.
    """
    __slots__ = (
        "epoch",
        "generation",
        "cmanager",
        "atomization",
    )

    def __init__(self):
        self.epoch = 0
        self.generation = 0
        self.cmanager = ConstantManager()
        self.atomization = []


def enforce(
    model,
    disc,
    noDisc,
    lasR,
    tracer=None,
    removeRepetitions=False,
    calculateRedundancy=False,
    binary=False,
    verbose=False,
    enforceSixthAxiom=False,
):
    """Make the duple behind (disc, noDisc, lasR) positive in the model, the output
    of separateDiscriminant. Uses Full Crossing without a tracer and Sparse
    Crossing with one. Optionally removes repeated and redundant atoms
    afterwards; redundancy is checked separately for the current generation.
    """
    model.epoch += 1
    if tracer == None:
        model.atomization = fullCross(
            disc,
            noDisc,
            lasR,
            model.atomization,
            model.cmanager.getConstantSet(),
            model.epoch,
            binary,
        )
    else:
        model.atomization = sparseCross(
            tracer, disc, noDisc, lasR, model.atomization, model, enforceSixthAxiom
        )

    if removeRepetitions:
        model.atomization = removeRepeatedAtoms(model.atomization, verbose)

    if calculateRedundancy:
        embeddingConstants = model.cmanager.getConstantSet()
        if model.generation == 0:
            model.atomization = removeRedundantAtoms(
                model.atomization, embeddingConstants, True, verbose
            )
        else:
            model.atomization = removeRedundantAtomsSegregatingCurrentGeneration(
                model.atomization, embeddingConstants, model.generation, verbose
            )
