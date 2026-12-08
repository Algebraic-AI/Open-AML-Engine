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

# File: load_covertype.py
# Purpose: UCI Covertype (Forest CoverType) loader for AML.
# - Dataset: https://archive.ics.uci.edu/dataset/31/covertype
#   Direct ZIP: https://archive.ics.uci.edu/static/public/31/covertype.zip
#   Data inside ZIP: covtype.data.gz (54 features + label), covtype.info
# - Task: 7-class classification (labels 1..7)
# - LEFT: Label[1]..Label[7] (region k == class k)
# - RIGHT:
#   - Numeric 10 features -> F[feat][ge/le] chains scaled to [0,1] from train-only min/max
#   - Binary 4 + 40 indicators -> constants when 1 (no [undef] constants)
# - Split: stratified 80/20 with seed 123456789 (no official split)
# - Negatives: one-vs-rest (each positive duple gets 6 negatives, one per other class)

import aml_engine as aml

import numpy as np
import random
import os
import zipfile
import gzip
from urllib.request import urlretrieve
from urllib.error import URLError, HTTPError

# -----------------------------
# Configuration provided to train_aml_model.py
# -----------------------------
RANDOM_SEED = 123456789
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# Training loop parameters (large dataset)
ITERATIONS_MAX = 9999999999
EVAL_PERIOD = 25
TRAIN_BATCH_INIT_POS = 100
TRAIN_BATCH_INIT_NEG = 100
TRAIN_FULL_DATASET_AT_BATCH = 4000

# Evaluation sampling
EVAL_SAMPLE_POS = -1 # USe the full test set

# IO
DATA_DIR = "covertype_data"
ATOM_DIR = "models"

# Encoding
ENCODING = "constants"

# Split
TEST_RATIO = 0.2  # 20% test split (stratified)

# Feature handling
ADD_CONSTANTS_FOR_UNDEFINED = False  # no [undef] constants for this dataset
NUMERIC_FEATURES_LOG = []            # no logs

# Quick-test toggle (cap test size for faster iterations)
ENABLE_QUICK_TEST = False
QUICK_TEST_MAX_TEST_ITEMS = 1000

# Problem tags/names
PROBLEM_TAG = "covertype_multiclass_ovr_constants_binright_nolog"
PROBLEM_NAME = (
    "Covertype (7-class): LEFT constants per class; RIGHT numeric chains + binary constants; "
    "one-vs-rest negatives; stratified 80/20 split"
)

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
CLASS_VALUES = [str(k) for k in range(1, 8)]  # "1".."7"
REGION_FOR_CLASS = {c: int(c) for c in CLASS_VALUES}
LABEL_CONST = {}
CONSTANTS_PER_CLASS = {}  # unused

# -----------------------------
# Feature definitions
# -----------------------------
TARGET_COL = "Cover_Type"
ROW_COL = "_row"  # line of covtype.data, not a feature

NUMERIC_FEATURES = [
    "Elevation",
    "Aspect",
    "Slope",
    "Horizontal_Distance_To_Hydrology",
    "Vertical_Distance_To_Hydrology",
    "Horizontal_Distance_To_Roadways",
    "Hillshade_9am",
    "Hillshade_Noon",
    "Hillshade_3pm",
    "Horizontal_Distance_To_Fire_Points",
]

WILDERNESS_FEATURES = [f"Wilderness_Area{i}" for i in range(1, 5)]  # 4
SOIL_FEATURES = [f"Soil_Type{i}" for i in range(1, 41)]             # 40
BINARY_FEATURES = WILDERNESS_FEATURES + SOIL_FEATURES                # 44

ALL_FEATURES = NUMERIC_FEATURES + BINARY_FEATURES  # 54 total

CANONICAL_HEADER = ALL_FEATURES + [TARGET_COL]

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

def _is_finite(x):
    return np.isfinite(x)

def _to_float_safe(v):
    try:
        return float(v)
    except Exception:
        return float("nan")

def _stratified_split(rows, label_key, test_ratio, seed=RANDOM_SEED):
    by_label = {}
    for i, r in enumerate(rows):
        y = str(r[label_key]).strip()
        by_label.setdefault(y, []).append(r)
    rng = random.Random(seed)
    train_rows, test_rows = [], []
    for y, group in by_label.items():
        rng.shuffle(group)
        n = len(group)
        n_test = int(round(n * test_ratio))
        test_rows.extend(group[:n_test])
        train_rows.extend(group[n_test:])
    rng.shuffle(train_rows)
    rng.shuffle(test_rows)
    return train_rows, test_rows

