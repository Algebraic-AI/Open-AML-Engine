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

# File: load_medmnist.py
# Purpose: Generic MedMNIST / MedMNIST+ loader for AML. Pixels (RIGHT side) are encoded as
#          ge/le chains, as in load_fashion_mnist.py (not the on/off constants of
#          load_mnist_discrete.py). Labels (LEFT side) are discrete classes encoded as
#          constants, so ENCODING = "constants".
#
# MedMNIST is a collection of 18 standardized biomedical image classification datasets,
# each available at multiple resolutions ("MedMNIST+"): 28x28 (original), 64x64, 128x128,
# 224x224 for the 12 2D datasets, and 28x28x28 / 64x64x64 for the 6 3D (volumetric) datasets.
# Source: https://github.com/MedMNIST/MedMNIST  (data hosted on Zenodo, DOI 10.5281/zenodo.10519652)
#
# This loader does NOT reimplement MedMNIST's own PyTorch Dataset/downloader. Instead it:
#   - uses the `medmnist` pip package purely as a metadata registry (dataset names, per-
#     resolution download URLs + MD5 checksums, channel counts, label maps, task types);
#     it must be installed (pip install --no-deps medmnist is enough);
#   - downloads and MD5-verifies the chosen .npz file itself (same convention as the other
#     load_*.py loaders' downloaders);
#   - encodes images as ge/le chains (one pair per pixel, or per (pixel, channel) for RGB
#     datasets, or per (depth, row, col) voxel for 3D datasets), as load_fashion_mnist.py;
#   - builds one-vs-rest multiclass duples: 1 positive + (NUMCLASSES-1) negatives per example.
#
# Only single-label tasks are supported (multi-class, binary-class, ordinal-regression).
# "chestmnist" is a multi-label task (14 independent binary findings per image) and does
# NOT fit this one-label-per-example scheme; selecting it raises a clear error.
#
# Exposed to train_aml_model.py:
#   - RANDOM_SEED, ATOM_DIR, EVAL_SAMPLE_POS, EVAL_PERIOD
#   - ITERATIONS_MAX, TRAIN_BATCH_INIT_POS, TRAIN_BATCH_INIT_NEG, TRAIN_FULL_DATASET_AT_BATCH
#   - ENCODING ("constants")
#   - CLASS_VALUES, REGION_FOR_CLASS, LABEL_CONST, CONSTANTS_PER_CLASS (empty; not used in
#     constants mode)
#   - PROBLEM_TAG, PROBLEM_NAME
#   - generateDuples(cmanager) -> (train_pos, train_neg, test_pos, test_neg)

import aml_engine as aml

import numpy as np
import random
import os
import hashlib
from urllib.request import urlretrieve
from urllib.error import URLError, HTTPError
from PIL import Image

# -----------------------------
# Dataset selection
# -----------------------------
# Any single-label key from `medmnist.INFO`, e.g.:
#   2D: pathmnist, dermamnist, octmnist, pneumoniamnist, retinamnist, breastmnist,
#       bloodmnist, tissuemnist, organamnist, organcmnist, organsmnist
#       (chestmnist is multi-label and is NOT supported here)
#   3D: organmnist3d, nodulemnist3d, adrenalmnist3d, fracturemnist3d,
#       vesselmnist3d, synapsemnist3d
DATASET_NAME = "pathmnist"

# Resolution in pixels (per side). 2D datasets: 28, 64, 128, or 224. 3D datasets: 28 or 64.
RESOLUTION = 28

# Downscale factor applied ON TOP OF the downloaded RESOLUTION, e.g. 1.0 (none), 0.5,
# 0.25, 1/3, etc. -- any value in (0, 1]. Downsampling uses a standard image-resizing
# method rather than a hand-rolled box average, so factors need NOT evenly divide
# RESOLUTION (target sizes are simply rounded to the nearest integer pixel/voxel count):
#   - 2D images: Pillow's BOX filter (an anti-aliased area/box average -- the resample
#     filter Pillow itself recommends for downscaling), applied per channel.
#   - 3D volumes: scipy.ndimage.zoom with linear (order=1) interpolation, the standard
#     approach for resampling volumetric data (needs scipy).
# Useful for shrinking the 128/224 (or 64^3) MedMNIST+ variants.
DOWNSCALE_FACTOR = 1.0
if not 0.0 < DOWNSCALE_FACTOR <= 1.0:
    raise ValueError(f"DOWNSCALE_FACTOR={DOWNSCALE_FACTOR} must be in (0, 1]")

# Quantization levels for chain values; -1 keeps the continuous [0,1] pixel intensities.
GRAY_LEVELS = 20

# MedMNIST ships train/val/test splits. In AML there's no need for a held-out validation
# set during training, so by default we fold val into the training split (this loader's
# interface only exposes a train/test split, like the rest of the AML loaders). Set to
# False to keep only the official train split, excluding validation.
ADD_VALIDATION_TO_TRAINING_SET = True

