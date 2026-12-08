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

# File: train_aml_model.py
# Purpose: Problem-agnostic AML runner.
# - Imports a loader module that provides generateDuples(...) and all needed parameters/metadata.
# - Trains with batches, periodically evaluates, and saves atomizations.

import time
import random
import sys, os
import importlib

# aml_engine is in the parent folder of examples/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aml_engine as aml

# Colors
cOrange = "\u001b[33m"
cGreen = "\u001b[36m"
cReset = "\u001b[0m"

start = time.time_ns()

# --- Loader selection ---
# python train_aml_model.py xyz  uses the loader loaders/load_xyz.py.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOADER_DIR = os.path.join(SCRIPT_DIR, "loaders")
if len(sys.argv) < 2:
    sys.exit("Usage: python train_aml_model.py <problem>   (uses loaders/load_<problem>.py)")
PROBLEM = (sys.argv[1]).strip().lower()


def available_loaders():
    """Problems that have a loader file in LOADER_DIR."""
    return sorted(f[len("load_"):-len(".py")] for f in os.listdir(LOADER_DIR)
                  if f.startswith("load_") and f.endswith(".py"))


def select_loader(problem_key):
    key = str(problem_key).strip().lower()
    module_name = f"load_{key}"
    if not os.path.isfile(os.path.join(LOADER_DIR, module_name + ".py")):
        sys.exit(
            f"No loader for problem '{problem_key}': {module_name}.py not found in {LOADER_DIR}.\n"
            "Available problems: " + ", ".join(available_loaders())
        )
    # Import from the loader folder, whatever the working directory
    if LOADER_DIR not in sys.path:
        sys.path.insert(0, LOADER_DIR)
    mod = importlib.import_module(module_name)
    pname = getattr(mod, "PROBLEM_NAME", None)
    print(f"Using loader: {mod.__name__}" + (f"  |  {pname}" if pname else ""))
    return mod

# Import the chosen loader module as `loader`
loader = select_loader(PROBLEM)
# --- End loader selection ---

# -----------------------------
# Generic selection heuristic over per-class LAS (fewest misses)
# -----------------------------
def selectClass(wR, classToClassLAS):
    minsize = float("inf")
    selected = -1
    for d, dlas in enumerate(classToClassLAS):
        if dlas is not None:
            disc = dlas - wR.las
            discsize = len(disc)
            if discsize < minsize:
                selected = d
                minsize = discsize
    return selected

# -----------------------------
# Generic selection heuristic to selct positive or egative (fewest misses)
# -----------------------------
def planeEvaluation(duple):
    minsize = float("inf")
    dif = len(duple.wL.las - duple.wR.las)
    for nDuple in duple.n:
        if len(nDuple.wL.las - nDuple.wR.las) <= dif:
            return False
    return True

# -----------------------------
# Build per-class Lower Atomic Segment according to encoding
# -----------------------------
def get_class_to_LAS(las):
    # Build per-class LAS according to encoding
    if loader.ENCODING == "constants":
        classToClassLAS = [
            las[loader.LABEL_CONST[q]] if (q in loader.LABEL_CONST and loader.LABEL_CONST[q] in las) else None
            for q in loader.CLASS_VALUES
        ]
    elif loader.ENCODING == "chains":
        classToClassLAS = [None for _ in loader.CLASS_VALUES]
        for i, q in enumerate(loader.CLASS_VALUES):
            if q in loader.CONSTANTS_PER_CLASS:
                for c in loader.CONSTANTS_PER_CLASS[q]:
                    if c in las:
                        if classToClassLAS[i] is None:
                            classToClassLAS[i] = las[c].copy()
                        else:
                            classToClassLAS[i] |= las[c]
    else:
        raise ValueError("Invalid loader ENCODING (must be constants or chains)")

    return classToClassLAS

# -----------------------------
# Generic evaluation (per region + confusion matrix)
# -----------------------------
def test_eval(cmanager, test_duples, test_pduples, las):
    K = len(loader.CLASS_VALUES)

    # Per-region union-model metric (indicator-only)
    balance = K - 1 if K > 1 else 1
    averageUnionModelError = 0.0
    for q in loader.CLASS_VALUES:
        duple = loader.REGION_FOR_CLASS[q]
        (strTestResultOnUnionModel,
         testResultOnUnionModel,
         misses) = aml.evaluateUsingUnionModel(test_duples, balance, duple)
        averageUnionModelError += testResultOnUnionModel
        print(f"class {q} (region {duple}) -> {strTestResultOnUnionModel}")
    if K > 0:
        averageUnionModelError /= K
    print(f"{cGreen}average error:{cReset}", averageUnionModelError)

    corrects = 0
    incorrects = 0
    cm = [[0]*K for _ in range(K)]
    if K > 1:
        # Get per-class LAS according to encoding
        classToClassLAS = get_class_to_LAS(las)

        # Confusion matrix
        for duple in test_pduples:
            assert duple.positive
            true_idx = duple.region - 1
            pred_idx = selectClass(duple.wR, classToClassLAS)
            if true_idx == pred_idx:
                corrects += 1
            else:
                incorrects += 1
            if 0 <= true_idx < K and 0 <= pred_idx < K:
                cm[true_idx][pred_idx] += 1

        print(f"{cGreen}corrects:{cReset}", corrects, f"{cGreen}incorrects:{cReset}", incorrects)
        classificationError = incorrects / (corrects + incorrects + 1e-12)
        print(f"{cGreen}error:{cReset}", classificationError)
    else:
        # Plane evaluation
        for duple in test_pduples:
            assert duple.positive
            if planeEvaluation(duple):
                corrects += 1
            else:
                incorrects += 1

        print(f"{cGreen}corrects:{cReset}", corrects, f"{cGreen}incorrects:{cReset}", incorrects)
        classificationError = incorrects / (corrects + incorrects + 1e-12)
        print(f"{cGreen}error:{cReset}", classificationError)
        cm = [[corrects, incorrects]]

    for row in cm:
        print(f"{cOrange}", row, f"{cReset}")

    print(f"Testing: {(time.time_ns() - start)/1_000_000_000:.3f}s")
    return classificationError

