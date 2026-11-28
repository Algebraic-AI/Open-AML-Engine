/*
 * ----------------------------------------------------------------------------
 *
 *        A L G E B R A I C   A I
 *
 * Copyright (C) 2026 Algebraic AI
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 * ----------------------------------------------------------------------------
 */

#pragma once

#include <inttypes.h>
#include <stdbool.h>

#include "cbar.h"
#include "chains.h"
#include "ucsegment_structs.h"
#include "lcsegment_structs.h"

typedef struct CS {
    segmentHead* constants;
    uint32_t* constants_as_array;
    Chain* chains_as_dict;
    uint32_t len;
    uint32_t chains_len;
} CS;

typedef UCSegment UCS;
typedef LCSegment LCS;

typedef struct LCS_mut {
    segmentHead** constants;
    Chain* chains;
    uint32_t chains_len;
} LCS_mut;

typedef struct Atom {
    UCS* ucs;
    segmentHead** trace;
} Atom;

typedef struct Tracer {
    LCS_mut* indicators;
    UCS** atomIndicators;
    uint32_t indicators_len;
    uint32_t atomIndicators_len;
} Tracer;

typedef struct Atomization {
    Atom* atoms;
    uint32_t len;
} Atomization;

typedef struct Atom_s {
    UCS* ucs;
    segmentHead* trace;
    uint32_t epoch;
    uint32_t G;
    uint32_t gen;
    uint32_t ID;
} Atom_s;

typedef struct Atomization_s {
    Atom_s* atoms;
    uint32_t len;
    bool cloned_ucs; // True: ucs has been cloned during linking, its ucs needs to be deleted on cleanup
    // Epoch when crossPositiveDuples started: atoms with a higher epoch were created in C and own
    // their ucs; the others point to ucs owned by Python. UINT32_MAX until crossPositiveDuples sets it
    uint32_t epoch_on_entry;
} Atomization_s;

void calculateTraceOfAtom(const Tracer* tracer, Atom* at, generalSegmentManager* gsm);
int segment_chooseItemIn_withBuffer(segmentHead* out, int* buffer);
