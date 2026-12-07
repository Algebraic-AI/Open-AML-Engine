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

# File: load_breast_cancer_wisconsin.py
# Purpose: UCI Breast Cancer Wisconsin (Diagnostic) loader for AML.
# - Dataset: https://archive.ics.uci.edu/dataset/17/breast+cancer+wisconsin+(diagnostic)
#   Direct ZIP: https://archive.ics.uci.edu/static/public/17/breast+cancer+wisconsin+(diagnostic).zip
#   Data file inside: wdbc.data (no header), wdbc.names (docs)
# - RIGHT: 30 numeric features -> ge/le chains scaled to [0,1].
#   - Missing values: emit per-feature F[<feature>][undef] constant and skip chains for that feature.
# - LEFT: binary label constants Label[M], Label[B] with region 1=M, 2=B.
# - Split: seeded 80/20 random split (no official test split).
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
import os
import csv
import zipfile
from urllib.request import urlretrieve
from urllib.error import URLError, HTTPError

# -----------------------------
# Configuration provided to train_aml_model.py
# -----------------------------
RANDOM_SEED = 123456789
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# Training loop parameters (as requested)
ITERATIONS_MAX = 9999999999
EVAL_PERIOD = 25
TRAIN_BATCH_INIT_POS = 20
TRAIN_BATCH_INIT_NEG = 20
TRAIN_FULL_DATASET_AT_BATCH = 150

# Evaluation sampling
EVAL_SAMPLE_POS = -1 # USe the full test set

# IO
DATA_DIR = "wdbc_data"
ATOM_DIR = "models"

# LEFT-side encoding
ENCODING = "constants"

# Split
TEST_RATIO = 0.2  # 20% test split

# Feature handling
ADD_CONSTANTS_FOR_UNDEFINED = True  # emit F[feat][undef] and skip chains if missing
NUMERIC_FEATURES_LOG = []           # no logs

# Problem tags/names
_undef_desc = "with per-feature [undef] constants" if ADD_CONSTANTS_FOR_UNDEFINED else "skipping undefined feature terms"
PROBLEM_TAG = "wdbc_constants_nolog_undef"
PROBLEM_NAME = f"Breast Cancer Wisconsin (Diagnostic), constants on left; numeric chains on right; {_undef_desc}; split {int(TEST_RATIO*100)}% test"

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
CLASS_VALUES = ["M", "B"]      # region 1=M, 2=B
REGION_FOR_CLASS = {c: 1 + i for i, c in enumerate(CLASS_VALUES)}
LABEL_CONST = {}               # filled in generateDuples
CONSTANTS_PER_CLASS = {}       # unused (chains-only field)

# -----------------------------
# Utilities
# -----------------------------
def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)

def _download(url, dest_path):
    print(f"Downloading {url} -> {dest_path}")
    urlretrieve(url, dest_path)

def _try_download(url, dest_path):
    try:
        _download(url, dest_path)
        return True
    except (URLError, HTTPError) as e:
        print(f"Warning: failed to download from {url}: {e}")
        return False

def _to_float_safe(v):
    try:
        return float(v)
    except Exception:
        return float("nan")

def _is_finite(x):
    return np.isfinite(x)

def _split_train_test(rows, test_ratio, seed=RANDOM_SEED):
    idxs = list(range(len(rows)))
    random.Random(seed).shuffle(idxs)
    test_size = int(len(rows) * test_ratio)
    test_idxs = set(idxs[:test_size])
    train_rows, test_rows = [], []
    for i, row in enumerate(rows):
        (test_rows if i in test_idxs else train_rows).append(row)
    return train_rows, test_rows

def _compute_numeric_scalers(train_rows, num_cols, log_set):
    # Returns dict: feature -> (use_log, minv, maxv)
    values = {f: [] for f in num_cols}
    for row in train_rows:
        for f in num_cols:
            x = _to_float_safe(row.get(f, ""))
            if _is_finite(x):
                if f in log_set:
                    x = np.log1p(max(0.0, x))
                values[f].append(x)
    scalers = {}
    for f, arr in values.items():
        if len(arr) == 0:
            scalers[f] = (f in log_set, 0.0, 1.0)
            continue
        amin = float(np.min(arr))
        amax = float(np.max(arr))
        if not _is_finite(amin): amin = 0.0
        if not _is_finite(amax): amax = 1.0
        if abs(amax - amin) < 1e-12:
            amax = amin + 1.0
        scalers[f] = (f in log_set, amin, amax)
    return scalers

def _scale_value(x, use_log, amin, amax):
    if not _is_finite(x):
        return 0.0
    if use_log:
        x = np.log1p(max(0.0, x))
    if x < amin: x = amin
    if x > amax: x = amax
    denom = (amax - amin) if (amax > amin) else 1.0
    return (x - amin) / denom

def getOrSetConstantIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewConstantIndexWithName(name)

def getOrSetChainIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewChainIndexWithName(name)

# -----------------------------
# Download and extract (Diagnostic variant only)
# -----------------------------
UCI_ZIP = {
    "filename": "wdbc.zip",
    "url": "https://archive.ics.uci.edu/static/public/17/breast+cancer+wisconsin+diagnostic.zip",
}

def _ensure_wdbc_data():
    _ensure_dir(DATA_DIR)
    zip_path = os.path.join(DATA_DIR, UCI_ZIP["filename"])
    if not os.path.exists(zip_path) or os.path.getsize(zip_path) == 0:
        if not _try_download(UCI_ZIP["url"], zip_path):
            raise RuntimeError("Failed to download WDBC ZIP.")

    # Extract wdbc.data into DATA_DIR
    data_path = None
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            target_name = None
            for name in zf.namelist():
                if os.path.basename(name).lower() == "wdbc.data":
                    target_name = name
                    break
            if target_name is None:
                raise RuntimeError("wdbc.data not found inside ZIP.")
            zf.extract(target_name, DATA_DIR)
            extracted = os.path.join(DATA_DIR, target_name)
            data_path = os.path.join(DATA_DIR, "wdbc.data")
            if extracted != data_path:
                os.replace(extracted, data_path)
    except zipfile.BadZipFile:
        raise RuntimeError("Corrupted ZIP file. Delete and retry.")
    return data_path

