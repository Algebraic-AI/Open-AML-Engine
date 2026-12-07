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

import sys
import os
import random

# aml_engine is in the parent folder of examples/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aml_engine as aml
from aml_engine import buildLCS


# --------------------------------------------------------------------
# Configuration

# Available size in embedding: 4, 5, 6, 9
GRID_DIMENSION = 6
# Target number of different, valid, complete boards
FULL_BOARD_TARGET = 200
# Maximum number of iterations when using sparse crossing
MAX_ATTEMPTS = 1000

# True: Obtain the freest model via the full crossing algorithm
#   It can be used for GRID_DIMENSION 4
#   It becomes intractable for larger board sizes
# False: Use the sparse crossing algorithm.
COMPUTE_FULL_CROSSING = False

# Save full crossing
SAVE_ATOMIZATION = False

# Report
# Print duples during initialization
DISPLAY_DUPLES_AT_INITIALIZATION = False

# Random seed for reproducibility
RANDOM_SEED = 123456789

# --------------------------------------------------------------------

def duple(L, R, positive, region, cmanager):
    """
    Builds a duple.

    Vars:
      L, R (sets)       : The left and right hand terms, each equal to a set of constants.
      positive (bool)   : True for positive duples, False for negative duples.
      region (int)      : Used to locate the origin of the duple in the embedding. 
                          It has no effect on the computed models.
      cmanager          : Constant manager used to define the constants.
    """

    return aml.Duple(buildLCS(L, cmanager), buildLCS(R, cmanager), positive, 0, region)  # fmt:skip


def lowerOrEqual(A, B, atomization, cmanager):
    """
    Compute whether a duple is valid in the model described
    by atomization and cmanager: A <= B.

    Vars:
      A, B (Set[constants])     : two terms, each equal to aset of constants.
                                  under the left and right terms of the duple.
      atomization (List[atoms]) : List of atoms conforming the model.
      cmanager                  : Constant manager used to define the constants.
    """

    return aml.lowerOrEqual(buildLCS(A, cmanager), buildLCS(B, cmanager), atomization)


def ixwn(digit, row, col, gridDimension):
    """
    Transform coordinates to index
    """

    return digit + row * gridDimension + col * gridDimension**2