# -----------------------------
# Configuration provided to train_aml_model.py
# -----------------------------
RANDOM_SEED = 123456789
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

ITERATIONS_MAX = 9999999999
EVAL_PERIOD = 25
TRAIN_BATCH_INIT_POS = 50
TRAIN_BATCH_INIT_NEG = 50
TRAIN_FULL_DATASET_AT_BATCH = 1000

EVAL_SAMPLE_POS = -1  # use the full test set

# IO
MEDMNIST_DIR = "medmnist_data"
ATOM_DIR = "models"

# LEFT-side encoding: one label constant per class (the pixels on the RIGHT are chains;
# ENCODING describes only the labels)
ENCODING = "constants"

# -----------------------------
# medmnist package (metadata registry only)
# -----------------------------
def _import_medmnist():
    try:
        import medmnist
        return medmnist
    except ImportError:
        raise RuntimeError(
            "load_medmnist.py needs the 'medmnist' package (only its dataset metadata: "
            "URLs, MD5s, label maps). Install it with: pip install --no-deps medmnist"
        )

_medmnist = _import_medmnist()

if DATASET_NAME not in _medmnist.INFO:
    raise ValueError(
        f"DATASET_NAME='{DATASET_NAME}' not found in medmnist.INFO. "
        f"Available datasets: {sorted(_medmnist.INFO.keys())}"
    )

_INFO = _medmnist.INFO[DATASET_NAME]

if "multi-label" in _INFO["task"]:
    raise NotImplementedError(
        f"DATASET_NAME='{DATASET_NAME}' has task='{_INFO['task']}' (multi-label): each "
        f"image carries several independent binary findings rather than a single class, "
        f"which doesn't fit this loader's one-label-per-example, one-vs-rest chain "
        f"encoding. Consider a dedicated multi-label loader instead."
    )

IS_3D = DATASET_NAME.endswith("3d")
_VALID_RESOLUTIONS = (28, 64) if IS_3D else (28, 64, 128, 224)
if RESOLUTION not in _VALID_RESOLUTIONS:
    raise ValueError(
        f"RESOLUTION={RESOLUTION} not valid for '{DATASET_NAME}' "
        f"({'3D' if IS_3D else '2D'} dataset); choose one of {_VALID_RESOLUTIONS}"
    )

_N_CHANNELS = _INFO["n_channels"]
_LABEL_MAP = _INFO["label"]  # dict: "0" -> description, "1" -> description, ...

# Problem tags/names
def _factor_tag(v):
    return f"{v:.4f}".rstrip("0").rstrip(".").replace(".", "p")
PROBLEM_TAG = (
    f"medmnist_{DATASET_NAME}_res{RESOLUTION}_ds{_factor_tag(DOWNSCALE_FACTOR)}"
    f"_gl{GRAY_LEVELS if GRAY_LEVELS != -1 else 'cont'}"
)
PROBLEM_NAME = (
    f"MedMNIST {DATASET_NAME} ({'3D' if IS_3D else '2D'}, task={_INFO['task']}); "
    f"resolution={RESOLUTION}, n_channels={_N_CHANNELS}, "
    f"chains encoding, downscale_factor={DOWNSCALE_FACTOR}, gray_levels={GRAY_LEVELS}"
)

# -----------------------------
# Globals exposed to train_aml_model.py
# -----------------------------
CLASS_VALUES = sorted(int(k) for k in _LABEL_MAP.keys())
REGION_FOR_CLASS = {c: 1 + i for i, c in enumerate(CLASS_VALUES)}
LABEL_CONST = {}                # filled in generateDuples
CONSTANTS_PER_CLASS = {}        # unused (only relevant if the LABEL itself were chains-encoded)

# -----------------------------
# Download + npz loading
# -----------------------------
def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)

def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def _ensure_medmnist_npz():
    _ensure_dir(MEDMNIST_DIR)

    size_flag = "" if RESOLUTION == 28 else f"_{RESOLUTION}"
    url_key = "url" if RESOLUTION == 28 else f"url_{RESOLUTION}"
    md5_key = "MD5" if RESOLUTION == 28 else f"MD5_{RESOLUTION}"
    url = _INFO[url_key]
    expected_md5 = _INFO[md5_key]

    filename = f"{DATASET_NAME}{size_flag}.npz"
    path = os.path.join(MEDMNIST_DIR, filename)

    if os.path.exists(path):
        try:
            if _md5(path) == expected_md5:
                return path
            print(f"MD5 mismatch for {filename}, redownloading.")
        except Exception:
            print(f"Could not compute MD5 for {filename}, redownloading.")

    print(f"Downloading {url} -> {path}")
    try:
        urlretrieve(url, path)
    except (URLError, HTTPError) as e:
        raise RuntimeError(f"Failed to download {url}: {e}")

    got_md5 = _md5(path)
    if got_md5 != expected_md5:
        raise RuntimeError(f"MD5 mismatch for {filename}. Expected {expected_md5}, got {got_md5}")
    return path