# -----------------------------
# Canonical header for WDBC (no header in file)
# -----------------------------
ID_COL = "ID"
TARGET_COL = "diagnosis"

FEATURES = [
    # mean
    "radius_mean", "texture_mean", "perimeter_mean", "area_mean", "smoothness_mean",
    "compactness_mean", "concavity_mean", "concave_points_mean", "symmetry_mean", "fractal_dimension_mean",
    # se
    "radius_se", "texture_se", "perimeter_se", "area_se", "smoothness_se",
    "compactness_se", "concavity_se", "concave_points_se", "symmetry_se", "fractal_dimension_se",
    # worst
    "radius_worst", "texture_worst", "perimeter_worst", "area_worst", "smoothness_worst",
    "compactness_worst", "concavity_worst", "concave_points_worst", "symmetry_worst", "fractal_dimension_worst",
]

CANONICAL_HEADER = [ID_COL, TARGET_COL] + FEATURES

# -----------------------------
# Reading wdbc.data
# -----------------------------
def _read_wdbc(path):
    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter=",", quotechar='"', skipinitialspace=True)
        for rec in reader:
            if not rec or all((str(c).strip() == "" for c in rec)):
                continue
            # Expect 32 fields: ID, diagnosis, 30 features
            if len(rec) < 32:
                # pad if needed (defensive)
                rec = rec + [""] * (32 - len(rec))
            elif len(rec) > 32:
                rec = rec[:32]
            d = {CANONICAL_HEADER[i]: rec[i].strip() for i in range(32)}
            rows.append(d)
    return CANONICAL_HEADER, rows

# -----------------------------
# Duple generation
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    data_path = _ensure_wdbc_data()
    header, rows = _read_wdbc(data_path)
    print(f"Loaded WDBC with {len(rows)} rows from {data_path}")

    numeric_features = FEATURES  # all 30 numeric
    log_set = set(NUMERIC_FEATURES_LOG)  # empty (no log)

    # Split
    train_rows, test_rows = _split_train_test(rows, TEST_RATIO, seed=RANDOM_SEED)

    # Numeric scalers from training only
    scalers = _compute_numeric_scalers(train_rows, numeric_features, log_set)

    # LEFT: label constants
    LABEL_CONST = {c: getOrSetConstantIndex(cmanager, f"Label[{c}]") for c in CLASS_VALUES}
    left_seg = {c: aml.LCS([LABEL_CONST[c]], cmanager) for c in CLASS_VALUES}

    # RIGHT: chains for numeric features
    chain_idx = {}
    for f in numeric_features:
        chain_idx[(f, "ge")] = getOrSetChainIndex(cmanager, f"F[{f}][ge]")
        chain_idx[(f, "le")] = getOrSetChainIndex(cmanager, f"F[{f}][le]")

    # RIGHT: per-feature undefined constants (if configured)
    undef_const = {}
    if ADD_CONSTANTS_FOR_UNDEFINED:
        for f in numeric_features:
            undef_const[f] = getOrSetConstantIndex(cmanager, f"F[{f}][undef]")

    def build_duples(_rows):
        out = []
        for idx, row in enumerate(_rows):
            # RIGHT side
            right_terms = []
            for f in numeric_features:
                x = _to_float_safe(row.get(f, ""))
                if (not _is_finite(x)) or (str(row.get(f, "")).strip() == ""):
                    if ADD_CONSTANTS_FOR_UNDEFINED:
                        right_terms.append(undef_const[f])
                    # else skip term
                    continue
                use_log, amin, amax = scalers.get(f, (f in log_set, 0.0, 1.0))
                v = float(_scale_value(x, use_log, amin, amax))
                right_terms.append((chain_idx[(f, "ge")],  v))
                right_terms.append((chain_idx[(f, "le")], -v))

            right_lcs = aml.LCS(right_terms, cmanager)

            # Label and ID
            y_raw = str(row.get(TARGET_COL, "")).strip().upper()
            if y_raw not in ("M", "B"):
                continue
            left = left_seg[y_raw]
            reg = REGION_FOR_CLASS[y_raw]

            pDuple = aml.Duple(left, right_lcs, True, 0, reg)
            # Use source ID if available; else the local index
            try:
                pDuple.idx = int(float(row.get(ID_COL, idx)))
            except Exception:
                pDuple.idx = idx
            pDuple.weight = 1.0

            other = "B" if y_raw == "M" else "M"
            nDuple = aml.Duple(left_seg[other], right_lcs, False, 0, REGION_FOR_CLASS[other])
            nDuple.hypothesis = True
            pDuple.n = [nDuple]

            out.append(pDuple)

            if idx % 500 == 0 and idx > 0:
                print(f"{idx}/{len(_rows)}", end="\r", flush=True)

        return out

    print("Building training duples...")
    train_pos = build_duples(train_rows)
    print("\nBuilding test duples...")
    test_pos = build_duples(test_rows)

    train_neg = [n for p in train_pos for n in p.n]
    test_neg  = [n for p in test_pos for n in p.n]

    # Save test indices for reproducibility
    with open(f"test_set_index_WDBC_SEED_{RANDOM_SEED}.txt", "w") as f:
        for p in test_pos:
            f.write(f"{p.idx}\n")

    return train_pos, train_neg, test_pos, test_neg
