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
Created on Wed May 20 11:25:57 2020

@author: Fernando
"""

from . import core as sc
from . import amlset
from . import USE_CHAINS
from . import USE_TRACEHELPER
from . import config
from .io import logDebug, logInfo
from .aml_fast.aml_fast import runCompiled
from enum import Enum

import random
import time

# Names exported by `from ... import *`
__all__ = [
    "atomizationUnion",
    "sparseCrossingLearner",
    "sparseCrossingLearner_internals",
    "buildLCS",
    "evaluateUsingUnionModel",
    "fullCrossingLearner",
    "params_full",
    "params_sparse",
    "printDuples",
    "sortDuplesBySolvability",
    "trackLevel",
    "sparseCrossingLearner_vars",
]


def buildLCS(param, cmanager):
    """Build an LCSegment (a term, as its set of component constants) from param.
    With chains the segment also needs the constant manager.
    """
    if USE_CHAINS:
        return sc.LCSegment(param, cmanager)
    else:
        return sc.LCSegment(param)


def sortDuplesBySolvability(atoms, duples):
    """Sort duples by the size of their right-hand side and then by
    |discriminant| * (|La(R)| - 1), roughly the number of atoms a Full Crossing
    of the duple would add.
    """
    logInfo("Sorting duples")
    aux = []
    for duple in duples:
        disc, outOfDisc, _ = sc.separateDiscriminant(duple.L, duple.R, atoms)
        hsize = len(sc.atomsIn(atoms, duple.R))
        aux.append([len(disc), len(duple.R), hsize, duple])
    aux.sort(key=lambda rd: rd[0] * (rd[2] - 1))
    aux.sort(key=lambda rd: rd[1])
    return [rd[3] for rd in aux]


def printDuples(positiveDuples, negativeDuples, reversedNameDictionary):
    """Print positive duples as "L<R" and negative duples as "L!<R", with the
    constants replaced by their names.
    """
    for pDuple in positiveDuples:
        auxstr = (
            str(sc.interpretTerm(pDuple.L, reversedNameDictionary))
            + str("<")
            + str(sc.interpretTerm(pDuple.R, reversedNameDictionary))
        )
        print(auxstr)
    for nDuple in negativeDuples:
        auxstr = (
            str(sc.interpretTerm(nDuple.L, reversedNameDictionary))
            + str("!<")
            + str(sc.interpretTerm(nDuple.R, reversedNameDictionary))
        )
        print(auxstr)


def atomizationUnion(cmanager, atomization_list):
    """Join several atomizations into one that uses the constant manager of the
    first. Chain constants of the other atomizations are re-indexed in that
    constant manager. Returns (cmanager, atomization).
    """
    ret_cmanager = cmanager
    ret_atomization = sc.atomizationCopy(atomization_list[0])

    for at in ret_atomization:
        if at.ucs.cmanager is not None:
            if at.ucs.cmanager is not cmanager:
                raise ValueError ("The cmanager must be the one from the first atomization in atomization_list")  # fmt:skip
            else:
                break

    for atomization in atomization_list[1:]:
        for at in atomization:
            nat = at.copy()
            nat.ucs.cmanager = ret_cmanager
            # Build the list first: the fast UCSegment returns a copy of its chains
            chains = []
            for ch, v, c in at.ucs.chains:
                nc = ret_cmanager.getOrSetConstantIndexFromChainAndValue(ch, v)
                chains.append([ch, v, nc])
            nat.ucs.chains = chains
            ret_atomization.append(nat)

    return ret_cmanager, ret_atomization


# -----------------------------------------------------------------------------


def evaluateUsingUnionModel(rels, balance, region):
    """Evaluate a model by counting, for each duple, the atoms of its discriminant
    (misses), and find the cutoff on misses that gives the best accuracy.

    A duple is predicted positive when its discriminant has fewer atoms than
    the cutoff. balance weights negatives against positives (-1: use the ratio
    of negatives to positives in rels). region selects the duples of one region
    (-1: all). Logs accuracy and F1 scores and returns
    (result string, minimum error, best cutoff).
    """
    logInfo("Result ----------------")
    scope = 0
    table = {}
    disc = amlset()
    numNegatives = 0
    numPositives = 0
    for duple in rels:
        if (region == -1) or (duple.region == region):
            disc = duple.wL.las - duple.wR.las
            # ---------------------------
            scope = max(scope, len(disc))
            tkey = str(len(disc))
            if not tkey in table:
                table[tkey] = [0, 0]
            v = table[tkey]
            if duple.positive:
                numPositives += 1
                w = [v[0] + 1, v[1]]
            else:
                numNegatives += 1
                w = [v[0], v[1] + 1]
            table[tkey] = w.copy()

    if balance == -1:
        if numPositives == 0:
            raise ValueError(
                "evaluateUsingUnionModel: balance=-1 uses the ratio of negatives to positives, "
                f"but there are no positive duples{'' if region == -1 else f' in region {region}'}; "
                "pass an explicit balance"
            )
        balance = numNegatives / numPositives
        logInfo("auto balance:", balance)

    # table:discSize ---> [positive examples with discSize, negative examples with discSize ]
    histogramPlus = [0] * (scope + 1)
    histogramMinus = [0] * (scope + 1)
    for dSize in range(0, scope + 1):
        tkey = str(dSize)
        if tkey in table:
            v = table[tkey]
        else:
            v = [0, 0]
        histogramPlus[dSize] = v[0] / max(numPositives, 1)
        histogramMinus[dSize] = v[1] / max(numNegatives, 1)

    TN, TP, FP, FN = -1 , -1, -1, -1

    sumPlus = 0
    sumMinus = 0
    bestAverage = 0
    misses = -1
    f1 = 0
    f1n = 0
    for dSize in range(0, scope + 1):
        sumPlus += histogramPlus[dSize]
        sumMinus += histogramMinus[dSize]
        histogramPlus[dSize] = sumPlus
        histogramMinus[dSize] = sumMinus
        # Equivalent to: correctAverage = ((numNegatives - histogramMinus[dSize]*numNegatives) + histogramPlus[dSize]*numPositives) / (numPositives + numNegatives)
        correctAverage = (
            balance * (1 - histogramMinus[dSize]) + histogramPlus[dSize]
        ) / (1 + balance)
        if correctAverage > bestAverage:
            bestAverage = correctAverage
            misses = dSize + 1
            if True:  # calc F1
                TN = (1 - histogramMinus[dSize]) * numNegatives
                TP = histogramPlus[dSize] * numPositives
                FP = histogramMinus[dSize] * numNegatives
                FN = (1 - histogramPlus[dSize]) * numPositives
                f1 = TP / max(1, (TP + 0.5 * (FP + FN)))
                f1n = TN / max(1, (TN + 0.5 * (FP + FN)))
    logInfo(
        f"TN {TN}",
        f"TP {TP}",
        f"FP {FP}",
        f"FN {FN}",
        f"+ {numPositives}",
        f"- {numNegatives}",
        f"at {misses} misses",
    )
    logInfo("F1 scores:", f1, f1n, "at", misses, "misses")
    logInfo("Accuracy", bestAverage, "Error:", 1 - bestAverage, "at", misses, "misses")

    minError = 1 - bestAverage
    minError = int(minError * 10000) / 10000
    result = "minError: " + str(minError) + " at cutoff " + str(misses)

    returnval = result, minError, misses

    if True:
        # Optimal f1 score
        f1 = 0
        f1n = 0
        missesForBestF1n = -1
        missesForBestF1 = -1
        for dSize in range(0, scope + 1):
            TN = (1 - histogramMinus[dSize]) * numNegatives
            TP = histogramPlus[dSize] * numPositives
            FP = histogramMinus[dSize] * numNegatives
            FN = (1 - histogramPlus[dSize]) * numPositives
            if TP + 0.5 * (FP + FN) == 0:
                continue
            thisf1 = TP / (TP + 0.5 * (FP + FN))
            if TN + 0.5 * (FP + FN) == 0:
                continue
            thisf1 = TP / (TP + 0.5 * (FP + FN))
            thisf1n = TN / (TN + 0.5 * (FP + FN))

            if thisf1 > f1:
                f1 = thisf1
                missesForBestF1 = dSize + 1
            if thisf1n > f1n:
                f1n = thisf1n
                missesForBestF1n = dSize + 1
        logInfo("optimal f1 score + class:", f1, "at", missesForBestF1, "misses")
        logInfo("optimal f1 score - class:", f1n, "at", missesForBestF1n, "misses")

    logInfo("-----------------------")
    return returnval




# -----------------------------------------------------------------------------


class params_full:
    """Parameters of the Full Crossing learner.

    verbose: log progress.
    calculateRedundancy: remove redundant atoms after each crossing.
    removeRepetitions: remove repeated atoms after each crossing.
    sortDuples: cross the duples in sortDuplesBySolvability order.
    binary: passed to fullCross.
    """
    # __slots__ makes a misspelled setting (params.calculateRedudancy = True)
    # raise AttributeError instead of being silently ignored
    __slots__ = (
        "verbose",
        "calculateRedundancy",
        "removeRepetitions",
        "sortDuples",
        "binary",
    )

    def __init__(
        self,
        verbose=False,
        calculateRedundancy=False,
        removeRepetitions=False,
        sortDuples=False,
        binary=False,
    ):
        self.verbose = verbose
        self.calculateRedundancy = calculateRedundancy
        self.removeRepetitions = removeRepetitions
        self.sortDuples = sortDuples
        self.binary = binary


class fullCrossingLearner:
    """Computes the freest model of a set of positive duples with Full Crossing
    (paper, Section 3.4): every duple that is negative in the model is crossed,
    one at a time.
    """
    def __init__(self, model):
        self.model = model
        self.params = params_full()

    def enforce(self, duples):
        """Make every duple in duples positive in self.model by Full Crossing the ones
        that have a non-empty discriminant.
        """
        rels = duples.copy()
        if self.params.sortDuples:
            rels = sortDuplesBySolvability(self.model.atomization, rels)
        while len(rels) > 0:
            duple = rels.pop(0)
            (
                disc,
                nodisc,
                lasR,
            ) = sc.separateDiscriminant(duple.L, duple.R, self.model.atomization)
            if bool(disc):
                sc.enforce(
                    self.model,
                    disc,
                    nodisc,
                    lasR,
                    removeRepetitions=self.params.removeRepetitions,
                    calculateRedundancy=self.params.calculateRedundancy,
                    binary=self.params.binary,
                    verbose=self.params.verbose,
                )
                if self.params.sortDuples:
                    rels = sortDuplesBySolvability(self.model.atomization, rels)

class trackLevel(Enum):
    """How the Sparse Crossing learner keeps track of the terms of the dataset across
    batches (params_sparse.keepTrackOfDataset).

    none: terms are rebuilt every batch.
    holderWithTermCompare / holderNoTermCompare: terms are kept in a Holder,
    with or without comparing them to merge equal terms.
    """
    none = "none"
    holderWithTermCompare = "holderWithTermCompare"
    holderNoTermCompare = "holderNoTermCompare"


class params_sparse:
    """Parameters of the Sparse Crossing learner.

    verbose: log progress.
    removeRepetitions: remove repeated atoms after each crossing.
    reductionByTraces: simplify the master with trace-invariant simplification
        (paper, Algorithm 8) during and after crossing.
    useSimplifyFromTerms: simplify preserving the traces of terms instead of
        the traces of constants.
    segregateByGeneration: increase the model generation every batch.
    enforceTraceConstraints: compute the atoms Lambda that satisfy the trace
        constraints (paper, Appendix D.5, Algorithm 5). If False, an atom per
        constant is added instead, which always satisfies them.
    byQuotient: alternative method to enforce negative trace constraints.
    storePositives: keep the positive duples that needed crossing for the
        next batch.
    useReduceIndicators: reduce the atoms of the dual (paper, Theorem 39).
    negativeIndicatorThreshold: kappa, the minimal fraction of atoms of the
        dual that come from negative duples rather than from pinning terms
        (paper, Appendix E.4). -1 disables it.
    staticConstants: do not re-index the constants between batches.
    simplify_threshold: gamma, simplify the master when it grows by this
        factor during crossing (paper, Appendix E.4).
    ignore_single_const_ucs: measure that growth only with atoms that have
        more than one constant.
    enforceSixthAxiom: keep at least one atom for every constant during
        crossing and trace simplification.
    keepTrackOfDataset: see trackLevel.
    """
    # __slots__ makes a misspelled setting (params.calculateRedudancy = True)
    # raise AttributeError instead of being silently ignored
    __slots__ = (
        "verbose",
        "removeRepetitions",
        "reductionByTraces",
        "useSimplifyFromTerms",
        "segregateByGeneration",
        "enforceTraceConstraints",
        "byQuotient",
        "storePositives",
        "useReduceIndicators",
        "negativeIndicatorThreshold",
        "staticConstants",
        "simplify_threshold",
        "ignore_single_const_ucs",
        "enforceSixthAxiom",
        "keepTrackOfDataset",
    )

    def __init__(
        self,
        verbose=True,
        removeRepetitions=False,
        reductionByTraces=True,
        useSimplifyFromTerms=False,
        segregateByGeneration=True,
        enforceTraceConstraints=True,
        byQuotient=False,
        storePositives=True,
        useReduceIndicators=False,
        negativeIndicatorThreshold=0.1,  # -1 for no threshold
        staticConstants=False,
        simplify_threshold=1.5,
        ignore_single_const_ucs=True,
        enforceSixthAxiom=False,
        keepTrackOfDataset=trackLevel.none,
    ):
        self.verbose = verbose
        self.removeRepetitions = removeRepetitions
        self.reductionByTraces = reductionByTraces
        self.useSimplifyFromTerms = useSimplifyFromTerms
        self.segregateByGeneration = segregateByGeneration
        self.enforceTraceConstraints = enforceTraceConstraints  # If false a fresh atom is added to each constant every cycle.
        self.byQuotient = byQuotient
        self.storePositives = storePositives
        self.useReduceIndicators = useReduceIndicators
        self.negativeIndicatorThreshold = negativeIndicatorThreshold
        self.staticConstants = staticConstants
        # Growing factor between crossings that would trigger a simplify action
        self.simplify_threshold = simplify_threshold
        # When computing the growth of an atomization, only account for atoms with more than one atom in their ucs
        self.ignore_single_const_ucs = ignore_single_const_ucs
        # Keep at least one atom for every constant
        self.enforceSixthAxiom = enforceSixthAxiom
        self.keepTrackOfDataset = keepTrackOfDataset


class sparseCrossingLearner_vars:
    """Statistics of the Sparse Crossing learner, updated during training.

    pcount, ncount: positive and negative duples seen so far.
    ndi: atoms of the dual that come from negative duples.
    frac: ndi as a fraction of all the atoms of the dual.
    unionModelFraction: subsampling level of the pinning terms; grows when
        frac drops below negativeIndicatorThreshold (kappa).
    unionUpdates: number of union model updates.
    """
    def __init__(
        self,
        pcount=0,
        ncount=0,
        ndi=0,
        frac=1,
        unionModelFraction=0,
        unionUpdates=0,
    ):
        self.pcount = pcount
        self.ncount = ncount
        self.ndi = ndi
        self.frac = frac
        self.unionModelFraction = unionModelFraction
        self.unionUpdates = unionUpdates


class sparseCrossingLearner_internals:
    """Internal state of the Sparse Crossing learner: the constants of the training set and
    of the master, and flags for constant clean-up and union model updates.
    """
    def __init__(self):
        self.constantsInMasterAndTraining = sc.CSegment()
        self.constantsInTrainingSet = sc.CSegment()
        self.doCleanUp = False
        self.updateUnionModelWithStorePositives = False


class sparseCrossingLearner:
    """Sparse Crossing learner (paper, Section 3.7 and Appendix D, Algorithm 1).

    Each call to enforce processes a batch of positive and negative duples. The
    master model (self.model) is updated with Sparse Crossing so that it
    satisfies the batch, and the union model (self.unionModel) collects the
    atoms of the successive masters that remain consistent with the positive
    duples.
    """
    __slots__ = (
        "model",
        "params",
        "vars",
        "tracer",
        "unionModel",
        "lastUnionModel",
        "positiveDuples",
        "negativeDuples",
        "constantsInTrainingSet",
        "internals",
        "Atom",  # used in crossPositiveDuples (fast)
        "holder",
    )

    def __init__(self, model):
        if not isinstance(model, sc.Model):
            raise ValueError("model parameter must be of type model")

        self.model = model
        self.params = params_sparse()
        self.vars = sparseCrossingLearner_vars()
        self.internals = sparseCrossingLearner_internals()
        self.tracer = None
        self.unionModel = []
        self.lastUnionModel = []
        self.holder = None

        self.positiveDuples = []
        self.negativeDuples = []

    def updateConstantsAndMaster(self, additionalDuples):
        """Collect the constants of the training duples and add to the master one atom
        for each constant seen for the first time (as in the freest model FC(empty),
        paper Eq. 7). Raises ValueError for constants unknown to the constant
        manager.
        """
        def EUCS(ucs):  # effective UCS
            """Upper constant segment of an atom, expanding chains when they are used."""
            if USE_CHAINS:
                return ucs.getGeneratingConstantSet(self.model.cmanager)
            else:
                return ucs

        constantsInTrainingSet = sc.CSegment()
        for duple in self.positiveDuples:
            constantsInTrainingSet |= duple.L
            constantsInTrainingSet |= duple.R

        for duple in additionalDuples:
            constantsInTrainingSet |= duple.L
            constantsInTrainingSet |= duple.R

        for duple in self.negativeDuples:
            constantsInTrainingSet |= duple.L
            constantsInTrainingSet |= duple.R

        constantsInMasterAndTraining = constantsInTrainingSet.copy()
        for at in self.model.atomization:
            constantsInMasterAndTraining |= EUCS(at.ucs)

        thisEpochNewConsts = (
            constantsInTrainingSet - self.internals.constantsInTrainingSet
        )
        for c in thisEpochNewConsts:
            if self.model.cmanager.isInChain(c):
                ucs = self.model.cmanager.getUCSof(c)
                at = sc.Atom(self.model.epoch, self.model.generation, ucs)
            else:
                at = sc.Atom(self.model.epoch, self.model.generation, [c])
            self.model.atomization.append(at)

        maxc = -1
        for c in constantsInMasterAndTraining:
            maxc = max(maxc, c)

        if self.model.cmanager.lastDefConstantOrChain < maxc:
            raise ValueError("unknown constant")

        self.internals.constantsInTrainingSet = constantsInTrainingSet
        self.internals.doCleanUp = bool(
            constantsInMasterAndTraining - self.internals.constantsInMasterAndTraining
        )
        self.internals.constantsInMasterAndTraining = constantsInMasterAndTraining

    @runCompiled()
    def updateUnionModelWithSetOfPduples(self, pDuples):
        """Remove from the union model the atoms that are inconsistent with the
        positive duples (paper, Algorithm 1: N_i = atoms of N_{i-1} not in any
        discriminant of R_i+).

        An atom is inconsistent with a duple L <= R when it is under L but not
        under R. Each atom is only tested against the duples it has not been
        checked against yet. Atoms that fail a hypothesis duple are kept but
        excluded from pinning terms.

        Returns (surviving atoms, surviving atoms that failed no hypothesis duple:
        the candidates for this batch's pinning terms).
        """
        logInfo("Updating unionModel", len(self.unionModel))
        self.vars.unionUpdates += 1
        survivingAtoms = []
        pinningCandidates = []

        pDuplesSorted = pDuples.copy()
        pDuplesSorted.sort(key=lambda duple: duple.lastUnionUpdate)
        for at in self.unionModel:
            if at.unionUpdateEntrance == -1:
                at.unionUpdateEntrance = self.vars.unionUpdates

            keep = True
            failedHypothesis = False
            for duple in pDuplesSorted:
                # Duples are sorted by last update: the rest were already checked
                if at.unionUpdateEntrance <= duple.lastUnionUpdate:
                    break
                if not at.ucs.isdisjoint(duple.L):
                    if at.ucs.isdisjoint(duple.R):
                        if not duple.hypothesis:
                            keep = False
                            break
                        # A failed hypothesis only excludes the atom from
                        # pinning terms: keep checking the real duples
                        failedHypothesis = True

            if keep:
                survivingAtoms.append(at)
                if not failedHypothesis:
                    pinningCandidates.append(at)

        for duple in pDuples:
            if not duple.hypothesis:
                duple.lastUnionUpdate = self.vars.unionUpdates

        logInfo("final unionModel size:", len(survivingAtoms))

        return survivingAtoms, pinningCandidates

    def __reductionByTraces(self):
        """Trace-invariant simplification of the master (paper, Appendix D.7,
        Algorithm 8): discard atoms while keeping the traces of the constants (or of
        the terms, with useSimplifyFromTerms) unchanged.
        """
        if self.params.reductionByTraces:
            if self.params.useSimplifyFromTerms:
                self.model.atomization = self.tracer.simplifyFromTerms(
                    self.internals.constantsInTrainingSet,
                    self.model.atomization,
                    self.model.generation,
                    verbose=False,
                )
            else:
                self.model.atomization = self.tracer.simplifyFromConstants(
                    self.internals.constantsInTrainingSet,
                    self.model.atomization,
                    self.model.generation,
                    verbose=False,
                    enforceSixthAxiom=self.params.enforceSixthAxiom,
                )

    def __logCrossingProgress(self, percent, atomsBefore):
        """Print the crossing progress on a single line that is rewritten in place."""
        atoms = len(self.model.atomization)
        if self.params.ignore_single_const_ucs:
            notSizeOne = len([at for at in self.model.atomization if not at.isSizeOne()])
            logInfo(
                f"\r{percent}% - ({atoms} ->  {notSizeOne}) "
                f"<Trace simplification> Result: {atomsBefore} to {atoms}\033[K",
                end="",
                flush=True,
            )
        else:
            logInfo(
                f"\r{percent}% - <Trace simplification> Result: {atomsBefore} to {atoms}\033[K",
                end="",
                flush=True,
            )

    @runCompiled()
    def crossPositiveDuples(self, positiveDuples):
        """Sparse Crossing of every positive duple in positiveDuples into the master
        (paper, Algorithm 7).

        Duples that are already positive are skipped. When the master grows by the
        simplify_threshold factor (gamma), it is simplified preserving traces, and
        once more at the end. Returns (crossed duples, duples that needed no
        crossing, index of the last crossed duple).
        """
        logInfo("crossing")
        # DO NOT SHUFFLE
        if self.params.ignore_single_const_ucs:
            lastNumberOfAtoms = len(
                [at for at in self.model.atomization if not at.isSizeOne()]
            )
        else:
            lastNumberOfAtoms = len(self.model.atomization)

        if USE_TRACEHELPER:
            self.tracer.traceHelper = sc.TraceHelper(
                self.internals.constantsInTrainingSet,
                self.tracer.numIndicators(),
            )

        lastj = 0
        crossed = []
        notCrossed = []

        j = 0
        for i, pDuple in enumerate(positiveDuples):
            disc, nodisc, lasR = sc.separateDiscriminant(
                pDuple.L, pDuple.R, self.model.atomization
            )
            if not bool(disc):
                if pDuple.region != 0:
                    notCrossed.append(pDuple)
                    j += 1
            else:
                sc.enforce(
                    self.model,
                    disc,
                    nodisc,
                    lasR,
                    tracer=self.tracer,
                    removeRepetitions=self.params.removeRepetitions,
                    verbose=False,
                    # verbose=self.params.verbose,
                    enforceSixthAxiom=self.params.enforceSixthAxiom,
                )
                if pDuple.region != 0:
                    lastj = j
                    crossed.append(pDuple)
                    j += 1

                if self.params.ignore_single_const_ucs:
                    numberOfAtoms = len(
                        [at for at in self.model.atomization if not at.isSizeOne()]
                    )
                else:
                    numberOfAtoms = len(self.model.atomization)

                modelGettingLarger = (
                    numberOfAtoms > self.params.simplify_threshold * lastNumberOfAtoms
                )

                if modelGettingLarger:
                    atomsBefore = len(self.model.atomization)
                    self.__reductionByTraces()
                    if self.params.ignore_single_const_ucs:
                        numberOfAtoms = len(
                            [at for at in self.model.atomization if not at.isSizeOne()]
                        )
                    else:
                        numberOfAtoms = len(self.model.atomization)
                    lastNumberOfAtoms = numberOfAtoms
                    self.__logCrossingProgress(100 * i // len(positiveDuples), atomsBefore)

        atomsBefore = len(self.model.atomization)
        self.__reductionByTraces()
        self.__logCrossingProgress(100, atomsBefore)
        logInfo("", flush=True)
        self.tracer.traceHelper = None
        return crossed, notCrossed, lastj

    def internalEnforceAllPositives(self):
        """Cross all positive duples into the master, then add the resulting atoms to
        the union model (paper, Algorithm 1, last step). With storePositives, keeps
        the duples that needed crossing for the next batch.
        """
        self.Atom = sc.Atom
        timing_start = time.time_ns()
        crossed, notCrossed, lastj = self.crossPositiveDuples(self.positiveDuples)
        timing_end = time.time_ns()
        timing_res_total = (timing_end - timing_start) / 1000_000_000
        logInfo(f"crossPositiveDuples time: {timing_res_total:.3f}s")

        toTheUnionModel = sc.atomizationCopy(self.model.atomization)

        self.lastUnionModel = self.unionModel.copy()
        for at in toTheUnionModel:
            at.unionUpdateEntrance = self.vars.unionUpdates
        self.unionModel.extend(toTheUnionModel)
        self.unionModel = sc.removeRepeatedAtoms(self.unionModel, verbose=self.params.verbose)  # fmt:skip

        if self.params.storePositives:
            if True:  # self.vars.FPR > self.vars.FNR: # if growing:
                self.positiveDuples = crossed
            else:
                self.positiveDuples = crossed
                keep = lastj - len(crossed)

                self.positiveDuples.extend(notCrossed[:keep])

            logInfo("Stored", len(self.positiveDuples))
        else:
            self.positiveDuples = []


    def enforce(self, pDuples, nDuples):
        """Train on one batch of positive (pDuples) and negative (nDuples) duples
        (paper, Algorithm 1):

        1. Remove from the union model the atoms inconsistent with the positives.
        2. Build the dual: its atoms (indicators) come from the negative duples and
           from the pinning terms of union model atoms (paper, Appendix D.3, D.9).
        3. Compute the traces and add atoms Lambda to the master so the trace
           constraints hold (paper, Appendix D.5).
        4. Sparse-cross the positive duples into the master and add the result to
           the union model.
        """
        self.vars.pcount += len([duple for duple in pDuples if duple.region != 0])
        self.vars.ncount += len([duple for duple in nDuples if duple.region != 0])

        # Update the union model
        updateDuples = pDuples.copy()
        if self.internals.updateUnionModelWithStorePositives:
            updateDuples.extend(self.positiveDuples)
            self.internals.updateUnionModelWithStorePositives = False
        else:
            updateDuples.extend([duple for duple in self.positiveDuples if duple.hypothesis])
        self.unionModel, pinningCandidates = self.updateUnionModelWithSetOfPduples(
            updateDuples
        )

        aux = pDuples.copy()
        random.shuffle(aux)  # imprescindible for repeated batches
        aux.extend(self.positiveDuples)
        self.positiveDuples = aux

        self.negativeDuples.extend(nDuples.copy())
        self.updateConstantsAndMaster([])

        if self.params.verbose:
            count = [0] * 100
            for duple in self.positiveDuples:
                count[duple.region] += 1
            for region in range(len(count)):
                if count[region] > 0:
                    logInfo(f" + region  {region} > {count[region]}")
            count = [0] * 100
            for duple in self.negativeDuples:
                count[duple.region] += 1
            for region in range(len(count)):
                if count[region] > 0:
                    logInfo(f" - region  {region} > {count[region]}")

        reversedNameDictionary = self.model.cmanager.getReversedNameDictionary()

        # Update tracer
        if self.tracer is None:
            warningSent = False
            period = 0
        else:
            warningSent = self.tracer.warningSent
            period = self.tracer.period

        self.tracer = sc.Tracer(period + 1, self.model.cmanager)
        self.tracer.warningSent = warningSent

        CS = None
        if self.vars.unionModelFraction == 0:
            pinningAtoms = pinningCandidates
        else:
            pinningAtoms = [at for at in pinningCandidates if (at.isSizeOne() or random.randint(0, self.vars.unionModelFraction) == 0)]  # fmt:skip
        random.shuffle(pinningAtoms)

        if self.params.keepTrackOfDataset != trackLevel.none:
            logInfo("Preparing holder")
            if self.holder is None:
                compareTerms = (self.params.keepTrackOfDataset == trackLevel.holderWithTermCompare)
                self.holder = sc.Holder(compareTerms)

            for duple in self.negativeDuples + self.positiveDuples:
                duple.wL = self.holder.add(duple.wL if duple.wL is not None else duple.L)
                duple.wR = self.holder.add(duple.wR if duple.wR is not None else duple.R)

            self.tracer.createIndicatorsFromHolder(self.holder,  self.positiveDuples, self.negativeDuples)
        else:
            self.tracer.createIndicators(self.positiveDuples, self.negativeDuples)

        self.tracer.createAtomIndicators(pinningAtoms)

        space = sc.termSpace()

        logInfo("Preparing space class")
        if self.params.keepTrackOfDataset != trackLevel.none:
            for duple in self.negativeDuples + self.positiveDuples:
                duple.wL = space.add(duple.wL if duple.wL is not None else duple.L)
                duple.wR = space.add(duple.wR if duple.wR is not None else duple.R)
        else:
            for duple in self.negativeDuples + self.positiveDuples:
                duple.wL = space.add(duple.L)
                duple.wR = space.add(duple.R)
        if self.params.keepTrackOfDataset != trackLevel.none:
            space.freeTraceAllFromHolder(self.holder, self.tracer, self.params.verbose)
        else:
            space.freeTraceAll(self.tracer, self.params.verbose)
    
        # -----------------------------------------------------------------

        nDuples = self.negativeDuples
        nDuples = self.tracer.selectAllUsefulIndicators(nDuples, reversedNameDictionary, self.params.verbose)  # fmt:skip
        if self.params.useReduceIndicators:
            self.tracer.reduceIndicators(nDuples, reversedNameDictionary, amlset(), self.params.verbose)  # fmt:skip
        self.tracer.removeDiscardedIndicators()
        logInfo(f"Final number of indicators: {self.tracer.numIndicators()}")

        # -----------------------------------------------------------------

        self.vars.ndi = len(self.tracer.indicators)
        logInfo(f"Negative duple indicators {self.vars.ndi}")
        self.vars.frac = self.vars.ndi / max(1, self.tracer.numIndicators())

        # -----------------------------------------------------------------
        space.returnFreeTraces(self.tracer)
        # -----------------------------------------------------------------

        initial = []
        if not self.params.enforceTraceConstraints:
            initial = []

            for c in self.internals.constantsInTrainingSet:
                if self.model.cmanager.isInChain(c):
                    ucs = self.model.cmanager.getUCSof(c)
                    at = sc.Atom(self.model.epoch, self.model.generation, ucs)
                else:
                    at = sc.Atom(self.model.epoch, self.model.generation, [c])
                initial.append(at)
            # -----------------------------------------------------------------
            aux = self.model.atomization.copy()
            aux.extend(initial)
            if self.params.useSimplifyFromTerms:
                # simplifyFromTerms keeps the traces of the terms in the master
                space.traceAll(self.tracer, self.model.atomization.copy(), self.params.verbose)
        else:
            cexamples = nDuples.copy()
            random.shuffle(cexamples)
            examples = self.positiveDuples.copy()
            random.shuffle(examples)
            atoms = self.model.atomization.copy()

            # -----------------------------------------------------------------
            space.traceAll(self.tracer, atoms, self.params.verbose)
            # -----------------------------------------------------------------
            initial = self.traceClosure(space, examples, cexamples, atoms)

        if self.params.segregateByGeneration:
            self.model.generation += 1
            for at in initial:
                at.gen = self.model.generation

        self.model.atomization.extend(initial)
        self.model.atomization = sc.removeRepeatedAtoms(self.model.atomization, verbose=self.params.verbose)  # fmt:skip

        self.tracer.storeTracesOfConstants(
            self.internals.constantsInTrainingSet,
            self.model.atomization,
            self.params.verbose,
        )

        if self.params.useSimplifyFromTerms:
            self.tracer.space = space

        # The crossing replaces self.positiveDuples: keep this batch's duples
        batchDuples = self.negativeDuples + self.positiveDuples
        self.internalEnforceAllPositives()

        # Forget the per-batch traces of the terms. Done after the crossing, which
        # uses them when simplifying with useSimplifyFromTerms
        if self.params.keepTrackOfDataset != trackLevel.none:
            for duple in batchDuples:
                duple.wL.clean()
                duple.wR.clean()
        else:
            for duple in batchDuples:
                duple.wL = None
                duple.wR = None

        if config.Verbosity.Info >= config.verbosityLevel:
            sc.printLSpectrum(self.model.atomization)

        if self.params.negativeIndicatorThreshold != -1:
            if self.vars.frac < self.params.negativeIndicatorThreshold:
                self.vars.unionModelFraction += 1
            logInfo(
                f"Fraction of negative indicators: {self.vars.frac}, "
                f"Union model fraction: {self.vars.unionModelFraction}"
            )

        self.negativeDuples = []

        if (not self.params.staticConstants) and self.internals.doCleanUp:
            duples = self.positiveDuples.copy()
            duples.extend(self.negativeDuples)
            self.model.cmanager.updateConstantsTo(
                self.model.atomization, self.unionModel, duples, self.params.verbose
            )

    def traceClosure(self, space, examples, cexamples, atoms):
        """Compute the atoms Lambda that make the master satisfy the trace constraints
        (paper, Appendix D.5, Algorithm 5).

        Negative constraints: Tr(R) must not be a subset of Tr(L) for L !<= R.
        Positive constraints: Tr(R) must be a subset of Tr(L) for L <= R.
        Each broken constraint is fixed by adding atoms with a single constant,
        and the loop repeats until no constraint is broken. Returns the new atoms.
        """
        if self.params.byQuotient:
            logInfo(f"Calculating lower atomic segments")
            las = sc.calculateLowerAtomicSegment(
                self.model.atomization,
                self.internals.constantsInMasterAndTraining,
                False,
            )
        # ------------------------------------------------------------
        initial = []

        allEnforced = False
        while not allEnforced:
            allEnforced = True
            for nDuple in cexamples:
                if self.params.byQuotient:
                    aux = self.tracer.enforceNegativeTraceConstraintByQuotient(
                        nDuple,
                        atoms,
                        self.model.cmanager,
                        self.model.epoch,
                        self.model.generation,
                        las,
                    )
                else:
                    aux = self.tracer.enforceNegativeTraceConstraint(
                        nDuple,
                        atoms,
                        self.model.cmanager,
                        self.model.epoch,
                        self.model.generation,
                    )

                if len(aux) > 0:
                    logDebug("-", len(aux), " ", end="", flush=True)
                    allEnforced = False
                    initial.extend(aux)
                    logDebug("<", end="", flush=True)
                    space.updateTraces(self.tracer, aux)
                    logDebug(">", end="", flush=True)
            if self.params.verbose:
                logDebug("--")

            for nDuple in examples:
                aux = self.tracer.enforcePositiveTraceConstraint(
                    nDuple,
                    atoms,
                    self.model.cmanager,
                    self.model.epoch,
                    self.model.generation,
                )
                if len(aux) > 0:
                    logDebug(f"+ {len(aux)}  ", end="", flush=True)
                    allEnforced = False
                    initial.extend(aux)
                    space.updateTraces(self.tracer, aux)
            logDebug("--")

        initial = sc.removeRepeatedAtoms(initial, verbose=self.params.verbose)

        logInfo(f"Traces enforced with {len(initial)} atoms")
        return initial

    def setAtomization(self, atomization):
        """Replace the atoms of the master."""
        self.model.atomization = atomization