def _load_split_arrays(npz_file, split):
    images = npz_file[f"{split}_images"]
    labels = npz_file[f"{split}_labels"]
    return np.asarray(images), np.asarray(labels)

def load_medmnist_train_test():
    path = _ensure_medmnist_npz()
    npz_file = np.load(path)

    train_images, train_labels = _load_split_arrays(npz_file, "train")
    if ADD_VALIDATION_TO_TRAINING_SET:
        val_images, val_labels = _load_split_arrays(npz_file, "val")
        train_images = np.concatenate([train_images, val_images], axis=0)
        train_labels = np.concatenate([train_labels, val_labels], axis=0)
    test_images, test_labels = _load_split_arrays(npz_file, "test")

    # Labels come as shape (N, 1) for single-label tasks; squeeze to 1D.
    train_labels = np.asarray(train_labels).reshape(-1).astype(np.int64)
    test_labels = np.asarray(test_labels).reshape(-1).astype(np.int64)

    # Images come as uint8 in [0, 255]; normalize to float32 in [0, 1].
    train_images = train_images.astype(np.float32) / 255.0
    test_images = test_images.astype(np.float32) / 255.0

    return train_images, train_labels, test_images, test_labels

# -----------------------------
# AML helpers
# -----------------------------
def getOrSetChainIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewChainIndexWithName(name)

def getOrSetConstantIndex(cmanager, name):
    c = cmanager.indexOfName(name)
    return c if c is not None else cmanager.setNewConstantIndexWithName(name)

# -----------------------------
# Downscaling helpers (standard resizing methods, not a hand-rolled box average)
# -----------------------------
def _scaled_dim(n, factor):
    return max(1, round(n * factor))

def _downscale_channel_2d(chan, target_h, target_w):
    """chan: (H,W) float32 in [0,1]. Resized via Pillow's BOX filter (area/box average,
    the resample method Pillow recommends for downscaling)."""
    pil_img = Image.fromarray(chan, mode="F")
    # PIL's resize() target size is (width, height)
    resized = pil_img.resize((target_w, target_h), resample=Image.Resampling.BOX)
    return np.asarray(resized, dtype=np.float32)

def _downscale_2d(img, factor):
    """img: (H,W) grayscale or (H,W,C); downscales spatial dims by `factor` (in (0,1])."""
    if factor == 1.0:
        return img
    if img.ndim == 2:
        H, W = img.shape
        target_h, target_w = _scaled_dim(H, factor), _scaled_dim(W, factor)
        return _downscale_channel_2d(img, target_h, target_w)
    H, W, C = img.shape
    target_h, target_w = _scaled_dim(H, factor), _scaled_dim(W, factor)
    return np.stack(
        [_downscale_channel_2d(img[:, :, ch], target_h, target_w) for ch in range(C)],
        axis=-1,
    )

def _downscale_3d(vol, factor):
    """vol: (D,H,W) grayscale volume; downscales all three axes via linear interpolation
    (scipy.ndimage.zoom, order=1), the standard method for resampling volumetric data."""
    if factor == 1.0:
        return vol
    try:
        from scipy.ndimage import zoom
    except ImportError:
        raise RuntimeError("Downscaling 3D MedMNIST volumes needs scipy: pip install scipy")
    return zoom(vol, zoom=factor, order=1).astype(np.float32)

