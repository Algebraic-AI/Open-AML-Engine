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

# File: load_fashion_mnist.py
# Purpose: Fashion-MNIST chains loader for AML.
# - Same format/structure as the original MNIST (28x28 grayscale, 60k train / 10k test),
#   but of Zalando article images across 10 clothing categories instead of handwritten
#   digits. Source: https://github.com/zalandoresearch/fashion-mnist
# - Inputs: average-pooled grayscale pixels; per pooled pixel emit two chains (ge/le)
#   with values in [0,1].
# - Outputs: 10 discrete label constants (clothing categories, see CLASS_NAMES below).
# - Each example produces 1 positive duple and 9 negative duples (one per incorrect class).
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
FASHION_MNIST_DIR = "fashion_mnist_data"
ATOM_DIR = "models"

# ENCODING describes the LEFT-side (label) encoding: labels are discrete clothing
# categories, so this is "constants" -- the RIGHT/pixel side always uses ge/le chains
# regardless of this setting.
ENCODING = "constants"

# Pooling
POOL = 1              # average pool factor; 2 => 14x14 pooled pixels
GRAY_LEVELS = 20      # -1 for all levels 0..255; otherwise quantise to [0, GRAY_LEVELS-1]

# Problem tags/names
PROBLEM_TAG = f"fashion_mnist_chains_pool{POOL}"
PROBLEM_NAME = f"Fashion-MNIST, using per-pixel ge/le chains; pool={POOL}, official train/test split"

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
NUMCLASSES = 10
CLASS_VALUES = list(range(NUMCLASSES))        # [0..9]
CLASS_NAMES = {
    0: "T-shirt/top", 1: "Trouser", 2: "Pullover", 3: "Dress", 4: "Coat",
    5: "Sandal", 6: "Shirt", 7: "Sneaker", 8: "Bag", 9: "Ankle boot",
}
REGION_FOR_CLASS = {c: 1 + i for i, c in enumerate(CLASS_VALUES)}
LABEL_CONST = {}                               # filled in generateDuples
CONSTANTS_PER_CLASS = {}                       # unused (chains-only field)

