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

# File: load_synthetic.py
# Purpose: Synthetic pattern-classification problems for AML, ported from the
#          example/counterexample generators of an earlier AML engine (trainers.py, not
#          in this repository) into the load_*.py loader interface (constants encoding,
#          label constants named after the concept, e.g. Label[vertical]).
#
# Families supported (selected via PROBLEM, with the problem codes of trainers.py):
#   2, 3  -> vertical bars vs. non-vertical-bar noise
#   4, 5  -> same-patch-as-background vs. different-patch-from-background
#   6, 7  -> even vs. odd number of "full" columns (parity)
#
#   PROBLEM  family     concept ("pos")   NOT-concept ("neg")   grid
#   -------  ---------  ----------------  --------------------  ----
#      2     bars       nonvertical       vertical              5
#      3     bars       vertical          nonvertical           5
#      4     samediff   same              different             2 (bg 4)
#      5     samediff   different         same                  3 (bg 6)
#      6     parity     odd               even                  5
#      7     parity     even              odd                   5
#
# Pick one PROBLEM at a time. Whether it trains one concept (e.g. "is a vertical bar")
# or the concept and its complement depends on TRAIN_WITH_COMPLEMENTARY (see LEFT
# encoding below).
#
# RIGHT encoding (per pixel/cell): two constants "[on]"/"[off]" per position, following
# the same convention as load_mnist_discrete.py's PX[r,c][white]/[black] constants.
# For the same-vs-different family, both the small probe grid and the larger background
# grid get their own set of position constants (SM[...] / BG[...]).
#
# LEFT encoding: controlled by TRAIN_WITH_COMPLEMENTARY.
#   - False: a SINGLE concept constant, Label[concept], as in trainers.py.
#     Positive duples pair the concept with patterns that satisfy it
#     (e.g. "is odd"); negative duples pair the SAME concept with patterns that don't
#     (e.g. "is even"). PROBLEM 6 ("is odd") and PROBLEM 7 ("is even") are then two
#     distinct, non-overlapping problems.
#   - True (default): two label constants, Label[<pos>] and Label[<neg>] (e.g. Label[odd] and
#     Label[even]), trained together as a one-vs-rest pair -- each example is a positive
#     duple for its own concept and, at the same time, a negative duple for the other
#     concept (as in load_breast_cancer_wisconsin.py). Under this
#     mode PROBLEM 6 and PROBLEM 7 produce the same dataset.
#
# Exposed to train_aml_model.py:
#   - RANDOM_SEED, ATOM_DIR, EVAL_SAMPLE_POS, EVAL_PERIOD
#   - ITERATIONS_MAX, TRAIN_BATCH_INIT_POS, TRAIN_BATCH_INIT_NEG, TRAIN_FULL_DATASET_AT_BATCH
#   - ENCODING ("constants"), CLASS_VALUES, REGION_FOR_CLASS, LABEL_CONST, CONSTANTS_PER_CLASS
#   - PROBLEM_TAG, PROBLEM_NAME
#   - generateDuples(cmanager) -> (train_pos, train_neg, test_pos, test_neg)

import aml_engine as aml

import numpy as np
import random

# -----------------------------
# Problem selection
# -----------------------------
# Problem codes of trainers.py (see the table above).
PROBLEM = 3

# If False: train a single concept (e.g. "is odd") -- PROBLEM 6 and PROBLEM 7
#   are independent problems.
# If True (default): train the concept AND its complement together as a one-vs-rest pair of classes
#   (e.g. "is odd" vs. "is even" at once) -- PROBLEM 6 and PROBLEM 7 become equivalent.
TRAIN_WITH_COMPLEMENTARY = True

# Number of synthetic examples to generate per split.
#   *_pos -> examples that satisfy the concept (positive duples)
#   *_neg -> examples that do NOT satisfy the concept (negative duples)
SIZES = {
    "train_pos": 200000,
    "train_neg": 200000,
    "test_pos": 1000,
    "test_neg": 1000,
}

# -----------------------------
# Configuration provided to train_aml_model.py
# -----------------------------
RANDOM_SEED = 123456789
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

ITERATIONS_MAX = 9999999999
EVAL_PERIOD = 10
TRAIN_BATCH_INIT_POS = 500
TRAIN_BATCH_INIT_NEG = 500
TRAIN_FULL_DATASET_AT_BATCH = 500

EVAL_SAMPLE_POS = -1  # use the full test set

ATOM_DIR = "models"

ENCODING = "constants"

# Noise level: NOISE_PERCENTAGE=50 => NOISE=0,
# meaning each free ("noisy") pixel/cell is on with probability 1/2.
NOISE_PERCENTAGE = 50  # max is 50
NOISE = int(100 / min(NOISE_PERCENTAGE, 50) - 2)

