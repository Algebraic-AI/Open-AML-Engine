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

# File: load_mnist_discrete.py
# Purpose: MNIST discrete (binary) loader for AML.
# - Provides dataset-specific loading, discrete feature construction, and duple generation.
# - Exposes parameters/metadata for train_aml_model.py.
#
# Exposed to train_aml_model.py:
#   - RANDOM_SEED, ATOM_DIR, EVAL_SAMPLE_POS, EVAL_PERIOD
#   - ITERATIONS_MAX, TRAIN_BATCH_INIT_POS, TRAIN_BATCH_INIT_NEG, TRAIN_FULL_DATASET_AT_BATCH
#   - ENCODING ("constants")
#   - CLASS_VALUES (ordered list of classes), REGION_FOR_CLASS (dict: class_value -> region_id)
#   - LABEL_CONST (dict: class_value -> const idx)
#   - CONSTANTS_PER_CLASS (empty; not used in constants mode)
#   - PROBLEM_TAG (used for file naming)
#   - PROBLEM_NAME (human-readable description)
#   - generateDuples(cmanager) -> (train_pos, train_neg, test_pos, test_neg)

import aml_engine as aml

import numpy as np
import random
import os
import hashlib
import gzip
import struct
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
TRAIN_FULL_DATASET_AT_BATCH = 1000

# Evaluation sampling
EVAL_SAMPLE_POS = -1 # USe the full test set

# IO
MNIST_DIR = "mnist_data"
ATOM_DIR = "models"

# LEFT-side encoding: constants (labels 0..9)
ENCODING = "constants"

# Discrete encoding params
POOL = 1         # average pool factor; 2 => 14x14 pooled pixels
THRESHOLD = 0.1  # fixed global threshold on pooled values in [0,1]

# Problem tags/names
def _thr_tag(v):
    s = f"{v:.2f}"
    return s.replace(".", "p")
PROBLEM_TAG = f"mnist_discrete_pool{POOL}_thr{_thr_tag(THRESHOLD)}"
PROBLEM_NAME = f"MNIST, discrete inputs using constants; pool={POOL}, threshold={THRESHOLD}, official train/test split"

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
NUMCLASSES = 10
CLASS_VALUES = list(range(NUMCLASSES))        # [0..9]
REGION_FOR_CLASS = {c: 1 + i for i, c in enumerate(CLASS_VALUES)}
LABEL_CONST = {}                               # filled in generateDuples
CONSTANTS_PER_CLASS = {}                       # unused (chains-only field)

# -----------------------------
# MNIST downloader and IDX parser
# -----------------------------
MNIST_FILES = {
    "train_images": {
        "filename": "train-images-idx3-ubyte.gz",
        "md5": "f68b3c2dcbeaaa9fbdd348bbdeb94873",
        "urls": [
            "https://storage.googleapis.com/cvdf-datasets/mnist/train-images-idx3-ubyte.gz",
            "https://yann.lecun.com/exdb/mnist/train-images-idx3-ubyte.gz",
        ],
    },
    "train_labels": {
        "filename": "train-labels-idx1-ubyte.gz",
        "md5": "d53e105ee54ea40749a09fcbcd1e9432",
        "urls": [
            "https://storage.googleapis.com/cvdf-datasets/mnist/train-labels-idx1-ubyte.gz",
            "https://yann.lecun.com/exdb/mnist/train-labels-idx1-ubyte.gz",
        ],
    },
    "test_images": {
        "filename": "t10k-images-idx3-ubyte.gz",
        "md5": "9fb629c4189551a2d022fa330f9573f3",
        "urls": [
            "https://storage.googleapis.com/cvdf-datasets/mnist/t10k-images-idx3-ubyte.gz",
            "https://yann.lecun.com/exdb/mnist/t10k-images-idx3-ubyte.gz",
        ],
    },
    "test_labels": {
        "filename": "t10k-labels-idx1-ubyte.gz",
        "md5": "ec29112dd5afa0611ce80d1b7f02629c",
        "urls": [
            "https://storage.googleapis.com/cvdf-datasets/mnist/t10k-labels-idx1-ubyte.gz",
            "https://yann.lecun.com/exdb/mnist/t10k-labels-idx1-ubyte.gz",
        ],
    },
}

def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)

def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def _download_with_fallback(urls, dest_path):
    last_err = None
    for url in urls:
        try:
            print(f"Downloading {url} -> {dest_path}")
            urlretrieve(url, dest_path)
            return
        except (URLError, HTTPError) as e:
            last_err = e
            print(f"Warning: failed to download from {url}: {e}")
    if last_err is not None:
        raise last_err
    raise RuntimeError("Failed to download; no URLs attempted")

def _ensure_mnist_file(key):
    meta = MNIST_FILES[key]
    filename = meta["filename"]
    expected_md5 = meta["md5"]
    urls = meta["urls"]

    _ensure_dir(MNIST_DIR)
    path = os.path.join(MNIST_DIR, filename)

    if os.path.exists(path):
        try:
            if _md5(path) == expected_md5:
                return path
            else:
                print(f"MD5 mismatch for {filename}, redownloading.")
        except Exception:
            print(f"Could not compute MD5 for {filename}, redownloading.")

    _download_with_fallback(urls, path)

    got_md5 = _md5(path)
    if got_md5 != expected_md5:
        raise RuntimeError(f"MD5 mismatch for {filename}. Expected {expected_md5}, got {got_md5}")
    return path