def printGrid(atomization, cmanager, embedding, gridDimension):
    """
    Compute board from an atomization and print to stdout.
    """

    N = [{n} for n in embedding["NConstants"]]
    G = set(embedding["GConstants"])
    boardStr = ""
    for x in range(0, gridDimension):
        row = ""
        for y in range(0, gridDimension):
            nval = "?"
            hasN = False
            for n in range(0, gridDimension):
                if lowerOrEqual(N[ixwn(n, x, y, gridDimension)], G, atomization, cmanager):
                    if hasN:
                        nval = "!"
                    else:
                        hasN = True
                        nval = str(n)
            row += nval
        boardStr += row + "\n"
    if gridDimension == 4:
        ret = f"+--+--+\n"
        ret += f"|{boardStr[0:2]}|{boardStr[2:4]}|{boardStr[4]}"
        ret += f"|{boardStr[5:7]}|{boardStr[7:9]}|{boardStr[9]}"
        ret += f"+--+--+\n"
        ret += f"|{boardStr[10:12]}|{boardStr[12:14]}|{boardStr[14]}"
        ret += f"|{boardStr[15:17]}|{boardStr[17:19]}|{boardStr[19]}"
        ret += f"+--+--+"
    elif gridDimension == 5:
        b = boardStr
        ret = f"-----------\n"
        ret += f"|{b[ 0]} {b[ 1]}|{b[ 2]} {b[ 3]} {b[ 4]}|{b[ 5]}"
        ret += f"|   ·-·   |\n"
        ret += f"|{b[ 6]} {b[ 7]}|{b[ 8]}|{b[ 9]} {b[10]}|{b[11]}"
        ret += f"| ·-· ·-·-|\n"
        ret += f"|{b[12]}|{b[13]} {b[14]} {b[15]}|{b[16]}|{b[17]}"
        ret += f"|-·-· ·-· |\n"
        ret += f"|{b[18]} {b[19]}|{b[20]}|{b[21]} {b[22]}|{b[23]}"
        ret += f"|   ·-·   |\n"
        ret += f"|{b[24]} {b[25]} {b[26]}|{b[27]} {b[28]}|{b[29]}"
        ret += f"-----------\n"
    elif gridDimension == 6:
        ret = f"+---+---+\n"
        ret += f"|{boardStr[0:3]}|{boardStr[3:6]}|{boardStr[6]}"
        ret += f"|{boardStr[7:10]}|{boardStr[10:13]}|{boardStr[13]}"
        ret += f"+---+---+\n"
        ret += f"|{boardStr[14:17]}|{boardStr[17:20]}|{boardStr[20]}"
        ret += f"|{boardStr[21:24]}|{boardStr[24:27]}|{boardStr[27]}"
        ret += f"+---+---+\n"
        ret += f"|{boardStr[28:31]}|{boardStr[31:34]}|{boardStr[34]}"
        ret += f"|{boardStr[35:38]}|{boardStr[38:41]}|{boardStr[41]}"
        ret += f"+---+---+\n"
    elif gridDimension == 9:
        ret = f"+---+---+---+\n"
        ret += f"|{boardStr[0:3]}|{boardStr[3:6]}|{boardStr[6:9]}|{boardStr[9]}"
        ret += f"|{boardStr[10:13]}|{boardStr[13:16]}|{boardStr[16:19]}|{boardStr[19]}"
        ret += f"|{boardStr[20:23]}|{boardStr[23:26]}|{boardStr[26:29]}|{boardStr[29]}"
        ret += f"+---+---+---+\n"
        ret += f"|{boardStr[30:33]}|{boardStr[33:36]}|{boardStr[36:39]}|{boardStr[39]}"
        ret += f"|{boardStr[40:43]}|{boardStr[43:46]}|{boardStr[46:49]}|{boardStr[49]}"
        ret += f"|{boardStr[50:53]}|{boardStr[53:56]}|{boardStr[56:59]}|{boardStr[59]}"
        ret += f"+---+---+---+\n"
        ret += f"|{boardStr[60:63]}|{boardStr[63:66]}|{boardStr[66:69]}|{boardStr[69]}"
        ret += f"|{boardStr[70:73]}|{boardStr[73:76]}|{boardStr[76:79]}|{boardStr[79]}"
        ret += f"|{boardStr[80:83]}|{boardStr[83:86]}|{boardStr[86:89]}|{boardStr[89]}"
        ret += f"+---+---+---+\n"
    print(ret)


def checkFullBoard(atomization, cmanager, embedding, gridDimension):
    """
    Checks if the model (given by atomization) describe a complete
    sudoku board and returns a unique identifier for the state of the board.

    Return:
    isFullBoard (bool) : True if the atomization models a full board.
    boardKey    (str)  : Uniquely describe the board.
    """

    N = [{n} for n in embedding["NConstants"]]
    G = set(embedding["GConstants"])
    isFullBoard = True
    boardKey = ""
    for x in range(0, gridDimension):
        for y in range(0, gridDimension):
            isValid = False
            hasN = False
            for n in range(0, gridDimension):
                if lowerOrEqual(N[ixwn(n, x, y, gridDimension)], G, atomization, cmanager):
                    boardKey += f"({x},{y}){n}|"
                    if hasN:
                        isValid = False
                    else:
                        hasN = True
                        isValid = True
            if not isValid:
                isFullBoard = False
    return isFullBoard, boardKey