def _cap_test_stratified(rows, label_key, max_items, seed=RANDOM_SEED):
    if (not ENABLE_QUICK_TEST) or (max_items is None) or (max_items <= 0) or (len(rows) <= max_items):
        return rows
    by_label = {}
    for r in rows:
        y = str(r[label_key]).strip()
        by_label.setdefault(y, []).append(r)
    total = len(rows)
    # allocate per class proportionally, at least 1 if class present
    alloc = {}
    for y, group in by_label.items():
        alloc[y] = max(1, int(round(len(group) / total * max_items)))
    # adjust to match exactly max_items
    diff = max_items - sum(alloc.values())
    # Distribute remaining or remove extras deterministically
    labels_sorted = sorted(by_label.keys())
    i = 0
    while diff != 0:
        y = labels_sorted[i % len(labels_sorted)]
        if diff > 0:
            alloc[y] += 1
            diff -= 1
        else:
            if alloc[y] > 1:
                alloc[y] -= 1
                diff += 1
        i += 1
    rng = random.Random(seed)
    capped = []
    for y in labels_sorted:
        group = by_label[y]
        rng.shuffle(group)
        capped.extend(group[:alloc[y]])
    rng.shuffle(capped)
    return capped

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
# Download and extract
# -----------------------------
UCI_ZIP = {
    "filename": "covertype.zip",
    "url": "https://archive.ics.uci.edu/static/public/31/covertype.zip",
}

def _ensure_covtype_data():
    _ensure_dir(DATA_DIR)
    zip_path = os.path.join(DATA_DIR, UCI_ZIP["filename"])
    if not os.path.exists(zip_path) or os.path.getsize(zip_path) == 0:
        if not _try_download(UCI_ZIP["url"], zip_path):
            raise RuntimeError("Failed to download Covertype ZIP.")

    # Extract covtype.data or covtype.data.gz
    data_path = os.path.join(DATA_DIR, "covtype.data")
    if os.path.exists(data_path) and os.path.getsize(data_path) > 0:
        return data_path

    gz_member = None
    raw_member = None
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            base = os.path.basename(name).lower()
            if base == "covtype.data.gz":
                gz_member = name
            elif base == "covtype.data":
                raw_member = name

        if raw_member is not None:
            zf.extract(raw_member, DATA_DIR)
            extracted = os.path.join(DATA_DIR, raw_member)
            if extracted != data_path:
                os.replace(extracted, data_path)
            return data_path

        if gz_member is None:
            raise RuntimeError("covtype.data(.gz) not found inside ZIP.")
        # Extract and decompress
        tmp_gz_path = os.path.join(DATA_DIR, "covtype.data.gz")
        zf.extract(gz_member, DATA_DIR)
        extracted_gz = os.path.join(DATA_DIR, gz_member)
        if extracted_gz != tmp_gz_path:
            os.replace(extracted_gz, tmp_gz_path)

        with gzip.open(tmp_gz_path, "rb") as fin, open(data_path, "wb") as fout:
            fout.write(fin.read())
        # Optionally remove gz to save space
        try:
            os.remove(tmp_gz_path)
        except Exception:
            pass

    return data_path

# -----------------------------
# Reading covtype.data
# -----------------------------
def _read_covtype(path):
    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row_number, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            # Expect 55 columns: 54 features + 1 label
            if len(parts) < 55:
                # pad defensively (should not happen)
                parts = parts + [""] * (55 - len(parts))
            elif len(parts) > 55:
                parts = parts[:55]

            d = {}
            # numeric 10
            for i, feat in enumerate(NUMERIC_FEATURES):
                d[feat] = parts[i].strip()
            # binary 44: 10..53 inclusive
            bi_start = len(NUMERIC_FEATURES)
            for j, feat in enumerate(BINARY_FEATURES):
                d[feat] = parts[bi_start + j].strip()
            # label (last)
            d[TARGET_COL] = parts[-1].strip()
            # Line of covtype.data (0-based), kept through the shuffles of the split
            d[ROW_COL] = row_number
            rows.append(d)
    return CANONICAL_HEADER, rows