# -----------------------------
# Per-PROBLEM geometry / class semantics
# -----------------------------
_PROBLEM_CONFIG = {
    2: dict(family="bars",     grid=5, pos="nonvertical", neg="vertical"),
    3: dict(family="bars",     grid=5, pos="vertical",    neg="nonvertical"),
    4: dict(family="samediff", grid=2, lg=4, pos="same",      neg="different"),
    5: dict(family="samediff", grid=3, lg=6, pos="different", neg="same"),
    6: dict(family="parity",   grid=5, pos="odd",  neg="even"),
    7: dict(family="parity",   grid=5, pos="even", neg="odd"),
}

if PROBLEM not in _PROBLEM_CONFIG:
    raise ValueError(f"PROBLEM={PROBLEM} not supported; choose one of {sorted(_PROBLEM_CONFIG)}")

_CFG = _PROBLEM_CONFIG[PROBLEM]
_FAMILY = _CFG["family"]
_GRID = _CFG["grid"]
_LG = _CFG.get("lg")

# Problem tags/names
_mode_tag = "compl" if TRAIN_WITH_COMPLEMENTARY else "concept"
PROBLEM_TAG = f"synthetic_{_FAMILY}_p{PROBLEM}_g{_GRID}_{_mode_tag}"
PROBLEM_NAME = (
    f"Synthetic {_FAMILY} problem (PROBLEM {PROBLEM}); "
    f"concept={_CFG['pos']} complement={_CFG['neg']}; grid={_GRID}"
    + (f", background={_LG}" if _LG else "")
    + (f"; TRAIN_WITH_COMPLEMENTARY={TRAIN_WITH_COMPLEMENTARY}")
)

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
if TRAIN_WITH_COMPLEMENTARY:
    CLASS_VALUES = [_CFG["neg"], _CFG["pos"]]   # e.g. ["even", "odd"]
else:
    CLASS_VALUES = [_CFG["pos"]]                # e.g. ["odd"]  (single concept)
REGION_FOR_CLASS = {c: 1 + i for i, c in enumerate(CLASS_VALUES)}
LABEL_CONST = {}                      # filled in generateDuples
CONSTANTS_PER_CLASS = {}              # unused (chains-only field)

# -----------------------------
# Pattern generators (pure Python, the logic of trainers.py)
# -----------------------------

def _vertical_bar_pixels(size, noise):
    """One column fully on; every other cell on independently with prob 1/(2+noise)."""
    on = set()
    column = random.randint(0, size - 1)
    for r in range(size):
        for c in range(size):
            if c == column:
                on.add((r, c))
            elif random.randint(0, 1 + noise) == 0:
                on.add((r, c))
    return on


def _non_vertical_bar_pixels(size, noise):
    """Independent noise, resampled until no column happens to be fully on."""
    while True:
        on = set()
        for r in range(size):
            for c in range(size):
                if random.randint(0, 1 + noise) == 0:
                    on.add((r, c))
        has_full_column = any(
            all((r, c) in on for r in range(size)) for c in range(size)
        )
        if not has_full_column:
            return on


def _create_parity_background(size, columns, noise):
    """Force `columns` fully on, fill the rest with noise, and reject accidental
    extra fully-on columns outside the requested set."""
    while True:
        grid = [[0] * size for _ in range(size)]
        for r in range(size):
            for c in range(size):
                if c in columns:
                    grid[r][c] = 1
                else:
                    grid[r][c] = 1 if random.randint(0, 1 + noise) == 0 else 0
        extra_full_column = any(
            (c not in columns) and all(grid[r][c] == 1 for r in range(size))
            for c in range(size)
        )
        if not extra_full_column:
            return grid


def _parity_pixels(size, noise, want_even):
    """Pick a random set of "forced-on" columns whose count has the requested
    parity, then render a background around it."""
    while True:
        columns = []
        average_lines = 1 + (random.randint(0, 10000) % max(size - 1, 1))
        for c in range(size):
            if random.randint(0, 1000) % size < average_lines:
                columns.append(c)
        if (len(columns) % 2 == 0) == want_even:
            break
    grid = _create_parity_background(size, columns, noise)
    return {(r, c) for r in range(size) for c in range(size) if grid[r][c] == 1}