# -----------------------------
# Duple building
# -----------------------------
def _build_duples(images, labels, cmanager, left_c, chain_idx, tag=""):
    N = images.shape[0]
    all_pos = []

    for idx in range(N):
        img = images[idx]
        y = int(labels[idx])

        if IS_3D:
            pooled = _downscale_3d(img, DOWNSCALE_FACTOR)
            vals = (pooled * (GRAY_LEVELS - 1)).astype(int) if GRAY_LEVELS != -1 else pooled
            Dp, Hp, Wp = vals.shape
            right_terms = []
            for d in range(Dp):
                for r in range(Hp):
                    for c in range(Wp):
                        v = float(vals[d, r, c])
                        ge, le = chain_idx[(d, r, c)]
                        right_terms.append((ge, v))
                        right_terms.append((le, -v))
        else:
            pooled = _downscale_2d(img, DOWNSCALE_FACTOR)
            vals = (pooled * (GRAY_LEVELS - 1)).astype(int) if GRAY_LEVELS != -1 else pooled
            Hp, Wp = vals.shape[0], vals.shape[1]
            right_terms = []
            if _N_CHANNELS == 1:
                for r in range(Hp):
                    for c in range(Wp):
                        v = float(vals[r, c])
                        ge, le = chain_idx[(r, c)]
                        right_terms.append((ge, v))
                        right_terms.append((le, -v))
            else:
                for r in range(Hp):
                    for c in range(Wp):
                        for ch in range(_N_CHANNELS):
                            v = float(vals[r, c, ch])
                            ge, le = chain_idx[(r, c, ch)]
                            right_terms.append((ge, v))
                            right_terms.append((le, -v))

        right_lcs = aml.LCS(right_terms, cmanager)

        pDuple = aml.Duple(left_c[y], right_lcs, True, 0, REGION_FOR_CLASS[y])
        pDuple.idx = idx
        pDuple.weight = 1.0

        neg_list = []
        for k in CLASS_VALUES:
            if k == y:
                continue
            nDuple = aml.Duple(left_c[k], right_lcs, False, 0, REGION_FOR_CLASS[k])
            neg_list.append(nDuple)
        pDuple.n = neg_list

        all_pos.append(pDuple)

        if (idx + 1) % 500 == 0 or idx == N - 1:
            print(f"  {tag}: {idx + 1}/{N}", end="\r", flush=True)

    print()
    all_neg = [n for p in all_pos for n in p.n]
    return all_pos, all_neg

# -----------------------------
# Duple generation
# -----------------------------
def generateDuples(cmanager):
    global LABEL_CONST

    print(f"DATASET_NAME={DATASET_NAME}  ({'3D' if IS_3D else '2D'}, task={_INFO['task']})")
    print(f"RESOLUTION={RESOLUTION}  DOWNSCALE_FACTOR={DOWNSCALE_FACTOR}  GRAY_LEVELS={GRAY_LEVELS}  "
          f"n_channels={_N_CHANNELS}  classes={CLASS_VALUES}")

    train_images, train_labels, test_images, test_labels = load_medmnist_train_test()
    print(f"Loaded {DATASET_NAME}: {train_images.shape[0]} train "
          f"(add_validation={ADD_VALIDATION_TO_TRAINING_SET}), {test_images.shape[0]} test, "
          f"image shape {train_images.shape[1:]}")

    # LEFT: label constants and segments
    LABEL_CONST = {d: getOrSetConstantIndex(cmanager, f"Label[{d}]") for d in CLASS_VALUES}
    left_c = {d: aml.LCS([LABEL_CONST[d]], cmanager) for d in CLASS_VALUES}

    # RIGHT: chain indices, one pair per pixel (or per pixel+channel, or per voxel)
    chain_idx = {}
    if IS_3D:
        D, H, W = train_images.shape[1], train_images.shape[2], train_images.shape[3]
        Dp = _scaled_dim(D, DOWNSCALE_FACTOR)
        Hp = _scaled_dim(H, DOWNSCALE_FACTOR)
        Wp = _scaled_dim(W, DOWNSCALE_FACTOR)
        for d in range(Dp):
            for r in range(Hp):
                for c in range(Wp):
                    chain_idx[(d, r, c)] = (
                        getOrSetChainIndex(cmanager, f"PX[{d},{r},{c}][ge]"),
                        getOrSetChainIndex(cmanager, f"PX[{d},{r},{c}][le]"),
                    )
    else:
        H, W = train_images.shape[1], train_images.shape[2]
        Hp = _scaled_dim(H, DOWNSCALE_FACTOR)
        Wp = _scaled_dim(W, DOWNSCALE_FACTOR)
        if _N_CHANNELS == 1:
            for r in range(Hp):
                for c in range(Wp):
                    chain_idx[(r, c)] = (
                        getOrSetChainIndex(cmanager, f"PX[{r},{c}][ge]"),
                        getOrSetChainIndex(cmanager, f"PX[{r},{c}][le]"),
                    )
        else:
            for r in range(Hp):
                for c in range(Wp):
                    for ch in range(_N_CHANNELS):
                        chain_idx[(r, c, ch)] = (
                            getOrSetChainIndex(cmanager, f"PX[{r},{c}][{ch}][ge]"),
                            getOrSetChainIndex(cmanager, f"PX[{r},{c}][{ch}][le]"),
                        )

    print("Building training duples...")
    train_pos, train_neg = _build_duples(train_images, train_labels, cmanager, left_c, chain_idx, tag="train")
    print("Building test duples...")
    test_pos, test_neg = _build_duples(test_images, test_labels, cmanager, left_c, chain_idx, tag="test")

    with open(f"test_set_index_MEDMNIST_{DATASET_NAME}_{RESOLUTION}_SEED_{RANDOM_SEED}.txt", "w") as f:
        for p in test_pos:
            f.write(f"{p.idx}\n")

    return train_pos, train_neg, test_pos, test_neg
