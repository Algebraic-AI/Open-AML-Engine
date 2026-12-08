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

# File: load_bank_marketing.py
# Purpose: UCI Bank Marketing loader for AML.
# - Supports both "original" and "additional" variants; sample or full (default full).
# - RIGHT: numeric features -> ge/le chains (scaled to [0,1]); categorical -> constants.
# - Special handling: pdays "no previous contact" (999 in "additional", -1 in "original")
#   -> constant F[pdays][no_prev], skip chains for pdays.
# - LEFT: binary label constants Label[yes], Label[no].
# - Split: 80/20 seeded random split (no predefined test set in this dataset).
#
# Exposed to train_aml_model.py:
#   - RANDOM_SEED, ATOM_DIR, EVAL_SAMPLE_POS, EVAL_PERIOD
#   - ITERATIONS_MAX, TRAIN_BATCH_INIT_POS, TRAIN_BATCH_INIT_NEG, TRAIN_FULL_DATASET_AT_BATCH
#   - ENCODING ("constants")
#   - CLASS_VALUES (["yes","no"]), REGION_FOR_CLASS, LABEL_CONST, CONSTANTS_PER_CLASS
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

# Training loop parameters
ITERATIONS_MAX = 9999999999
EVAL_PERIOD = 25
TRAIN_BATCH_INIT_POS = 50
TRAIN_BATCH_INIT_NEG = 50
TRAIN_FULL_DATASET_AT_BATCH = 750

# Evaluation sampling
EVAL_SAMPLE_POS = -1 # USe the full test set

# IO
DATA_DIR = "bank_marketing_data"
ATOM_DIR = "models"

# LEFT-side encoding: constants (binary labels "yes"/"no")
ENCODING = "constants"

# Split
TEST_RATIO = 0.2  # 20% test split

# -----------------------------
# Variant selection and feature toggles
# -----------------------------
# VARIANT: "additional" (recommended) or "original"
VARIANT = "additional"  # options: "additional" | "original"

# SAMPLE_OR_FULL: "full" or "sample"
SAMPLE_OR_FULL = "full"  # default to full; options: "full" | "sample"

# Exclude duration (leakage-prone) by default
INCLUDE_DURATION = False

# pdays special handling: if the client was not contacted before (pdays == 999 in "additional",
# -1 in "original"), emit the F[pdays][no_prev] constant and skip the ge/le chains for pdays
PDAYS_SPECIAL_CONSTANT = True

# Optional log-transform configuration (default: no log)
# To enable, set NUMERIC_FEATURES_LOG = ["campaign", "previous"] or similar.
NUMERIC_FEATURES_LOG = []  # default empty = no log

# Problem tags/names
def _log_desc():
    return "log" if NUMERIC_FEATURES_LOG else "nolog"
def _dur_desc():
    return "with_duration" if INCLUDE_DURATION else "no_duration"
def _pdays_desc():
    return "pdays_special" if PDAYS_SPECIAL_CONSTANT else "pdays_numeric"

PROBLEM_TAG = f"bank_{VARIANT}_{SAMPLE_OR_FULL}_{_dur_desc()}_{_pdays_desc()}_{_log_desc()}"
PROBLEM_NAME = (
    f"UCI Bank Marketing ({VARIANT}, {SAMPLE_OR_FULL}); constants on left; "
    f"numeric chains + categorical constants on right; {_dur_desc()}, {_pdays_desc()}, {_log_desc()}; "
    f"split {int(TEST_RATIO*100)}% test"
)

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
CLASS_VALUES = ["yes", "no"]  # keep order; yes=region1, no=region2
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

def _collect_categories(rows, cat_cols):
    cats = {feat: set() for feat in cat_cols}
    for row in rows:
        for feat in cat_cols:
            sval = str(row.get(feat, "")).strip()
            if sval == "" or sval.lower() == "unknown":
                sval = "[undef]"
            cats[feat].add(sval)
    for feat in cat_cols:
        cats[feat].add("[undef]")
    return cats

def _compute_numeric_scalers(train_rows, num_cols, log_set, skip_values=None):
    # Returns dict: feature -> (use_log, minv, maxv)
    # skip_values: feature -> value left out of the range (a code encoded as a constant)
    skip_values = skip_values or {}
    values = {f: [] for f in num_cols}
    for row in train_rows:
        for f in num_cols:
            x = _to_float_safe(row.get(f, ""))
            if _is_finite(x) and not (f in skip_values and x == skip_values[f]):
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
# Download and extraction
# -----------------------------
UCI_ZIP = {
    "filename": "bank_marketing.zip",
    "url": "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip",
}

