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

from ..core import lowerOrEqual
from ..core import interpretTerm

# Names exported by `from ... import *`
__all__ = [
    "checkDuples",
    "checkDupleSets",
    "checkFreeTraceDuples",
    "checkNegativeDuples",
    "checkNegativeFreeTraceDuples",
    "checkNegativeTraceDuples",
    "checkPositiveDuples",
    "checkPositiveFreeTraceDuples",
    "checkPositiveTraceDuples",
    "checkSixthAxiom",
    "checkTraceDuples",
    "negativeDuplesCorrect",
    "positiveDuplesCorrect",
]


def positiveDuplesCorrect(atoms, pDuples):
    print("Checking ", len(pDuples), "positive duples")
    for pDuple in pDuples:
        if not lowerOrEqual(pDuple.L, pDuple.R, atoms):
            return False
    return True


def negativeDuplesCorrect(atoms, nDuples):
    print("Checking ", len(nDuples), "negative duples")
    for nDuple in nDuples:
        if lowerOrEqual(nDuple.L, nDuple.R, atoms):
            if not nDuple.hypothesis:
                return False
    return True


def checkPositiveDuples(model, positiveDuples):
    if not positiveDuplesCorrect(model.atomization, positiveDuples):
        raise ValueError("positive duples fail")


def checkNegativeDuples(model, negativeDuples):
    if not negativeDuplesCorrect(model.atomization, negativeDuples):
        raise ValueError("negative duples fail")


def checkDupleSets(atomization, positiveDuples, negativeDuples):
    if not positiveDuplesCorrect(atomization, positiveDuples):
        raise ValueError("positive duples fail")
    if not negativeDuplesCorrect(atomization, negativeDuples):
        raise ValueError("negative duples fail")


def checkDuples(model, positiveDuples, negativeDuples):
    checkDupleSets(
        model.atomization,
        positiveDuples,
        negativeDuples,
    )


def checkPositiveFreeTraceDuples(positiveDuples, tracer, reversedNameDictionary):
    for pDuple in positiveDuples:
        tR = tracer.getFreeTraceOfTerm(pDuple.R)
        tL = tracer.getFreeTraceOfTerm(pDuple.L)
        if not tR.issubset(tL):
            auxstr = (
                str(interpretTerm(pDuple.L, reversedNameDictionary))
                + str("<")
                + str(interpretTerm(pDuple.R, reversedNameDictionary))
            )
            print(auxstr)
            raise ValueError("positive trace duple fail")


def checkNegativeFreeTraceDuples(negativeDuples, tracer, reversedNameDictionary):
    for nDuple in negativeDuples:
        tR = tracer.getFreeTraceOfTerm(nDuple.R)
        tL = tracer.getFreeTraceOfTerm(nDuple.L)
        if tR.issubset(tL):
            auxstr = (
                str(interpretTerm(nDuple.L, reversedNameDictionary))
                + str("!<")
                + str(interpretTerm(nDuple.R, reversedNameDictionary))
            )
            if nDuple.hypothesis:
                print("free trace of hypothesis negative duple fail: ", auxstr)
            else:
                print("free trace failure at: ", auxstr)
                raise ValueError("free trace negative duple fail")


def checkFreeTraceDuples(positiveDuples, negativeDuples, tracer, reversedNameDictionary):  # fmt:skip
    checkPositiveFreeTraceDuples(positiveDuples, tracer, reversedNameDictionary)
    checkNegativeFreeTraceDuples(negativeDuples, tracer, reversedNameDictionary)


def checkPositiveTraceDuples(model, tracer, positiveDuples, reversedNameDictionary):
    for pDuple in positiveDuples:
        tR = tracer.getTraceOfTerm(pDuple.R, model.atomization)
        tL = tracer.getTraceOfTerm(pDuple.L, model.atomization)
        if not tR.issubset(tL):
            auxstr = (
                str(interpretTerm(pDuple.L, reversedNameDictionary))
                + str("<")
                + str(interpretTerm(pDuple.R, reversedNameDictionary))
            )
            print(auxstr)
            raise ValueError("positive trace duples fail")


def checkNegativeTraceDuples(model, tracer, negativeDuples, reversedNameDictionary):  # fmt:skip
    for nDuple in negativeDuples:
        tR = tracer.getTraceOfTerm(nDuple.R, model.atomization)
        tL = tracer.getTraceOfTerm(nDuple.L, model.atomization)
        if tR.issubset(tL):
            auxstr = (
                str(interpretTerm(nDuple.L, reversedNameDictionary))
                + str("!<")
                + str(interpretTerm(nDuple.R, reversedNameDictionary))
            )
            print("negative trace failure: ", auxstr)
            if not nDuple.hypothesis:
                raise ValueError("negative trace duples fail")


def checkTraceDuples(model, tracer, positiveDuples, negativeDuples, reversedNameDictionary):  # fmt:skip
    checkPositiveTraceDuples(model, tracer, positiveDuples, reversedNameDictionary)
    checkNegativeTraceDuples(model, tracer, negativeDuples, reversedNameDictionary)


def checkSixthAxiom(model):
    from .. import amlset

    all_constants = amlset(list(model.cmanager.embeddingConstants))
    for at in model.atomization:
        if not all_constants:
            break
        all_constants -= at.ucs.isolatedConstants
        aux = [c for _, _, c in at.ucs.chains]
        all_constants -= amlset(aux)

    if all_constants:
        print("SIXTH AXIOM: Constants with no atom: ", all_constants)
        raise ValueError("Sixth Axiom not enforced")