def _parse_idx_images(gz_path):
    with gzip.open(gz_path, "rb") as f:
        magic, = struct.unpack(">I", f.read(4))
        if magic != 2051:
            raise ValueError(f"Invalid magic number for images: {magic}")
        num_images, rows, cols = struct.unpack(">III", f.read(12))
        buf = f.read(rows * cols * num_images)
        data = np.frombuffer(buf, dtype=np.uint8)
        images = data.reshape(num_images, rows, cols).astype(np.float32) / 255.0
        return images

def _parse_idx_labels(gz_path):
    with gzip.open(gz_path, "rb") as f:
        magic, = struct.unpack(">I", f.read(4))
        if magic != 2049:
            raise ValueError(f"Invalid magic number for labels: {magic}")
        num_items, = struct.unpack(">I", f.read(4))
        buf = f.read(num_items)
        labels = np.frombuffer(buf, dtype=np.uint8).astype(np.int64)
        return labels

def load_mnist_train():
    train_images_path = _ensure_mnist_file("train_images")
    train_labels_path = _ensure_mnist_file("train_labels")
    x_train = _parse_idx_images(train_images_path)
    y_train = _parse_idx_labels(train_labels_path)
    if x_train.shape[0] != y_train.shape[0]:
        raise RuntimeError("Mismatched counts between training images and labels")
    return x_train, y_train

def load_mnist_test():
    test_images_path = _ensure_mnist_file("test_images")
    test_labels_path = _ensure_mnist_file("test_labels")
    x_test = _parse_idx_images(test_images_path)
    y_test = _parse_idx_labels(test_labels_path)
    if x_test.shape[0] != y_test.shape[0]:
        raise RuntimeError("Mismatched counts between test images and labels")
    return x_test, y_test

# -----------------------------
# AML helpers
# -----------------------------
def getOrSetConstantIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewConstantIndexWithName(name)

def pool_avg(img, pool=2):
    # img: (H,W), float in [0,1]; pool=2 => (H/2, W/2)
    if pool == 1:
        return img
    H, W = img.shape
    ph = pw = pool
    if (H % ph) != 0 or (W % pw) != 0:
        raise ValueError(f"Image shape {H}x{W} not divisible by pool={pool}")
    return img.reshape(H//ph, ph, W//pw, pw).mean(axis=(1, 3))

# -----------------------------
# Duple building helper
# -----------------------------
def _build_duples(images, labels, cmanager, left_c, px_const, pooled_h, pooled_w, tag=""):
    """Convert a set of images + labels into positive and negative duples."""
    N = images.shape[0]
    assert images.max() <= 1.0, "Pixel values exceed [0,1]"

    all_pos = []
    for idx in range(N):
        img = images[idx]
        y = int(labels[idx])

        pooled = pool_avg(img, pool=POOL)  # (H',W')
        right_consts = []
        for r in range(pooled_h):
            for c in range(pooled_w):
                v = float(pooled[r, c])
                state = "white" if v >= THRESHOLD else "black"
                right_consts.append(px_const[(r, c, state)])

        right_lcs = aml.LCS(right_consts, cmanager)

        # Positive duple for the true class
        pDuple = aml.Duple(left_c[y], right_lcs, True, 0, REGION_FOR_CLASS[y])
        pDuple.idx = idx

        # Negatives for the other 9 classes
        neg_list = []
        for k in CLASS_VALUES:
            if k == y:
                continue
            nDuple = aml.Duple(left_c[k], right_lcs, False, 0, REGION_FOR_CLASS[k])
            neg_list.append(nDuple)
        pDuple.n = neg_list

        all_pos.append(pDuple)

        if (idx + 1) % 1000 == 0 or idx == N - 1:
            print(f"  {tag}: {idx + 1}/{N}", end="\r", flush=True)

    print()  # finish the progress line

    all_neg = [n for p in all_pos for n in p.n]
    return all_pos, all_neg

# -----------------------------
# Duple generation (discrete: white/black per pooled pixel)
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    # Load official MNIST train and test splits
    train_images, train_labels = load_mnist_train()
    test_images, test_labels = load_mnist_test()
    H, W = train_images.shape[1], train_images.shape[2]
    print(f"Loaded MNIST: {train_images.shape[0]} train, {test_images.shape[0]} test, "
          f"image size {H}x{W}")

    # LEFT: label constants and segments
    LABEL_CONST = {d: getOrSetConstantIndex(cmanager, f"Label[{d}]") for d in CLASS_VALUES}
    left_c = {d: aml.LCS([LABEL_CONST[d]], cmanager) for d in CLASS_VALUES}

    # RIGHT: per-pooled-pixel constants (two per cell: white/black)
    pooled_h = H // POOL
    pooled_w = W // POOL
    px_const = {}
    for r in range(pooled_h):
        for c in range(pooled_w):
            px_const[(r, c, "white")] = getOrSetConstantIndex(cmanager, f"PX[{r},{c}][white]")
            px_const[(r, c, "black")] = getOrSetConstantIndex(cmanager, f"PX[{r},{c}][black]")

    # Build duples for each split
    train_pos, train_neg = _build_duples(
        train_images, train_labels, cmanager, left_c, px_const,
        pooled_h, pooled_w, tag="train")
    test_pos, test_neg = _build_duples(
        test_images, test_labels, cmanager, left_c, px_const,
        pooled_h, pooled_w, tag="test")

    return train_pos, train_neg, test_pos, test_neg