def _ensure_all_csvs():
    """
    Ensures the main ZIP is downloaded, extracts nested bank.zip and bank-additional.zip,
    then extracts the desired CSV(s) into DATA_DIR. Returns path to the selected CSV.
    """
    _ensure_dir(DATA_DIR)
    main_zip_path = os.path.join(DATA_DIR, UCI_ZIP["filename"])

    if not os.path.exists(main_zip_path) or os.path.getsize(main_zip_path) == 0:
        ok = _try_download(UCI_ZIP["url"], main_zip_path)
        if not ok:
            raise RuntimeError("Failed to download Bank Marketing ZIP.")

    # Extract nested zips to DATA_DIR
    nested_paths = {}
    try:
        with zipfile.ZipFile(main_zip_path, "r") as zf:
            for name in zf.namelist():
                base = os.path.basename(name)
                if base.lower() in ("bank.zip", "bank-additional.zip"):
                    dest = os.path.join(DATA_DIR, base)
                    if not os.path.exists(dest):
                        zf.extract(name, DATA_DIR)
                        extracted = os.path.join(DATA_DIR, name)
                        if extracted != dest and os.path.exists(extracted):
                            os.replace(extracted, dest)
                    nested_paths[base.lower()] = dest
    except zipfile.BadZipFile:
        raise RuntimeError("Corrupted main ZIP file. Delete and retry.")

    if "bank.zip" not in nested_paths or "bank-additional.zip" not in nested_paths:
        raise RuntimeError("Nested zips not found inside the main ZIP (expected bank.zip and bank-additional.zip).")

    # Helper to extract a specific file from a nested zip into DATA_DIR
    def _extract_from_zip(zip_path, wanted_filename):
        if not os.path.exists(zip_path):
            raise RuntimeError(f"Missing nested zip: {zip_path}")
        with zipfile.ZipFile(zip_path, "r") as zf:
            candidate = None
            for n in zf.namelist():
                if os.path.basename(n).lower() == wanted_filename.lower():
                    candidate = n
                    break
            if candidate is None:
                raise RuntimeError(f"Could not find {wanted_filename} inside {zip_path}")
            zf.extract(candidate, DATA_DIR)
            extracted = os.path.join(DATA_DIR, candidate)
            dst = os.path.join(DATA_DIR, os.path.basename(candidate))
            if extracted != dst:
                os.replace(extracted, dst)
            return dst

    # Decide which CSV to use
    if VARIANT == "additional":
        fname = "bank-additional-full.csv" if SAMPLE_OR_FULL == "full" else "bank-additional.csv"
        return _extract_from_zip(nested_paths["bank-additional.zip"], fname)
    elif VARIANT == "original":
        fname = "bank-full.csv" if SAMPLE_OR_FULL == "full" else "bank.csv"
        return _extract_from_zip(nested_paths["bank.zip"], fname)
    else:
        raise ValueError("VARIANT must be 'additional' or 'original'")

# -----------------------------
# Reading CSV (semicolon-delimited)
# -----------------------------
ROW_COL = "_row"  # data row of the CSV (0-based, header excluded), not a feature

def _read_semicolon_csv(path):
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=";", quotechar='"', skipinitialspace=True)
        try:
            header = next(reader)
        except StopIteration:
            raise RuntimeError(f"Empty CSV: {path}")
        header = [h.strip().strip('"') for h in header]

        rows = []
        for row_number, row in enumerate(reader):
            if not row or all((str(c).strip() == "" for c in row)):
                continue
            cells = [str(c).strip().strip('"') for c in row]
            # pad/trim if needed
            if len(cells) < len(header):
                cells = cells + [""] * (len(header) - len(cells))
            elif len(cells) > len(header):
                cells = cells[:len(header)]
            d = {header[i]: cells[i] for i in range(len(header))}
            # Data row of the CSV, kept through the shuffles of the split
            d[ROW_COL] = row_number
            rows.append(d)
    return header, rows

# -----------------------------
# Feature configuration per variant
# -----------------------------
def get_feature_lists():
    if VARIANT == "additional":
        numeric = ["age", "campaign", "pdays", "previous",
                   "emp.var.rate", "cons.price.idx", "cons.conf.idx",
                   "euribor3m", "nr.employed"]
        categorical = ["job", "marital", "education", "default",
                       "housing", "loan", "contact", "month",
                       "day_of_week", "poutcome"]
    else:  # "original"
        numeric = ["age", "balance", "day", "campaign", "pdays", "previous"]
        categorical = ["job", "marital", "education", "default",
                       "housing", "loan", "contact", "month", "poutcome"]

    if INCLUDE_DURATION:
        # duration exists in both variants
        numeric = numeric + ["duration"]
    return numeric, categorical