def _same_image_pixels(small, large, noise):
    """Place the small probe grid at a random block-aligned offset inside the
    background and copy its bits exactly there; independent noise elsewhere."""
    location_dim = large // small
    dx = random.randint(0, location_dim - 1) * small
    dy = random.randint(0, location_dim - 1) * small

    small_on = set()
    bg_on = set()
    covered = set()
    for r in range(small):
        for c in range(small):
            bit = 1 if random.randint(0, 1 + noise) == 0 else 0
            covered.add((r + dx, c + dy))
            if bit:
                small_on.add((r, c))
                bg_on.add((r + dx, c + dy))

    for rr in range(large):
        for cc in range(large):
            if (rr, cc) in covered:
                continue
            if random.randint(0, 1 + noise) == 0:
                bg_on.add((rr, cc))

    return small_on, bg_on


def _different_image_pixels(small, large, noise):
    """Random small probe grid, then a background regenerated until the probe
    pattern does not appear at any block-aligned offset."""
    small_grid = [[0] * small for _ in range(small)]
    small_on = set()
    for r in range(small):
        for c in range(small):
            bit = 1 if random.randint(0, 1 + noise) == 0 else 0
            small_grid[r][c] = bit
            if bit:
                small_on.add((r, c))

    location_dim = large // small
    while True:
        bg_grid = [
            [1 if random.randint(0, 1 + noise) == 0 else 0 for _ in range(large)]
            for _ in range(large)
        ]
        matched = False
        for dx in range(location_dim):
            for dy in range(location_dim):
                if all(
                    small_grid[r][c] == bg_grid[r + dx * small][c + dy * small]
                    for r in range(small)
                    for c in range(small)
                ):
                    matched = True
                    break
            if matched:
                break
        if not matched:
            bg_on = {(rr, cc) for rr in range(large) for cc in range(large) if bg_grid[rr][cc] == 1}
            return small_on, bg_on


def _generate_pattern(tag):
    if _FAMILY == "bars":
        if tag == "vertical":
            return _vertical_bar_pixels(_GRID, NOISE)
        if tag == "nonvertical":
            return _non_vertical_bar_pixels(_GRID, NOISE)
    elif _FAMILY == "parity":
        if tag == "odd":
            return _parity_pixels(_GRID, NOISE, want_even=False)
        if tag == "even":
            return _parity_pixels(_GRID, NOISE, want_even=True)
    elif _FAMILY == "samediff":
        if tag == "same":
            return _same_image_pixels(_GRID, _LG, NOISE)
        if tag == "different":
            return _different_image_pixels(_GRID, _LG, NOISE)
    raise ValueError(f"Unknown pattern tag '{tag}' for family '{_FAMILY}'")


# -----------------------------
# AML helpers
# -----------------------------
def getOrSetConstantIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewConstantIndexWithName(name)