def describeCurrentBoard(model, embedding, gridDimension):
    """
    Obtain the content of the board in the given model.

    Return:
    Npresent     (List[constants]) : for the given model, constants for numbers that are
                                     present in the board.
    Wpresent     (List[constants]) : for the given model, constants for the absence of numbers
                                     that are present in the board.
    undetermined (List[constants]) : for the given model, cells that are not filled up.

    """

    N = [{n} for n in embedding["NConstants"]]
    W = [{w} for w in embedding["WConstants"]]
    G = set(embedding["GConstants"])
    Npresent = set()
    Wpresent = set()
    undetermined = []
    for x in range(0, gridDimension):
        for y in range(0, gridDimension):
            cellFilled = False
            for n in range(0, gridDimension):
                # Digit n at (x,y) is in the lower segment of G (present in the board).
                if lowerOrEqual(N[ixwn(n, x, y, gridDimension)], G, model.atomization, model.cmanager):  # fmt:skip
                    Npresent |= N[ixwn(n, x, y, gridDimension)]
                    cellFilled = True
                # Non-digit n at (x,y)  is in the lower segment of G  (present in the board).
                if lowerOrEqual(W[ixwn(n, x, y, gridDimension)], G, model.atomization, model.cmanager):  # fmt:skip
                    Wpresent |= W[ixwn(n, x, y, gridDimension)]
            if not cellFilled:
                # Empty cells
                undetermined.append([x, y])

    return Npresent, Wpresent, undetermined


def describeBoardAndExtensions(model, embedding, gridDimension):
    """
    Uses the model to obtain the current board configuration and
    returns a list of duples that makes more likely for the next
    batch to produce an extension of it.

    """

    N = [{n} for n in embedding["NConstants"]]
    W = [{w} for w in embedding["WConstants"]]
    NCMP = embedding["CMPConstants"]
    G = set(embedding["GConstants"])
    ret = []
    Npresent, Wpresent, undetermined = describeCurrentBoard(
        model, embedding, gridDimension
    )
    if len(Npresent) + len(Wpresent) > 0:
        # Construct the term for the current board configuration
        term = embedding["GConstants"] | Npresent | Wpresent

        # A well-formed board should not have any digit (N) and
        #   its complementary no-digit (W) in the same cell
        for c in Npresent:
            nDuple = duple({NCMP[c]}, term, False, 0, model.cmanager)
            ret.append(nDuple)

        # Consider extensions of the current board configuration to try to fill
        #   empty cells
        for x, y in undetermined:
            for n in range(0, gridDimension):
                # This duple may or may not be consistent with
                # the embedding.
                nDuple = duple(
                    W[ixwn(n, x, y, gridDimension)],
                    term | N[ixwn(n, x, y, gridDimension)],
                    False,
                    0,
                    model.cmanager,
                )
                # Hypotheses are enforced only if consistent
                nDuple.hypothesis = True
                ret.append(nDuple)

    return ret