# -----------------------------
# Fashion-MNIST downloader and IDX parser (same IDX format as the original MNIST)
# -----------------------------
FASHION_MNIST_FILES = {
    "train_images": {
        "filename": "train-images-idx3-ubyte.gz",
        "md5": "8d4fb7e6c68d591d4c3dfef9ec88bf0d",
        "urls": [
            "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/train-images-idx3-ubyte.gz",
            "http://fashion-mnist.s3-website.eu-central-1.amazonaws.com/train-images-idx3-ubyte.gz",
        ],
    },
    "train_labels": {
        "filename": "train-labels-idx1-ubyte.gz",
        "md5": "25c81989df183df01b3e8a0aad5dffbe",
        "urls": [
            "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/train-labels-idx1-ubyte.gz",
            "http://fashion-mnist.s3-website.eu-central-1.amazonaws.com/train-labels-idx1-ubyte.gz",
        ],
    },
    "test_images": {
        "filename": "t10k-images-idx3-ubyte.gz",
        "md5": "bef4ecab320f06d8554ea6380940ec79",
        "urls": [
            "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/t10k-images-idx3-ubyte.gz",
            "http://fashion-mnist.s3-website.eu-central-1.amazonaws.com/t10k-images-idx3-ubyte.gz",
        ],
    },
    "test_labels": {
        "filename": "t10k-labels-idx1-ubyte.gz",
        "md5": "bb300cfdad3c16e7a12a480ee83cd310",
        "urls": [
            "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/t10k-labels-idx1-ubyte.gz",
            "http://fashion-mnist.s3-website.eu-central-1.amazonaws.com/t10k-labels-idx1-ubyte.gz",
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

def _ensure_fashion_mnist_file(key):
    meta = FASHION_MNIST_FILES[key]
    filename = meta["filename"]
    expected_md5 = meta["md5"]
    urls = meta["urls"]

    _ensure_dir(FASHION_MNIST_DIR)
    path = os.path.join(FASHION_MNIST_DIR, filename)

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

def load_fashion_mnist_train():
    train_images_path = _ensure_fashion_mnist_file("train_images")
    train_labels_path = _ensure_fashion_mnist_file("train_labels")
    x_train = _parse_idx_images(train_images_path)
    y_train = _parse_idx_labels(train_labels_path)
    if x_train.shape[0] != y_train.shape[0]:
        raise RuntimeError("Mismatched counts between training images and labels")
    return x_train, y_train

def load_fashion_mnist_test():
    test_images_path = _ensure_fashion_mnist_file("test_images")
    test_labels_path = _ensure_fashion_mnist_file("test_labels")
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

def getOrSetChainIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewChainIndexWithName(name)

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
# Duple building helper using numpy (vectorized)
# -----------------------------
def _build_duples_using_numpy(images, labels, cmanager, left_c, px_chain, pooled_h, pooled_w, tag=""):
    N = images.shape[0]

    # 1. Vectorized pooling
    pooled = images.reshape(N, images.shape[1]//POOL, POOL,
                               images.shape[2]//POOL, POOL).mean(axis=(2, 4))

    # 2. Vectorized quantization + chain encoding
    flat = pooled.reshape(N, -1)
    if GRAY_LEVELS != -1:
        flat = (flat * (GRAY_LEVELS - 1)).astype(int)

    sign = np.tile([1, -1], flat.shape[1])
    values = flat.repeat(2, axis=1) * sign

    # 3. Correct chain index mapping
    chain_idx = []
    for r in range(pooled_h):
        for c in range(pooled_w):
            chain_idx.append(px_chain[(r, c)]["ge"])
            chain_idx.append(px_chain[(r, c)]["le"])
    chain_idx_list = np.array(chain_idx).tolist()  # convert once

    # 4. Build duples with progress
    all_pos = []
    for i in range(N):
        right_terms = list(zip(chain_idx_list, values[i].tolist()))
        right_lcs = aml.LCS(right_terms, cmanager)

        y = int(labels[i])
        pDuple = aml.Duple(left_c[y], right_lcs, True, 0, REGION_FOR_CLASS[y])
        pDuple.idx = i
        pDuple.n = [aml.Duple(left_c[k], right_lcs, False, 0, REGION_FOR_CLASS[k])
                   for k in CLASS_VALUES if k != y]
        all_pos.append(pDuple)

        if (i + 1) % 1000 == 0 or i == N - 1:
            print(f"  {tag}: {i + 1}/{N}", end="\r", flush=True)

    print()  # finish the progress line

    all_neg = [n for p in all_pos for n in p.n]
    return all_pos, all_neg

# -----------------------------
# Duple generation (per-pixel ge/le chains)
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    # Load official Fashion-MNIST train and test splits
    train_images, train_labels = load_fashion_mnist_train()
    test_images, test_labels = load_fashion_mnist_test()
    H, W = train_images.shape[1], train_images.shape[2]
    print(f"Loaded Fashion-MNIST: {train_images.shape[0]} train, {test_images.shape[0]} test, "
          f"image size {H}x{W}")

    # LEFT: label constants and segments
    LABEL_CONST = {d: getOrSetConstantIndex(cmanager, f"Label[{d}]") for d in CLASS_VALUES}
    left_c = {d: aml.LCS([LABEL_CONST[d]], cmanager) for d in CLASS_VALUES}

    # RIGHT: per-pooled-pixel chains
    pooled_h = H // POOL
    pooled_w = W // POOL
    px_chain = {}
    for r in range(pooled_h):
        for c in range(pooled_w):
            px_chain[(r, c)] = {
                "ge": getOrSetChainIndex(cmanager, f"PX[{r},{c}][ge]"),
                "le": getOrSetChainIndex(cmanager, f"PX[{r},{c}][le]"),
            }

    # Build duples for each split
    train_pos, train_neg = _build_duples_using_numpy(
        train_images, train_labels, cmanager, left_c, px_chain,
        pooled_h, pooled_w, tag="train")
    test_pos, test_neg = _build_duples_using_numpy(
        test_images, test_labels, cmanager, left_c, px_chain,
        pooled_h, pooled_w, tag="test")

    return train_pos, train_neg, test_pos, test_neg