# -----------------------------
# Duple generation
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    csv_path = _ensure_all_csvs()
    header, rows = _read_semicolon_csv(csv_path)

    print(f"Loaded Bank Marketing ({VARIANT}, {SAMPLE_OR_FULL}) with {len(rows)} rows from {csv_path}")

    # Feature lists
    numeric_features, categorical_features = get_feature_lists()

    # Normalize categorical: treat 'unknown' and '' as [undef]
    for row in rows:
        for feat in categorical_features:
            if feat in row:
                sval = str(row.get(feat, "")).strip()
                if sval == "" or sval.lower() == "unknown":
                    row[feat] = "[undef]"
                else:
                    row[feat] = sval

    # Split
    train_rows, test_rows = _split_train_test(rows, TEST_RATIO, seed=RANDOM_SEED)

    # Category vocabulary across all rows (after normalization)
    categories = _collect_categories(rows, categorical_features)

    # pdays "no previous contact" code (999 in "additional", -1 in "original")
    pdays_no_prev = 999 if VARIANT == "additional" else -1

    # Numeric scalers from training only. With PDAYS_SPECIAL_CONSTANT the pdays code is
    # encoded as a constant, so it is left out of the pdays range
    skip_values = {"pdays": pdays_no_prev} if PDAYS_SPECIAL_CONSTANT else {}
    scalers = _compute_numeric_scalers(train_rows, numeric_features, set(NUMERIC_FEATURES_LOG), skip_values)

    # LEFT: label constants
    LABEL_CONST = {c: getOrSetConstantIndex(cmanager, f"Label[{c}]") for c in CLASS_VALUES}
    left_seg = {c: aml.LCS([LABEL_CONST[c]], cmanager) for c in CLASS_VALUES}

    # RIGHT: chains for numeric features
    chain_idx = {}
    for f in numeric_features:
        chain_idx[(f, "ge")] = getOrSetChainIndex(cmanager, f"F[{f}][ge]")
        chain_idx[(f, "le")] = getOrSetChainIndex(cmanager, f"F[{f}][le]")

    # RIGHT: constants for categorical features
    cat_const = {}
    for feat in categorical_features:
        for val in sorted(categories[feat]):
            cat_const[(feat, val)] = getOrSetConstantIndex(cmanager, f"{feat}[{val}]")

    # RIGHT: special constant for pdays "no previous contact"
    pdays_no_prev_const = None
    if PDAYS_SPECIAL_CONSTANT and ("pdays" in numeric_features):
        pdays_no_prev_const = getOrSetConstantIndex(cmanager, "F[pdays][no_prev]")

    def build_duples(_rows):
        out = []
        for idx, row in enumerate(_rows):
            right_terms = []

            # Numeric features
            for f in numeric_features:
                x = _to_float_safe(row.get(f, ""))
                # pdays special handling
                if f == "pdays" and PDAYS_SPECIAL_CONSTANT and _is_finite(x) and int(x) == pdays_no_prev:
                    right_terms.append(pdays_no_prev_const)
                    continue

                use_log, amin, amax = scalers.get(f, (f in NUMERIC_FEATURES_LOG, 0.0, 1.0))
                v = float(_scale_value(x, use_log, amin, amax))
                right_terms.append((chain_idx[(f, "ge")],  v))
                right_terms.append((chain_idx[(f, "le")], -v))

            # Categorical features
            for feat in categorical_features:
                val = str(row.get(feat, "")).strip()
                if val == "" or val.lower() == "unknown":
                    val = "[undef]"
                if (feat, val) not in cat_const:
                    val = "[undef]"
                right_terms.append(cat_const[(feat, val)])

            right_lcs = aml.LCS(right_terms, cmanager)

            # Label
            y_raw = str(row.get("y", "")).strip().lower()
            if y_raw not in ("yes", "no"):
                raise ValueError(f"Row {row[ROW_COL]} of {VARIANT}/{SAMPLE_OR_FULL}: label y='{y_raw}', expected 'yes' or 'no'")
            y = y_raw

            pDuple = aml.Duple(left_seg[y], right_lcs, True, 0, REGION_FOR_CLASS[y])
            pDuple.idx = row[ROW_COL]
            pDuple.weight = 1.0

            other = "no" if y == "yes" else "yes"
            nDuple = aml.Duple(left_seg[other], right_lcs, False, 0, REGION_FOR_CLASS[other])
            nDuple.hypothesis = True
            pDuple.n = [nDuple]

            out.append(pDuple)

            if idx % 2000 == 0 and idx > 0:
                print(f"{idx}/{len(_rows)}", end="\r", flush=True)

        return out

    print("Building training duples...")
    train_pos = build_duples(train_rows)
    print("\nBuilding test duples...")
    test_pos = build_duples(test_rows)

    train_neg = [n for p in train_pos for n in p.n]
    test_neg  = [n for p in test_pos for n in p.n]

    # Save test indices for reproducibility
    with open(f"test_set_index_BANK_{VARIANT}_{SAMPLE_OR_FULL}_SEED_{RANDOM_SEED}.txt", "w") as f:
        for p in test_pos:
            f.write(f"{p.idx}\n")

    return train_pos, train_neg, test_pos, test_neg