# -----------------------------
# Generic training loop
# -----------------------------
def train(model, sparseLearner, training_set_pos, training_set_neg, test_set_pos, test_set_neg):
    classificationError = -1

    ipBatchSize = loader.TRAIN_BATCH_INIT_POS
    inBatchSize = loader.TRAIN_BATCH_INIT_NEG
    fpBatchSize = len(training_set_pos)
    fnBatchSize = len(training_set_neg)
    fullDatasetAtBatch = loader.TRAIN_FULL_DATASET_AT_BATCH

    pStatic_set = [duple for duple in training_set_pos if duple.region == 0]
    nStatic_set = [duple for duple in training_set_neg if duple.region == 0]

    for batch in range(loader.ITERATIONS_MAX):
        pbatch_size = int(min(ipBatchSize + batch * (fpBatchSize - ipBatchSize) / fullDatasetAtBatch, 2 * fpBatchSize))
        nbatch_size = int(min(inBatchSize + batch * (fnBatchSize - inBatchSize) / fullDatasetAtBatch, int(0.75 * fnBatchSize)))

        # Positives
        pbatch = random.sample(training_set_pos, k=min(pbatch_size, len(training_set_pos)))

        # Negatives: prioritize attached negatives, top up from pool
        nbatch = []
        for pDuple in pbatch:
            if len(nbatch) < nbatch_size:
                nbatch.extend(pDuple.n)
        if len(nbatch) < nbatch_size:
            nbatch.extend(random.sample(training_set_neg, k=max(0, nbatch_size - len(nbatch))))

        pbatch.extend(pStatic_set)
        nbatch.extend(nStatic_set)

        t0 = time.time_ns()
        sparseLearner.enforce(pbatch, nbatch)
        print(f"Enforce: {(time.time_ns() - t0)/1_000_000_000:.3f}s")

        if batch % loader.EVAL_PERIOD == 0 and batch != 0:
            if loader.EVAL_SAMPLE_POS == -1:
                test_pduples = test_set_pos.copy()
            else:
                test_pduples = random.sample(test_set_pos, k=min(loader.EVAL_SAMPLE_POS, len(test_set_pos)))

            print("<Calculate test space...", end="", flush=True)
            target = sparseLearner.lastUnionModel
            target = [at for at in target if not at.isSizeOne()]

            test_duples = test_pduples.copy()
            for duple in test_pduples:  
                test_duples.extend(duple.n)

            testSpace = aml.termSpace()
            labelConstants = aml.CSegment()
            for duple in test_duples:
                duple.wL = testSpace.add(duple.L)
                duple.wR = testSpace.add(duple.R)
                labelConstants |= duple.L

            testSpace.calculateLowerAtomicSegments(target)
            print("computing las for ", len(labelConstants), " constants")
            las = aml.calculateLowerAtomicSegment(target, labelConstants, asPositionTrueAsObjectFalse=True)

            classificationError = test_eval(model.cmanager, test_duples, test_pduples, las)

            try:
                os.makedirs(loader.ATOM_DIR, exist_ok=True)
                name = f"{loader.PROBLEM_TAG}_"
                aml.saveAtomizationOnFileUsingBitarrays(
                    [at for at in sparseLearner.lastUnionModel if not at.isSizeOne()],
                    model.cmanager,
                    os.path.join(loader.ATOM_DIR, name + str(loader.RANDOM_SEED) + "_B" + str(batch))
                )
                print(f"{cGreen}Saved atomization.{cReset}")
            except Exception as e:
                print("Warning: could not save atomization:", e)

        print(
            f"{cOrange}GENERATION:{cReset}",
            f"{cOrange}{batch}{cReset}",
            f"seen ( {sparseLearner.vars.pcount} , {sparseLearner.vars.ncount} )",
            f"EPOCH: {model.epoch}",
            f"batchSize( {int(len(pbatch))} , {int(len(nbatch))} )",
            f"classificationError: {classificationError}",
            f"   unionModel: {len(sparseLearner.unionModel)}"
            f"( {len([at for at in sparseLearner.unionModel if not at.isSizeOne()])} )",
        )
        print(loader.PROBLEM_NAME)
        print()

# -----------------------------
# Main
# -----------------------------
if __name__ == "__main__":
    print(f"{(time.time_ns() - start)/1_000_000_000:.3f}s")

    model = aml.Model()

    sparseLearner = aml.sparseCrossingLearner(model)
    sparseLearner.params.useReduceIndicators = True
    sparseLearner.params.staticConstants = True

    training_set_pos, training_set_neg, test_set_pos, test_set_neg = loader.generateDuples(model.cmanager)

    train(model, sparseLearner, training_set_pos, training_set_neg, test_set_pos, test_set_neg)