# -----------------------------
# Duple generation
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    data_path = _ensure_covtype_data()
    header, rows = _read_covtype(data_path)
    print(f"Loaded Covertype with {len(rows)} rows from {data_path}")

    log_set = set(NUMERIC_FEATURES_LOG)  # empty

    # Stratified split
    train_rows, test_rows = _stratified_split(rows, TARGET_COL, TEST_RATIO, seed=RANDOM_SEED)

    # Quick test: cap test size stratified
    if ENABLE_QUICK_TEST and QUICK_TEST_MAX_TEST_ITEMS is not None:
        orig_len = len(test_rows)
        test_rows = _cap_test_stratified(test_rows, TARGET_COL, QUICK_TEST_MAX_TEST_ITEMS, seed=RANDOM_SEED)
        print(f"Quick-test mode: test set capped from {orig_len} to {len(test_rows)} examples")

    # Numeric scalers from training only
    scalers = _compute_numeric_scalers(train_rows, NUMERIC_FEATURES, log_set)

    # LEFT: label constants and segments
    LABEL_CONST = {c: getOrSetConstantIndex(cmanager, f"Label[{c}]") for c in CLASS_VALUES}
    left_seg = {c: aml.LCS([LABEL_CONST[c]], cmanager) for c in CLASS_VALUES}

    # RIGHT: chain indices for numeric features
    chain_idx = {}
    for f in NUMERIC_FEATURES:
        chain_idx[(f, "ge")] = getOrSetChainIndex(cmanager, f"F[{f}][ge]")
        chain_idx[(f, "le")] = getOrSetChainIndex(cmanager, f"F[{f}][le]")

    # RIGHT: constant indices for binary features (emit when 1)
    bin_const_idx = {f: getOrSetConstantIndex(cmanager, f"I[{f}]") for f in BINARY_FEATURES}

    def build_duples(_rows, split_name=""):
        out_pos = []
        for idx, row in enumerate(_rows):
            # Build RIGHT side
            right_terms = []

            # Binary features (constants when value == 1)
            for f in BINARY_FEATURES:
                val = row.get(f, "")
                if val == "1" or val == 1:
                    right_terms.append(bin_const_idx[f])

            # Numeric features (ge/le chains, scaled)
            for f in NUMERIC_FEATURES:
                x = _to_float_safe(row.get(f, ""))
                use_log, amin, amax = scalers.get(f, (f in log_set, 0.0, 1.0))
                v = float(_scale_value(x, use_log, amin, amax))
                right_terms.append((chain_idx[(f, "ge")],  v))
                right_terms.append((chain_idx[(f, "le")], -v))

            right_lcs = aml.LCS(right_terms, cmanager)

            # Label and LEFT
            y_raw = str(row.get(TARGET_COL, "")).strip()
            if y_raw not in CLASS_VALUES:
                continue
            left = left_seg[y_raw]
            reg = REGION_FOR_CLASS[y_raw]

            pDuple = aml.Duple(left, right_lcs, True, 0, reg)
            pDuple.idx = row[ROW_COL]
            pDuple.weight = 1.0

            # One-vs-rest negatives (all other classes)
            negs = []
            for other in CLASS_VALUES:
                if other == y_raw:
                    continue
                nDuple = aml.Duple(left_seg[other], right_lcs, False, 0, REGION_FOR_CLASS[other])
                nDuple.hypothesis = True
                negs.append(nDuple)
            pDuple.n = negs

            out_pos.append(pDuple)

            if idx > 0 and (idx % 100000 == 0):
                print(f"{split_name} {idx}/{len(_rows)}", end="\r", flush=True)

        return out_pos

    print("Building training duples (one-vs-rest negatives)...")
    train_pos = build_duples(train_rows, split_name="train")
    print("\nBuilding test duples (one-vs-rest negatives)...")
    test_pos = build_duples(test_rows, split_name="test")

    # Flatten negatives (note: large lists on full dataset)
    train_neg = [n for p in train_pos for n in p.n]
    test_neg  = [n for p in test_pos for n in p.n]

    # Save the covtype.data line of each test example (0-based) for reproducibility
    with open(f"test_set_index_COVTYPE_SEED_{RANDOM_SEED}.txt", "w") as f:
        for p in test_pos:
            f.write(f"{p.idx}\n")

    return train_pos, train_neg, test_pos, test_neg