# -----------------------------
# Duple generation
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    print(f"PROBLEM={PROBLEM} ({PROBLEM_NAME})")
    print(f"SIZES={SIZES}")

    # LEFT: label constant(s)
    if TRAIN_WITH_COMPLEMENTARY:
        LABEL_CONST = {
            _CFG["pos"]: getOrSetConstantIndex(cmanager, f"Label[{_CFG['pos']}]"),
            _CFG["neg"]: getOrSetConstantIndex(cmanager, f"Label[{_CFG['neg']}]"),
        }
        left_c = {tag: aml.LCS([idx], cmanager) for tag, idx in LABEL_CONST.items()}
    else:
        LABEL_CONST = {_CFG["pos"]: getOrSetConstantIndex(cmanager, f"Label[{_CFG['pos']}]")}
        left_c = {_CFG["pos"]: aml.LCS([LABEL_CONST[_CFG["pos"]]], cmanager)}

    # RIGHT: position constants
    if _FAMILY in ("bars", "parity"):
        pos_const = {}
        for r in range(_GRID):
            for c in range(_GRID):
                pos_const[(r, c, "on")] = getOrSetConstantIndex(cmanager, f"PX[{r},{c}][on]")
        for r in range(_GRID):
            for c in range(_GRID):
                pos_const[(r, c, "off")] = getOrSetConstantIndex(cmanager, f"PX[{r},{c}][off]")

        def right_terms(pattern):
            on_set = pattern
            terms = []
            for r in range(_GRID):
                for c in range(_GRID):
                    state = "on" if (r, c) in on_set else "off"
                    terms.append(pos_const[(r, c, state)])
            return terms

    else:  # samediff
        sm_const = {}
        for r in range(_GRID):
            for c in range(_GRID):
                sm_const[(r, c, "on")] = getOrSetConstantIndex(cmanager, f"SM[{r},{c}][on]")
        for r in range(_GRID):
            for c in range(_GRID):
                sm_const[(r, c, "off")] = getOrSetConstantIndex(cmanager, f"SM[{r},{c}][off]")

        bg_const = {}
        for r in range(_LG):
            for c in range(_LG):
                bg_const[(r, c, "on")] = getOrSetConstantIndex(cmanager, f"BG[{r},{c}][on]")
        for r in range(_LG):
            for c in range(_LG):
                bg_const[(r, c, "off")] = getOrSetConstantIndex(cmanager, f"BG[{r},{c}][off]")

        def right_terms(pattern):
            small_on, bg_on = pattern
            terms = []
            for r in range(_GRID):
                for c in range(_GRID):
                    state = "on" if (r, c) in small_on else "off"
                    terms.append(sm_const[(r, c, state)])
            for r in range(_LG):
                for c in range(_LG):
                    state = "on" if (r, c) in bg_on else "off"
                    terms.append(bg_const[(r, c, state)])
            return terms

    def build_split(n_pos, n_neg, tag=""):
        out_pos = []
        out_neg = []
        total = n_pos + n_neg
        seen = 0

        if TRAIN_WITH_COMPLEMENTARY:
            # Two classes trained together: each example is a positive duple for its
            # own concept and a negative duple for the other (one-vs-rest pair).
            for idx in range(n_pos):
                pattern = _generate_pattern(_CFG["pos"])
                right_lcs = aml.LCS(right_terms(pattern), cmanager)

                pDuple = aml.Duple(left_c[_CFG["pos"]], right_lcs, True, 0, REGION_FOR_CLASS[_CFG["pos"]])
                pDuple.weight = 1.0

                nDuple = aml.Duple(left_c[_CFG["neg"]], right_lcs, False, 0, REGION_FOR_CLASS[_CFG["neg"]])
                nDuple.hypothesis = True
                pDuple.n = [nDuple]

                out_pos.append(pDuple)
                seen += 1
                if seen % 500 == 0:
                    print(f"  {tag}: {seen}/{total}", end="\r", flush=True)

            for idx in range(n_neg):
                pattern = _generate_pattern(_CFG["neg"])
                right_lcs = aml.LCS(right_terms(pattern), cmanager)

                pDuple = aml.Duple(left_c[_CFG["neg"]], right_lcs, True, 0, REGION_FOR_CLASS[_CFG["neg"]])
                pDuple.weight = 1.0

                nDuple = aml.Duple(left_c[_CFG["pos"]], right_lcs, False, 0, REGION_FOR_CLASS[_CFG["pos"]])
                nDuple.hypothesis = True
                pDuple.n = [nDuple]

                out_pos.append(pDuple)
                seen += 1
                if seen % 500 == 0:
                    print(f"  {tag}: {seen}/{total}", end="\r", flush=True)

            print()
            out_neg = [n for p in out_pos for n in p.n]
            return out_pos, out_neg

        # Single concept: positives satisfy it, negatives (independently generated) don't.
        concept = left_c[_CFG["pos"]]
        region = REGION_FOR_CLASS[_CFG["pos"]]

        if n_pos == 0:
            raise ValueError(
                f"SIZES['{tag}_pos'] must be > 0: the trainer reads negatives off "
                f"pDuple.n, so every negative needs at least one positive to attach to."
            )

        for idx in range(n_pos):
            pattern = _generate_pattern(_CFG["pos"])
            right_lcs = aml.LCS(right_terms(pattern), cmanager)

            pDuple = aml.Duple(concept, right_lcs, True, 0, region)
            pDuple.weight = 1.0
            pDuple.n = []  # negatives attached below
            out_pos.append(pDuple)

            seen += 1
            if seen % 500 == 0:
                print(f"  {tag}: {seen}/{total}", end="\r", flush=True)

        for idx in range(n_neg):
            pattern = _generate_pattern(_CFG["neg"])
            right_lcs = aml.LCS(right_terms(pattern), cmanager)

            nDuple = aml.Duple(concept, right_lcs, False, 0, region)
            nDuple.weight = 1.0

            # Negatives aren't tied to a specific positive example here (they're
            # independently generated "not-concept" patterns), so distribute them
            # round-robin across the positives' .n lists -- every positive must carry
            # an .n list for the trainer (it does nbatch.extend(pDuple.n)).
            out_pos[idx % n_pos].n.append(nDuple)
            out_neg.append(nDuple)

            seen += 1
            if seen % 500 == 0:
                print(f"  {tag}: {seen}/{total}", end="\r", flush=True)

        print()
        return out_pos, out_neg

    print("Building training duples...")
    train_pos, train_neg = build_split(SIZES["train_pos"], SIZES["train_neg"], tag="train")
    print("Building test duples...")
    test_pos, test_neg = build_split(SIZES["test_pos"], SIZES["test_neg"], tag="test")

    return train_pos, train_neg, test_pos, test_neg