if __name__ == "__main__":
    random.seed(RANDOM_SEED)

    model = aml.Model()

    # --------------------------------------------------------------------
    # load the embedding theory, build constants and duples
    embedding = aml.amldl.load_embedding(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "embeddings", "embedding_Sudoku.py"),
        GRID_DIMENSION,
    )
    CX = embedding["contextConstants"]

    constantsNames = embedding["constantsNames"]
    for name in constantsNames:
        # Add constants to the model's constant manager
        c = model.cmanager.setNewConstantIndexWithName(name)

        # Build the freest model: one atom for every constant
        at = aml.Atom(model.epoch, model.generation, [c])
        model.atomization.append(at)

    # Build duples
    p = embedding["positiveDuples"]
    n = embedding["negativeDuples"]

    # - build positive duples
    pduples = []
    for L, R, region, _ in p:
        pDuple = duple(L, R, True, region, model.cmanager)
        pduples.append(pDuple)

    # - build negative duples
    nduples = []
    for L, R, region, hyp in n:
        nDuple = duple(L, R, False, region, model.cmanager)
        nDuple.hypothesis = hyp
        nduples.append(nDuple)

    if DISPLAY_DUPLES_AT_INITIALIZATION:
        reversedNameDictionary = model.cmanager.getReversedNameDictionary()
        aml.printDuples(pduples, nduples, reversedNameDictionary)

    # --------------------------------------------------------------------

    if COMPUTE_FULL_CROSSING:
        # Use full crossing

        fullLearner = aml.fullCrossingLearner(model)
        fullLearner.params.sortDuples = True  # sort the duples for faster computation
        fullLearner.params.calculateRedundancy = True
        fullLearner.params.removeRepetitions = True

        fullLearner.enforce(pduples)

        if SAVE_ATOMIZATION:
            aml.saveAtomizationOnFileUsingBitarrays(
                model.atomization,
                model.cmanager,
                f"model_sudoku_{GRID_DIMENSION}",
            )
    else:
        # Use sparse crossing

        sparseLearner = aml.sparseCrossingLearner(model)

        reversedNameDictionary = model.cmanager.getReversedNameDictionary()
        aml.printDuples(
            sparseLearner.positiveDuples,
            sparseLearner.negativeDuples,
            reversedNameDictionary,
        )
        sparseLearner.params.storePositives = False
        sparseLearner.params.byQuotient = False
        sparseLearner.params.useReduceIndicators = True
        # sparseLearner.params.simplify_threshold = 1.1
        # sparseLearner.params.ignore_single_const_ucs = False
        # Fractioning of the union model may not be needed
        sparseLearner.params.negativeIndicatorThreshold = -1
        sparseLearner.params.staticConstants = True
        # keep at least one atom for every constant
        sparseLearner.params.enforceSixthAxiom = True


        initial = aml.atomizationCopy(model.atomization)

        boardDict = {}
        fullBoard_count = 0
        rString = ""
        isNewBoard = False
        attempt = 0
        while fullBoard_count < FULL_BOARD_TARGET and attempt < MAX_ATTEMPTS:
            attempt += 1

            # Compute full or sparse crossing
            if COMPUTE_FULL_CROSSING:
                fullLearner.enforce(pduples)
            else:
                nduplesExt = nduples.copy()
                if isNewBoard and not isFullBoard:
                    # Select a subset of atoms
                    model.atomization, _, inconsistent = (
                        aml.selectAtomsFromNegativeDuplesAndExplicit(
                            model.atomization,
                            nduples,
                            [],
                            True,
                            aml.CSegment(CX),
                            sparseLearner.params.verbose,
                        )
                    )

                    # Keep the incomplete board of previous attempt and consider
                    # potential extensions.
                    nex = describeBoardAndExtensions(model, embedding, GRID_DIMENSION)
                    nduplesExt.extend(nex)
                else:
                    #  restart the model atomization to freest model
                    sparseLearner.setAtomization(aml.atomizationCopy(initial))

                sparseLearner.enforce(pduples, nduplesExt)

            # Select a subset of atoms from those that discrimiate the negative duples.
            # Prioritize the use of context constants so they are not discarded.
            selection, _, inconsistent = aml.selectAtomsFromNegativeDuplesAndExplicit(
                model.atomization,
                nduples,
                [],
                True,
                aml.CSegment(CX),
                sparseLearner.params.verbose,
            )

            if inconsistent:
                print("Error: Inconsistent embedding")
                print("The embedding has some logical contradiction.")
                sys.exit(1)

            printGrid(selection, model.cmanager, embedding, GRID_DIMENSION)
            isFullBoard, boardKey = checkFullBoard(selection, model.cmanager, embedding, GRID_DIMENSION)  # fmt:skip

            isNewBoard = False
            if boardKey not in boardDict:
                boardDict[boardKey] = 0
                isNewBoard = True
            boardDict[boardKey] += 1

            # Quick results
            if isFullBoard:
                if isNewBoard:
                    fullBoard_count += 1
                    print("New Full Board Found")
                else:
                    print("Repeated Board")

            if isNewBoard:
                if isFullBoard:
                    rString += "B"  # New full board
                else:
                    rString += "_"  # New incomplete board
            else:
                rString += "."  # Repeated board configuration
            print(rString)
            print(f"Complete boards found: {fullBoard_count}")
            print("Union model size:", len(sparseLearner.unionModel))
            print(f"Attempt {attempt}")
            print()

