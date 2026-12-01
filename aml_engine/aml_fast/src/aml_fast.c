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

#include "aml_fast.h"

#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bitarrays.h"
#include "aml_errors.h"
#include "cbar.h"
#include "hashMap.h"

#define IGNORE_ERROR_B true

#define MIN(X, Y) (((X) < (Y)) ? (X) : (Y))
#define MAX(X, Y) (((X) > (Y)) ? (X) : (Y))

#define __maybe_unused __attribute__((unused))


#define IF_THEN_WARN(check, message, ...)         \
    {                                             \
        if (check) {                              \
            const char* COLOR_RED = "\033[1;31m"; \
            const char* COLOR_RESET = "\033[0m";  \
            printf("%s", COLOR_RED);              \
            printf(message, ##__VA_ARGS__);       \
            printf("%s", COLOR_RESET);            \
            printf("\n");                         \
        }                                         \
    }

const uint32_t MAX_MEMBLOCK_SIZE = 16000000;

struct CrossPositiveDuples_Params {
    bool calculate_redundancy;
    bool remove_repetitions;
    bool verbose;
    bool use_tracehelper;
    float simplify_threshold;
    bool ignore_single_const_ucs;
    bool enforce_sixth_axiom;
};

typedef struct Space {
    LCS** cset;
    segmentHead*** freeTrace;
    segmentHead*** trace;
    uint32_t len;
} Space;

typedef struct Duples {
    LCS* R;
    LCS* L;
    int* hyp;
    uint32_t len;
} Duples;

// ----------------------------

// Perform binary search of value in array and returns its index.
// Return length if the value cannot be found in array.
// Array must be sorted.
static uint32_t array_index(uint32_t array[], uint32_t length, uint32_t value)
{
    if (length == 0) return 0;
    if (value < length && array[value] == value) return value;  // short-circuit

    int32_t l = 0;
    int32_t r = length - 1;

    while (l <= r) {
        int32_t m = (r + l) / 2;
        if (array[m] < value) {
            l = m + 1;
        } else if (array[m] > value) {
            r = m - 1;
        } else {
            return m;
        }
    }
    return length;
}

static void array_indexes(
    segmentHead** result, uint32_t array[], uint32_t length, segmentHead* segmentOfConstants, bool mustBeInArray,
    generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, result);

    if (length == 0) return;
    if (segmentOfConstants == NULL) return;

    bool found = false;

    int32_t l = 0;
    int32_t r = 0;
    uint32_t c = 0;
    int32_t m = 0;

    int32_t prev_m = 0;
    int32_t n = length - 1;

    segmentWriter writer;
    segmentWriter_set(&writer, result, gsm);

    segmentReader reader;
    segmentReader_set(&reader, segmentOfConstants);
    while (segmentReader_nextItem(&reader)) {
        c = segmentReader_currentItem(&reader);
        if (c < length && array[c] == c) {
            // shortcut
            segmentWriter_addItem(&writer, c);
            prev_m = c + 1;
        } else {
            l = prev_m;
            r = n;
            found = false;
            while (l <= r) {
                m = (r + l) / 2;
                if (array[m] < c) {
                    l = m + 1;
                } else if (array[m] > c) {
                    r = m - 1;
                } else if (array[m] == c) {
                    segmentWriter_addItem(&writer, m);
                    prev_m = m + 1;
                    found = true;
                    break;
                }
            }
            IF_THEN_ABORT(!found && mustBeInArray, "c not in array");
        }
    }
}

static __maybe_unused void as_array(segmentHead* segment, uint32_t* arr)
{
    segmentReader reader;
    segmentReader_set(&reader, segment);
    uint32_t idx = 0;
    while (segmentReader_nextItem(&reader)) {
        arr[idx++] = segmentReader_currentItem(&reader);
    }
    assert(idx == (uint32_t)segment_countItems(segment));
}

static __maybe_unused void shuffle_array(uint32_t array[], uint32_t length)
{
    if (length > 1) {
        for (int i = length - 1; i > 0; --i) {
            int j = rand() % (i + 1);
            int temp = array[j];
            array[j] = array[i];
            array[i] = temp;
        }
    }
}

/* Fill segment with continues items from index beg to index end */
static void segment_fillWithRange(segmentHead** segment, int beg, int end, generalSegmentManager* gsm)
{
    int __maybe_unused iH = -1;
    int __maybe_unused unit = -1;
    segmentWriter writer;
    segmentWriter_set(&writer, segment, gsm);
    for (int idx = beg; idx < end; ++idx) {
        segmentWriter_addItemRepeatedExclusiveUse(&writer, idx, &iH, &unit);
    }
}

// ----------------------------

Space* linkSpace(
    uint32_t sp_len, segmentHead* sp_cset_constants[], uint32_t sp_cset_chains_len[], ChainId_t sp_cset_chains_id[],
    ChainVal_t sp_cset_chains_value[], ChainCon_t sp_cset_chains_constant[], segmentHead** sp_ftrace[],
    segmentHead** sp_trace[])
{
    Space* space = malloc(sizeof(Space));

    space->len = sp_len;
    space->cset = (LCS**)malloc(sp_len * sizeof(LCS*));

    space->freeTrace = malloc(sp_len * sizeof(segmentHead**));
    space->trace = malloc(sp_len * sizeof(segmentHead**));

    uint32_t idx = 0;
    for (uint32_t k = 0; k < sp_len; ++k) {
        space->cset[k] = (LCS*)malloc(sizeof(LCS));
        space->cset[k]->constants = sp_cset_constants[k];
        space->cset[k]->chains_len = sp_cset_chains_len[k];
        space->cset[k]->chains = malloc(sp_cset_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < sp_cset_chains_len[k]; ++j) {
            space->cset[k]->chains[j].id = sp_cset_chains_id[idx];
            space->cset[k]->chains[j].value = sp_cset_chains_value[idx];
            space->cset[k]->chains[j].constant = sp_cset_chains_constant[idx];
            ++idx;
        }
    }

    for (uint32_t k = 0; k < sp_len; ++k) {
        IF_THEN_ABORT(*sp_ftrace[k] != NULL, "output sp_ftrace[k] must be empty on entry");
        space->freeTrace[k] = sp_ftrace[k];
        IF_THEN_ABORT(*sp_trace[k] != NULL, "output sp_trace[k] must be empty on entry");
        space->trace[k] = sp_trace[k];
    }

    return space;
}

void unlinkSpace(Space* space)
{
    for (uint32_t k = 0; k < space->len; ++k) {
        free(space->cset[k]->chains);
        free(space->cset[k]);
    }
    free(space->cset);
    free(space->freeTrace);
    free(space->trace);
    free(space);
}

// ----------------------------

Space* linkSpace_lcs(uint32_t sp_len, LCS* sp_cset_lcs[], segmentHead** sp_ftrace[], segmentHead** sp_trace[])
{
    Space* space = malloc(sizeof(Space));
    space->len = sp_len;
    space->cset = (LCS**)malloc(sp_len * sizeof(LCS*));
    space->freeTrace = malloc(sp_len * sizeof(segmentHead**));
    space->trace = malloc(sp_len * sizeof(segmentHead**));

    for (uint32_t k = 0; k < sp_len; ++k) {
        space->cset[k] = sp_cset_lcs[k];
    }

    for (uint32_t k = 0; k < sp_len; ++k) {
        IF_THEN_ABORT(*sp_ftrace[k] != NULL, "output sp_ftrace[k] must be empty on entry");
        space->freeTrace[k] = sp_ftrace[k];
        IF_THEN_ABORT(*sp_trace[k] != NULL, "output sp_trace[k] must be empty on entry");
        space->trace[k] = sp_trace[k];
    }

    return space;
}

void unlinkSpace_lcs(Space* space)
{
    free(space->cset);
    free(space->freeTrace);
    free(space->trace);
    free(space);
}

// ----------------------------

Tracer* linkTracer(
    uint32_t tr_ind_len, segmentHead** tr_ind_constants[], uint32_t tr_ind_chains_len[], ChainId_t tr_ind_chains_id[],
    ChainVal_t tr_ind_chains_value[], ChainCon_t tr_ind_chains_constant[], uint32_t tr_atind_len,
    segmentHead* tr_atind_constants[], uint32_t tr_atind_chains_len[], ChainId_t tr_atind_chains_id[],
    ChainVal_t tr_atind_chains_value[], ChainCon_t tr_atind_chains_constant[])
{
    Tracer* tracer = malloc(sizeof(Tracer));

    tracer->indicators_len = tr_ind_len;
    tracer->indicators = (LCS_mut*)malloc(tr_ind_len * sizeof(LCS_mut));

    tracer->atomIndicators_len = tr_atind_len;
    tracer->atomIndicators = (UCS**)malloc(tr_atind_len * sizeof(UCS*));

    uint32_t idx = 0;
    for (uint32_t k = 0; k < tr_ind_len; ++k) {
        tracer->indicators[k].constants = tr_ind_constants[k];
        tracer->indicators[k].chains_len = tr_ind_chains_len[k];
        tracer->indicators[k].chains = malloc(tr_ind_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < tr_ind_chains_len[k]; ++j) {
            tracer->indicators[k].chains[j].id = tr_ind_chains_id[idx];
            tracer->indicators[k].chains[j].value = tr_ind_chains_value[idx];
            tracer->indicators[k].chains[j].constant = tr_ind_chains_constant[idx];
            ++idx;
        }
    }
    idx = 0;
    for (uint32_t k = 0; k < tr_atind_len; ++k) {
        tracer->atomIndicators[k] = (UCS*)malloc(sizeof(UCS));
        tracer->atomIndicators[k]->isolatedConstants = tr_atind_constants[k];
        tracer->atomIndicators[k]->chains_len = tr_atind_chains_len[k];
        tracer->atomIndicators[k]->chains = malloc(tr_atind_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < tr_atind_chains_len[k]; ++j) {
            tracer->atomIndicators[k]->chains[j].id = tr_atind_chains_id[idx];
            tracer->atomIndicators[k]->chains[j].value = tr_atind_chains_value[idx];
            tracer->atomIndicators[k]->chains[j].constant = tr_atind_chains_constant[idx];
            ++idx;
        }
    }

    return tracer;
}

void unlinkTracer(Tracer* tracer)
{
    for (uint32_t k = 0; k < tracer->indicators_len; ++k) {
        free(tracer->indicators[k].chains);
    }
    for (uint32_t k = 0; k < tracer->atomIndicators_len; ++k) {
        free(tracer->atomIndicators[k]->chains);
        free(tracer->atomIndicators[k]);
    }
    free(tracer->indicators);
    free(tracer->atomIndicators);
    free(tracer);
}

Tracer* linkTracer_ucs(
    uint32_t tr_ind_len, segmentHead** tr_ind_constants[], uint32_t tr_ind_chains_len[], ChainId_t tr_ind_chains_id[],
    ChainVal_t tr_ind_chains_value[], ChainCon_t tr_ind_chains_constant[], uint32_t tr_atind_len, UCS* tr_atind_ucs[])
{
    Tracer* tracer = malloc(sizeof(Tracer));

    tracer->indicators_len = tr_ind_len;
    tracer->indicators = malloc(tr_ind_len * sizeof(LCS));

    tracer->atomIndicators_len = tr_atind_len;
    tracer->atomIndicators = (UCS**)malloc(tr_atind_len * sizeof(UCS*));

    uint32_t idx = 0;
    for (uint32_t k = 0; k < tr_ind_len; ++k) {
        tracer->indicators[k].constants = tr_ind_constants[k];
        tracer->indicators[k].chains_len = tr_ind_chains_len[k];
        tracer->indicators[k].chains = malloc(tr_ind_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < tr_ind_chains_len[k]; ++j) {
            tracer->indicators[k].chains[j].id = tr_ind_chains_id[idx];
            tracer->indicators[k].chains[j].value = tr_ind_chains_value[idx];
            tracer->indicators[k].chains[j].constant = tr_ind_chains_constant[idx];
            ++idx;
        }
    }
    for (uint32_t k = 0; k < tr_atind_len; ++k) {
        tracer->atomIndicators[k] = tr_atind_ucs[k];
    }

    return tracer;
}

void unlinkTracer_ucs(Tracer* tracer)
{
    for (uint32_t k = 0; k < tracer->indicators_len; ++k) {
        free(tracer->indicators[k].chains);
    }
    free(tracer->indicators);
    free(tracer->atomIndicators);
    free(tracer);
}

Atomization* linkAtomization(
    uint32_t atomization_len, segmentHead* atomization_at_ucs_constants[], uint32_t atomization_at_ucs_chains_len[],
    ChainId_t atomization_at_ucs_chains_id[], ChainVal_t atomization_at_ucs_chains_value[],
    ChainCon_t atomization_at_ucs_chains_constant[], segmentHead** atomization_at_trace[])
{
    Atomization* atomization = malloc(sizeof(Atomization));

    atomization->len = atomization_len;
    atomization->atoms = malloc(atomization_len * sizeof(Atom));

    uint32_t idx = 0;
    for (uint32_t k = 0; k < atomization_len; ++k) {
        atomization->atoms[k].ucs = (UCS*)calloc(1, sizeof(UCS));
        atomization->atoms[k].trace = atomization_at_trace[k];
        atomization->atoms[k].ucs->isolatedConstants = atomization_at_ucs_constants[k];
        atomization->atoms[k].ucs->chains_len = atomization_at_ucs_chains_len[k];
        atomization->atoms[k].ucs->chains = malloc(atomization_at_ucs_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < atomization_at_ucs_chains_len[k]; ++j) {
            atomization->atoms[k].ucs->chains[j].id = atomization_at_ucs_chains_id[idx];
            atomization->atoms[k].ucs->chains[j].value = atomization_at_ucs_chains_value[idx];
            atomization->atoms[k].ucs->chains[j].constant = atomization_at_ucs_chains_constant[idx];
            ++idx;
        }
    }

    return atomization;
}

void unlinkAtomization(Atomization* atomization)
{
    for (uint32_t k = 0; k < atomization->len; ++k) {
        // NOTE: traces and isolated constants are allocated from Python
        IF_THEN_ABORT(atomization->atoms[k].ucs->cache, "UCS cache must be empty");
        free(atomization->atoms[k].ucs->chains);
        free(atomization->atoms[k].ucs);
    }
    free(atomization->atoms);
    free(atomization);
}

Atomization* linkAtomization_ucs(
    uint32_t atomization_len, UCS* atomization_at_ucs[], segmentHead** atomization_at_trace[])
{
    Atomization* atomization = malloc(sizeof(Atomization));

    atomization->len = atomization_len;
    atomization->atoms = malloc(atomization_len * sizeof(Atom));

    for (uint32_t k = 0; k < atomization_len; ++k) {
        atomization->atoms[k].ucs = atomization_at_ucs[k];
        atomization->atoms[k].trace = atomization_at_trace[k];
    }

    return atomization;
}

void unlinkAtomization_ucs(Atomization* atomization)
{
    free(atomization->atoms);
    free(atomization);
}

Atomization_s* linkAtomization_s(
    uint32_t atomization_len, segmentHead* atomization_at_ucs_constants[], uint32_t atomization_at_ucs_chains_len[],
    ChainId_t atomization_at_ucs_chains_id[], ChainVal_t atomization_at_ucs_chains_value[],
    ChainCon_t atomization_at_ucs_chains_constant[], segmentHead* atomization_at_trace[], uint32_t atomization_epoch[],
    uint32_t atomization_G[], uint32_t atomization_gen[], generalSegmentManager* gsm)
{
    Atomization_s* atomization = malloc(sizeof(Atomization_s));

    atomization->len = atomization_len;
    atomization->atoms = calloc(atomization_len, sizeof(Atom_s));
    atomization->cloned_ucs = true;
    atomization->epoch_on_entry = UINT32_MAX;

    uint32_t idx = 0;
    for (uint32_t k = 0; k < atomization_len; ++k) {
        segment_clone_to(&atomization->atoms[k].trace, atomization_at_trace[k], gsm);
        atomization->atoms[k].ucs = (UCS*)calloc(1, sizeof(UCS));
        segment_clone_to(&atomization->atoms[k].ucs->isolatedConstants, atomization_at_ucs_constants[k], gsm);
        atomization->atoms[k].ucs->chains_len = atomization_at_ucs_chains_len[k];
        if (atomization_at_ucs_chains_len[k] == 0) {
            atomization->atoms[k].ucs->chains = NULL;
        } else {
            atomization->atoms[k].ucs->chains = malloc(atomization_at_ucs_chains_len[k] * sizeof(Chain));
            for (uint32_t j = 0; j < atomization_at_ucs_chains_len[k]; ++j) {
                atomization->atoms[k].ucs->chains[j].id = atomization_at_ucs_chains_id[idx];
                atomization->atoms[k].ucs->chains[j].value = atomization_at_ucs_chains_value[idx];
                atomization->atoms[k].ucs->chains[j].constant = atomization_at_ucs_chains_constant[idx];
                ++idx;
            }
        }
        atomization->atoms[k].epoch = atomization_epoch[k];
        atomization->atoms[k].G = atomization_G[k];
        atomization->atoms[k].gen = atomization_gen[k];
    }

    return atomization;
}

void unlinkAtomization_s(Atomization_s* atomization, generalSegmentManager* gsm)
{
    for (uint32_t k = 0; k < atomization->len; ++k) {
        generalSegmentManager_returnSegment(gsm, &atomization->atoms[k].trace);
        generalSegmentManager_returnSegment(gsm, &atomization->atoms[k].ucs->isolatedConstants);
        free(atomization->atoms[k].ucs->chains);
        IF_THEN_ABORT(atomization->atoms[k].ucs->cache, "UCS cache must be empty");
        free(atomization->atoms[k].ucs);
    }
    free(atomization->atoms);
    free(atomization);
}

Atomization_s* linkAtomization_s_ucs(
    uint32_t atomization_len, UCS* atomization_at_ucs[], segmentHead* atomization_at_trace[],
    uint32_t atomization_epoch[], uint32_t atomization_G[], uint32_t atomization_gen[], generalSegmentManager* gsm)
{
    Atomization_s* atomization = malloc(sizeof(Atomization_s));

    atomization->atoms = calloc(atomization_len, sizeof(Atom_s));
    atomization->len = atomization_len;
    atomization->cloned_ucs = false;
    atomization->epoch_on_entry = UINT32_MAX;

    for (uint32_t k = 0; k < atomization_len; ++k) {
        segment_clone_to(&atomization->atoms[k].trace, atomization_at_trace[k], gsm);
        atomization->atoms[k].ucs = atomization_at_ucs[k];
        atomization->atoms[k].epoch = atomization_epoch[k];
        atomization->atoms[k].G = atomization_G[k];
        atomization->atoms[k].gen = atomization_gen[k];
    }

    return atomization;
}

void unlinkAtomization_s_ucs(Atomization_s* atomization, generalSegmentManager* gsm)
{
    for (uint32_t k = 0; k < atomization->len; ++k) {
        // NOTE: ucs allocated in Python are older than the entry epoch
        //       new atoms from atomUnion have a more recent (higher) epoch
        if (atomization->atoms[k].epoch > atomization->epoch_on_entry) {
            generalSegmentManager_returnSegment(gsm, &atomization->atoms[k].ucs->isolatedConstants);
            free(atomization->atoms[k].ucs->chains);
            IF_THEN_ABORT(atomization->atoms[k].ucs->cache, "UCS cache must be empty");
            free(atomization->atoms[k].ucs);
        }
        generalSegmentManager_returnSegment(gsm, &atomization->atoms[k].trace);
    }
    free(atomization->atoms);
    free(atomization);
}

void extractAtomization_s(
    Atomization_s* atomization, segmentHead** at_ucs_constants[], segmentHead** at_trace[], uint32_t at_chains_len[],
    uint32_t at_epoch[], uint32_t at_G[], uint32_t at_gen[])
{
    for (uint32_t idx = 0; idx < atomization->len; ++idx) {
        assert(!*at_ucs_constants[idx]);
        assert(!*at_trace[idx]);

        *at_ucs_constants[idx] = atomization->atoms[idx].ucs->isolatedConstants;
        atomization->atoms[idx].ucs->isolatedConstants = NULL;

        *at_trace[idx] = atomization->atoms[idx].trace;
        atomization->atoms[idx].trace = NULL;

        at_chains_len[idx] = atomization->atoms[idx].ucs->chains_len;

        at_epoch[idx] = atomization->atoms[idx].epoch;
        at_G[idx] = atomization->atoms[idx].G;
        at_gen[idx] = atomization->atoms[idx].gen;
    }
}

void extractChain_s(
    Atomization_s* atomization, uint32_t idx, uint32_t chains_len, ChainId_t at_chains_id[],
    ChainCon_t at_chains_constant[], ChainVal_t at_chains_value[])
{
    IF_THEN_ABORT(chains_len != atomization->atoms[idx].ucs->chains_len, "Wrong chain length");
    for (uint32_t ch = 0; ch < atomization->atoms[idx].ucs->chains_len; ++ch) {
        at_chains_id[ch] = atomization->atoms[idx].ucs->chains[ch].id;
        at_chains_constant[ch] = atomization->atoms[idx].ucs->chains[ch].constant;
        at_chains_value[ch] = atomization->atoms[idx].ucs->chains[ch].value;
    }
}

CS* linkCS_constants(
    segmentHead* cs_constants, uint32_t cs_chains_len, ChainId_t cs_chains_as_dict_id[],
    ChainVal_t cs_chains_as_dict_value[], ChainCon_t cs_chains_as_dict_constant[])
{
    CS* cs = malloc(sizeof(CS));
    cs->constants = cs_constants;
    cs->len = segment_countItems(cs_constants);
    cs->constants_as_array = malloc(cs->len * sizeof(uint32_t));
    as_array(cs_constants, cs->constants_as_array);
    cs->chains_len = cs_chains_len;
    cs->chains_as_dict = malloc(cs_chains_len * sizeof(Chain));
    for (uint32_t tr = 0; tr < cs_chains_len; ++tr) {
        cs->chains_as_dict[tr].id = cs_chains_as_dict_id[tr];
        cs->chains_as_dict[tr].value = cs_chains_as_dict_value[tr];
        cs->chains_as_dict[tr].constant = cs_chains_as_dict_constant[tr];
    }
    return cs;
}

void unlinkCS_constants(CS* cs)
{
    free(cs->chains_as_dict);
    free(cs->constants_as_array);
    free(cs);
}

static LCS* linkLCS(
    uint32_t lcs_len, segmentHead* lcs_constants[], uint32_t lcs_chains_len[], ChainId_t lcs_chains_id[],
    ChainVal_t lcs_chains_value[], ChainCon_t lcs_chains_constant[])
{
    LCS* lcs = malloc(lcs_len * sizeof(LCS));

    uint32_t idx = 0;
    for (uint32_t k = 0; k < lcs_len; ++k) {
        lcs[k].constants = lcs_constants[k];
        lcs[k].chains_len = lcs_chains_len[k];
        lcs[k].chains = malloc(lcs_chains_len[k] * sizeof(Chain));
        for (uint32_t j = 0; j < lcs_chains_len[k]; ++j) {
            lcs[k].chains[j].id = lcs_chains_id[idx];
            lcs[k].chains[j].value = lcs_chains_value[idx];
            lcs[k].chains[j].constant = lcs_chains_constant[idx];
            ++idx;
        }
    }

    return lcs;
}

static void unlinkLCS(LCS* lcs, uint32_t lcs_len)
{
    for (uint32_t k = 0; k < lcs_len; ++k) {
        free(lcs[k].chains);
    }
    free(lcs);
}

Duples* linkDuple(
    uint32_t rel_len, segmentHead* L_constants[], uint32_t L_chains_len[], ChainId_t L_chains_id[],
    ChainVal_t L_chains_value[], ChainCon_t L_chains_constant[], segmentHead* R_constants[], uint32_t R_chains_len[],
    ChainId_t R_chains_id[], ChainVal_t R_chains_value[], ChainCon_t R_chains_constant[], int rel_hyp[])
{
    Duples* rels = malloc(sizeof(Duples));
    rels->L = linkLCS(rel_len, L_constants, L_chains_len, L_chains_id, L_chains_value, L_chains_constant);
    rels->R = linkLCS(rel_len, R_constants, R_chains_len, R_chains_id, R_chains_value, R_chains_constant);
    rels->hyp = (int*)malloc(rel_len * sizeof(int));
    for (uint32_t pr = 0; pr < rel_len; ++pr) {
        rels->hyp[pr] = rel_hyp[pr];
    }
    rels->len = rel_len;

    return rels;
}

void unlinkDuple(Duples* rels)
{
    unlinkLCS(rels->L, rels->len);
    unlinkLCS(rels->R, rels->len);
    free(rels->hyp);
    free(rels);
}

static bool isDisjoint(const UCS* ucs, const LCS* lcs)
{
    if (!segment_isDisjoint(ucs->isolatedConstants, lcs->constants)) {
        return false;
    }

    if (lcs->chains_len <= 0) return true;

    uint32_t lcs_idx = 0;
    for (uint32_t k = 0; k < ucs->chains_len; ++k) {
        // NOTE: implicit casting from ChainId_t to uint32_t
        uint32_t chaink = ucs->chains[k].id;
        if (chaink < lcs->chains_len && lcs->chains[chaink].id == chaink) {
            lcs_idx = chaink;
        }
        while (lcs->chains[lcs_idx].id < chaink) {
            ++lcs_idx;
            if (lcs_idx == lcs->chains_len) return true;
        }
        if (lcs->chains[lcs_idx].id == chaink) {
            if (lcs->chains[lcs_idx].value >= ucs->chains[k].value) {
                return false;
            }
        }
    }

    return true;
}

static bool isSubset(const LCS* left, const LCS_mut* right, generalSegmentManager* gsm)
{
    if (right->chains_len <= 0) {
        return segment_inSegment(left->constants, *right->constants);
    }

    uint32_t* buffer = NULL;
    uint32_t buffer_idx = 0;

    uint32_t idx_r = 0;
    for (uint32_t idx_l = 0; idx_l < left->chains_len; ++idx_l) {
        if (idx_r == right->chains_len) {
            if (buffer) free(buffer);
            return false;
        } else {
            while (right->chains[idx_r].id < left->chains[idx_l].id) {
                ++idx_r;
                if (idx_r == right->chains_len) {
                    if (buffer) free(buffer);
                    return false;
                }
            }
            if (right->chains[idx_r].id == left->chains[idx_l].id) {
                if (right->chains[idx_r].value < left->chains[idx_l].value) {
                    if (buffer) free(buffer);
                    return false;
                } else {
                    if (!buffer) buffer = malloc(left->chains_len * sizeof(uint32_t));
                    buffer[buffer_idx] = left->chains[idx_l].constant;
                    ++buffer_idx;
                }

            } else if (right->chains[idx_r].id > left->chains[idx_l].id) {
                if (buffer) free(buffer);
                return false;
            }
        }
    }

    segmentHead* aux = NULL;
    segmentWriter writer;
    segmentWriter_set(&writer, &aux, gsm);
    segmentWriter_cloneFrom(&writer, *right->constants);
    for (uint32_t k = 0; k < buffer_idx; ++k) segmentWriter_addItem(&writer, buffer[k]);
    bool ret = segment_inSegment(left->constants, aux);
    generalSegmentManager_returnSegment(gsm, &aux);
    if (buffer) free(buffer);
    return ret;
}

/* Add src to dst.
 * dst is modified. */
static bool addChains(LCS_mut* dst, const LCS* src, generalSegmentManager* gsm)
{
    bool modified = false;

    segmentWriter writer;
    segmentWriter_set(&writer, dst->constants, gsm);
    modified = segmentWriter_addSegment(&writer, src->constants);

    if (src->chains_len > 0) {
        const uint32_t max_num_chains = dst->chains_len + src->chains_len;
        Chain* ret = malloc(max_num_chains * sizeof(Chain));
        uint32_t ret_idx = 0;  // aux
        uint32_t src_idx = 0;  // i
        uint32_t dst_idx = 0;  // j

        while (src_idx < src->chains_len || dst_idx < dst->chains_len) {
            if (src_idx == src->chains_len) {
                for (uint32_t k = dst_idx; k < dst->chains_len; ++k) {
                    ret[ret_idx++] = dst->chains[k];
                }
                break;
            }
            if (dst_idx == dst->chains_len) {
                for (uint32_t k = src_idx; k < src->chains_len; ++k) {
                    ret[ret_idx++] = src->chains[k];
                }
                modified = true;
                break;
            }

            if (dst->chains[dst_idx].id < src->chains[src_idx].id) {
                ret[ret_idx] = dst->chains[dst_idx];
                ++ret_idx;
                ++dst_idx;
            } else if (dst->chains[dst_idx].id > src->chains[src_idx].id) {
                ret[ret_idx] = src->chains[src_idx];
                ++ret_idx;
                ++src_idx;
                modified = true;
            } else {
                if (dst->chains[dst_idx].value >= src->chains[src_idx].value) {
                    ret[ret_idx] = dst->chains[dst_idx];
                } else {
                    ret[ret_idx] = src->chains[src_idx];
                    modified = true;
                }
                ++ret_idx;
                ++dst_idx;
                ++src_idx;
            }
        }

        free(dst->chains);
        ret = realloc(ret, ret_idx * sizeof(Chain));
        dst->chains = ret;
        dst->chains_len = ret_idx;
    }
    return modified;
}

static segmentHead* getFreeTraceOfTerm(const LCS* cset, const Tracer* tracer, generalSegmentManager* gsm)
{
    segmentHead* ret = NULL;
    segmentWriter writer;
    segmentWriter_set(&writer, &ret, gsm);

    for (uint32_t k = 0; k < tracer->indicators_len; ++k) {
        if (isSubset(cset, &tracer->indicators[k], gsm)) {
            segmentWriter_addItem(&writer, k);
        }
    }

    uint32_t shift = tracer->indicators_len;
    for (uint32_t k = 0; k < tracer->atomIndicators_len; ++k) {
        if (isDisjoint(tracer->atomIndicators[k], cset)) {
            segmentWriter_addItem(&writer, k + shift);
        }
    }

    return ret;
}

void freeTraceAll(Space* space, Tracer* tracer, generalSegmentManager* gsm, bool onlyAtomIndicators)
{
    if (true) {
        /* Default */

        if (!onlyAtomIndicators) {
            #pragma omp parallel for
            for (uint32_t i = 0; i < space->len; ++i) {
                IF_THEN_ABORT(*space->freeTrace[i] != NULL, "output space->freeTrace[i] must be empty on entry");
                const LCS* cset = space->cset[i];
                segmentWriter writer;
                segmentWriter_set(&writer, space->freeTrace[i], gsm);

                for (uint32_t k = 0; k < tracer->indicators_len; ++k) {
                    if (isSubset(cset, &tracer->indicators[k], gsm)) {
                        segmentWriter_addItem(&writer, k);
                    }
                }
            }
        }

        #pragma omp parallel for
        for (uint32_t i = 0; i < space->len; ++i) {
            const LCS* cset = space->cset[i];
            segmentWriter writer;
            segmentWriter_set(&writer, space->freeTrace[i], gsm);
            uint32_t shift = tracer->indicators_len;
            for (uint32_t k = 0; k < tracer->atomIndicators_len; ++k) {
                if (isDisjoint(tracer->atomIndicators[k], cset)) {
                    segmentWriter_addItem(&writer, k + shift);
                }
            }
        }
    } else {
        /* With tiling to avoid cache misses */
        uint32_t tileSize = 5000;
        uint32_t blocks = (int)((tracer->indicators_len + tileSize - 1) / tileSize);

        if (!onlyAtomIndicators) {
            for (uint32_t b = 0; b < blocks; ++b) {
                #pragma omp parallel for
                for (uint32_t el = 0; el < space->len; ++el) {
                    const LCS* cset = space->cset[el];
                    segmentWriter writer;
                    uint32_t i = b * tileSize;
                    uint32_t f = MIN(tracer->indicators_len, (b + 1) * tileSize);
                    if (b == 0) {
                        IF_THEN_ABORT(*space->freeTrace[el] != NULL, "output space->freeTrace[el] must be empty on entry");
                    }
                    segmentWriter_set(&writer, space->freeTrace[el], gsm);
                    for (uint32_t k = i; k < f; ++k) {
                        if (isSubset(cset, &tracer->indicators[k], gsm)) {
                            segmentWriter_addItem(&writer, k);
                        }
                    }
                }
            }
        }

        uint32_t shift = tracer->indicators_len;
        blocks = (int)((tracer->atomIndicators_len + tileSize - 1) / tileSize);
        for (uint32_t b = 0; b < blocks; ++b) {
            #pragma omp parallel for
            for (uint32_t el = 0; el < space->len; ++el) {
                const LCS* cset = space->cset[el];
                segmentWriter writer;
                uint32_t i = b * tileSize;
                uint32_t f = MIN(tracer->atomIndicators_len, (b + 1) * tileSize);
                segmentWriter_set(&writer, space->freeTrace[el], gsm);
                for (uint32_t k = i; k < f; ++k) {
                    if (isDisjoint(tracer->atomIndicators[k], cset)) {
                        segmentWriter_addItem(&writer, k + shift);
                    }
                }
            }
        }
    }
}

void freeTraceAll_B(
    Space* space, uint32_t constants_arr[], uint32_t constants_len, segmentHead* constants_las[],
    segmentHead* allAtIndicators, int shift, generalSegmentManager* gsm)
{
    #pragma omp parallel for
    for (uint32_t elem_idx = 0; elem_idx < space->len; ++elem_idx) {
        segmentHead* term_atinds = NULL;

        segmentReader reader;
        segmentReader_set(&reader, space->cset[elem_idx]->constants);
        while (segmentReader_nextItem(&reader)) {
            uint32_t c = segmentReader_currentItem(&reader);
            uint32_t c_idx = array_index(constants_arr, constants_len, c);
            if (c_idx < constants_len) segment_add(&term_atinds, constants_las[c_idx], gsm);
        }

        segmentHead* term_atinds_inv = NULL;
        segment_subtract_to(&term_atinds_inv, allAtIndicators, term_atinds, gsm);

        segmentReader_set(&reader, term_atinds_inv);
        while (segmentReader_nextItem(&reader)) {
            uint32_t ind_idx = segmentReader_currentItem(&reader);
            segment_addItem(space->freeTrace[elem_idx], ind_idx + shift, gsm);
        }

        generalSegmentManager_returnSegment(gsm, &term_atinds);
        generalSegmentManager_returnSegment(gsm, &term_atinds_inv);
    }
}

static segmentHead* getFreeTraceOfIsolatedConstant(
    const Tracer* tracer, const uint32_t constant_idx, generalSegmentManager* gsm)
{
    LCS* constant = calloc(1, sizeof(LCS));
    segment_addItem(&constant->constants, constant_idx, gsm);

    segmentHead* trace = getFreeTraceOfTerm(constant, tracer, gsm);
    generalSegmentManager_returnSegment(gsm, &constant->constants);
    free(constant);
    return trace;
}

static segmentHead* getFreeTraceOfChainConstant(const Tracer* tracer, const Chain chain, generalSegmentManager* gsm)
{
    LCS* constant = calloc(1, sizeof(LCS));
    segment_addItem(&constant->constants, chain.constant, gsm);
    {
        constant->chains_len = 1;
        constant->chains = malloc(sizeof(Chain));
        constant->chains[0].id = chain.id;
        constant->chains[0].value = chain.value;
        constant->chains[0].constant = chain.constant;
    }

    segmentHead* trace = getFreeTraceOfTerm(constant, tracer, gsm);
    generalSegmentManager_returnSegment(gsm, &constant->constants);
    free(constant->chains);
    free(constant);
    return trace;
}

void calculateTraceOfAtom(const Tracer* tracer, Atom* at, generalSegmentManager* gsm)
{
    IF_THEN_ABORT(*at->trace != NULL, "caller must ensure the atom trace is empty");

    segmentWriter writer;
    segmentWriter_set(&writer, at->trace, gsm);

    segmentReader reader;
    segmentReader_set(&reader, at->ucs->isolatedConstants);
    while (segmentReader_nextItem(&reader)) {
        uint32_t constant_idx = segmentReader_currentItem(&reader);
        segmentHead* constant_trace = getFreeTraceOfIsolatedConstant(tracer, constant_idx, gsm);
        segmentWriter_addSegmentNoReturn(&writer, constant_trace);
        generalSegmentManager_returnSegment(gsm, &constant_trace);
    }

    for (uint32_t ch = 0; ch < at->ucs->chains_len; ++ch) {
        segmentHead* constant_trace = getFreeTraceOfChainConstant(tracer, at->ucs->chains[ch], gsm);
        segmentWriter_addSegmentNoReturn(&writer, constant_trace);
        generalSegmentManager_returnSegment(gsm, &constant_trace);
    }
}

static segmentHead* getTraceOfTerm(
    const LCS* term, const Tracer* tracer, Atomization* atomization, generalSegmentManager* gsm)
{
    segmentHead* trace = NULL;
    segmentWriter writer;
    segmentWriter_set(&writer, &trace, gsm);

    uint32_t num_indicators = tracer->indicators_len + tracer->atomIndicators_len;
    for (uint32_t j = 0; j < num_indicators; ++j) {
        segmentWriter_addItem(&writer, j);
    }

    for (uint32_t k = 0; k < atomization->len; ++k) {
        if (!isDisjoint(atomization->atoms[k].ucs, term)) {
            segmentWriter_intersectSegmentNoReturn(&writer, *atomization->atoms[k].trace);
        }
    }

    return trace;
}

void traceAllAtoms(Tracer* tracer, Atomization* atomization, generalSegmentManager* gsm)
{
    #pragma omp parallel for
    for (uint32_t k = 0; k < atomization->len; ++k) {
        calculateTraceOfAtom(tracer, &atomization->atoms[k], gsm);
    }
}

void traceAll(Space* space, Tracer* tracer, Atomization* atomization, generalSegmentManager* gsm)
{
    #pragma omp parallel for
    for (uint32_t k = 0; k < atomization->len; ++k) {
        calculateTraceOfAtom(tracer, &atomization->atoms[k], gsm);
    }

    #pragma omp parallel for
    for (uint32_t k = 0; k < space->len; ++k) {
        IF_THEN_ABORT(*space->trace[k] != NULL, "output space->trace[k] must be empty on entry");
        *space->trace[k] = getTraceOfTerm(space->cset[k], tracer, atomization, gsm);
    }
}

// Intersect the trace of each term with the trace of every new atom that is not disjoint
// from the term. The traces of the atoms must be calculated, and each term has its own trace
static void updateTracesOfTerms(
    uint32_t sp_len, LCS* const sp_cset[], segmentHead** sp_trace[], const Atomization* newAtoms,
    generalSegmentManager* gsm)
{
    for (uint32_t a = 0; a < newAtoms->len; ++a) {
        IF_THEN_ABORT(newAtoms->atoms[a].trace == NULL, "the trace of every new atom must be given");
    }

    #pragma omp parallel for
    for (uint32_t k = 0; k < sp_len; ++k) {
        IF_THEN_ABORT(sp_trace[k] == NULL, "the trace of every term must be given");
        for (uint32_t a = 0; a < newAtoms->len; ++a) {
            if (!isDisjoint(newAtoms->atoms[a].ucs, sp_cset[k])) {
                segmentWriter writer;
                segmentWriter_set(&writer, sp_trace[k], gsm);
                segmentWriter_intersectSegmentNoReturn(&writer, *newAtoms->atoms[a].trace);
            }
        }
    }
}

// Update the traces of the terms after newAtoms are added to the master. Each term is
// given by its constants and its chains, flattened in order over the terms
void updateTraces(
    uint32_t sp_len, segmentHead* sp_cset_constants[], uint32_t sp_cset_chains_len[], ChainId_t sp_cset_chains_id[],
    ChainVal_t sp_cset_chains_value[], ChainCon_t sp_cset_chains_constant[], segmentHead** sp_trace[],
    Atomization* newAtoms, generalSegmentManager* gsm)
{
    uint32_t chains_total = 0;
    for (uint32_t k = 0; k < sp_len; ++k) {
        chains_total += sp_cset_chains_len[k];
    }

    LCS* terms = malloc(sp_len * sizeof(LCS));
    LCS** cset = malloc(sp_len * sizeof(LCS*));
    Chain* chains = malloc(chains_total * sizeof(Chain));
    IF_THEN_ABORT(sp_len > 0 && (terms == NULL || cset == NULL), "out of memory");
    IF_THEN_ABORT(chains_total > 0 && chains == NULL, "out of memory");

    uint32_t idx = 0;
    for (uint32_t k = 0; k < sp_len; ++k) {
        terms[k].constants = sp_cset_constants[k];
        terms[k].chains = chains + idx;
        terms[k].chains_len = sp_cset_chains_len[k];
        for (uint32_t j = 0; j < sp_cset_chains_len[k]; ++j, ++idx) {
            chains[idx].id = sp_cset_chains_id[idx];
            chains[idx].value = sp_cset_chains_value[idx];
            chains[idx].constant = sp_cset_chains_constant[idx];
        }
        cset[k] = &terms[k];
    }

    updateTracesOfTerms(sp_len, cset, sp_trace, newAtoms, gsm);

    free(chains);
    free(cset);
    free(terms);
}

// The same, with the terms given directly as LCS (USE_FAST_LCSEGMENT)
void updateTraces_lcs(
    uint32_t sp_len, LCS* sp_cset_lcs[], segmentHead** sp_trace[], Atomization* newAtoms,
    generalSegmentManager* gsm)
{
    updateTracesOfTerms(sp_len, sp_cset_lcs, sp_trace, newAtoms, gsm);
}

void storeTracesOfConstants(
    segmentHead*** traces, uint32_t total_num_indicators, uint32_t constants_len, ChainCon_t constants[],
    int is_chain[], ChainId_t chain_id[], ChainVal_t chain_value[], Atomization* atomization,
    generalSegmentManager* gsm)
{
    {
        segmentHead* all_indicators = NULL;
        {
            segmentWriter writer;
            segmentWriter_set(&writer, &all_indicators, gsm);
            for (uint32_t j = 0; j < total_num_indicators; ++j) {
                segmentWriter_addItem(&writer, j);
            }
        }

        #pragma omp parallel for
        for (uint32_t c_idx = 0; c_idx < constants_len; ++c_idx) {
            LCS constant;
            Chain chains;
            constant.constants = NULL;
            segment_addItem(&constant.constants, constants[c_idx], gsm);
            constant.chains_len = is_chain[c_idx];
            if (is_chain[c_idx]) {
                constant.chains = &chains;
                constant.chains[0].id = chain_id[c_idx];
                constant.chains[0].value = chain_value[c_idx];
                constant.chains[0].constant = constants[c_idx];
            }

            {  // getTraceOfTerm
                segmentWriter writer;
                segmentWriter_set(&writer, traces[c_idx], gsm);
                segmentWriter_cloneFrom(&writer, all_indicators);

                for (uint32_t k = 0; k < atomization->len; ++k) {
                    if (!isDisjoint(atomization->atoms[k].ucs, &constant)) {
                        segmentWriter_intersectSegmentNoReturn(&writer, *atomization->atoms[k].trace);
                    }
                }
            }
            generalSegmentManager_returnSegment(gsm, &constant.constants);
        }
        generalSegmentManager_returnSegment(gsm, &all_indicators);
    }
}

typedef struct NodeI64AllTheKnowledge {
    ChainCon_t key;
    segmentHead* glas;
    ChainVal_t val;
    ChainId_t id;
    bool is_chain;
    bool inRequestedSet;
    segmentHead** trace;
    segmentHead** cotrace;
    ChainCon_t* constToSurrogate;
} NodeI64AllTheKnowledge;
char* MapI64AllTheKnowledge_getKey(pointer data) { return (char*)&((NodeI64AllTheKnowledge*)data)->key; }

void storeTracesOfConstants_withChains(
    segmentHead*** ret_traces, segmentHead*** ret_cotraces, ChainCon_t ret_constToSurrogate[],

    ChainId_t* chains_ids, ChainVal_t* chains_values, ChainCon_t* chains_constants, bool is_chain[],
    segmentHead* glas[], bool inRequestedSet[], uint32_t all_constants_len,

    uint32_t sortedChains_len, uint32_t* sortedChainsChains_len, ChainCon_t* sortedChains_constants,

    uint64_t total_indicators_len, Atomization* atomization,

    generalSegmentManager* gsm)
{
    // Create big map with all data by constants
    hashMap* megamap = hashMap_new(NULL, 42, &MapI64AllTheKnowledge_getKey);
    NodeI64AllTheKnowledge* arena_of_nodes =
        (NodeI64AllTheKnowledge*)malloc(all_constants_len * sizeof(NodeI64AllTheKnowledge));
    for (uint32_t k = 0; k < all_constants_len; ++k) {
        arena_of_nodes[k].key = chains_constants[k];
        arena_of_nodes[k].id = chains_ids[k];
        arena_of_nodes[k].val = chains_values[k];
        arena_of_nodes[k].glas = glas[k];
        arena_of_nodes[k].inRequestedSet = inRequestedSet[k];
        arena_of_nodes[k].is_chain = is_chain[k];

        arena_of_nodes[k].trace = ret_traces[k];
        arena_of_nodes[k].cotrace = ret_cotraces[k];
        arena_of_nodes[k].constToSurrogate = &ret_constToSurrogate[k];

        hashMapI64_map(megamap, arena_of_nodes[k].key, (pointer)&arena_of_nodes[k]);
    }

    // Beginning of the algorithm
    segmentHead* maxTrace = NULL;
    segment_fillWithRange(&maxTrace, 0, total_indicators_len, gsm);

    // Accumulator used to compute the index of the flat array of constants
    uint32_t* sortedChainsChains_len_accum = (uint32_t*)malloc(sortedChains_len * sizeof(uint32_t));
    if (sortedChains_len > 0) sortedChainsChains_len_accum[0] = 0;
    for (uint32_t idx = 1; idx < sortedChains_len; ++idx) {
        sortedChainsChains_len_accum[idx] = sortedChainsChains_len_accum[idx - 1] + sortedChainsChains_len[idx - 1];
    }

    #pragma omp parallel for
    for (uint32_t idx_sortedChains = 0; idx_sortedChains < sortedChains_len; ++idx_sortedChains) {
        segmentHead* trace = NULL;
        segmentHead* diftrace = NULL;
        segmentHead* toSurrogate = NULL;
        segment_clone_to(&trace, maxTrace, gsm);
        segment_clone_to(&diftrace, maxTrace, gsm);
        for (uint32_t idx_chain = 0; idx_chain < sortedChainsChains_len[idx_sortedChains]; ++idx_chain) {
            bool withAtoms = false;

            uint32_t idx_flat = sortedChainsChains_len_accum[idx_sortedChains] + idx_chain;
            ChainCon_t c = sortedChains_constants[idx_flat];

            NodeI64AllTheKnowledge* everything = hashMapI64_get(megamap, c);

            {
                LCSegment term = {0};
                Chain chain = {0};
                {  // Create LCSegement from constants c
                    segment_addItem(&term.constants, c, gsm);
                    if (everything->is_chain) {
                        term.chains_len = 1;
                        term.chains = &chain;
                        term.chains[0].constant = c;
                        term.chains[0].id = everything->id;
                        term.chains[0].value = everything->val;
                    }
                }

                segmentReader reader;
                segmentReader_set(&reader, everything->glas);
                while (segmentReader_nextItem(&reader)) {
                    int i = segmentReader_currentItem(&reader);
                    Atom* at = &atomization->atoms[i];
                    if (!isDisjoint(at->ucs, &term)) {
                        segment_intersect(&diftrace, *at->trace, gsm);
                        withAtoms = true;
                    }
                }

                generalSegmentManager_returnSegment(gsm, &term.constants);
            }

            {
                if (everything->inRequestedSet) {
                    segment_subtract_to(everything->cotrace, trace, diftrace, gsm);
                    segment_intersect(&trace, diftrace, gsm);
                    segment_clone_to(everything->trace, trace, gsm);
                    segment_clone_to(&diftrace, maxTrace, gsm);

                    segmentReader reader_toSurrogate;
                    segmentReader_set(&reader_toSurrogate, toSurrogate);
                    while (segmentReader_nextItem(&reader_toSurrogate)) {
                        int sC = segmentReader_currentItem(&reader_toSurrogate);
                        NodeI64AllTheKnowledge* sC_node = hashMapI64_get(megamap, sC);
                        *sC_node->constToSurrogate = c;
                    }
                    generalSegmentManager_returnSegment(gsm, &toSurrogate);  // toSurrogate = NULL
                } else if (withAtoms) {
                    segment_addItem(&toSurrogate, c, gsm);
                }
            }
        }
        generalSegmentManager_returnSegment(gsm, &toSurrogate);
        generalSegmentManager_returnSegment(gsm, &trace);
        generalSegmentManager_returnSegment(gsm, &diftrace);
    }
    generalSegmentManager_returnSegment(gsm, &maxTrace);

    free(sortedChainsChains_len_accum);
    free(arena_of_nodes);
    hashMap_delete(&megamap);
}

void considerPositiveDuples(Tracer* tr, Duples* duples, generalSegmentManager* gsm)
{
    uint32_t duples_len = duples->len;
    LCS* duplesL = duples->L;
    LCS* duplesR = duples->R;

    #pragma omp parallel for
    for (uint32_t i = 0; i < tr->indicators_len; ++i) {
        bool* used = aml_calloc(duples_len, sizeof(bool));

        uint32_t end = duples_len;
        uint32_t pr = 0;
        for (uint32_t bpr = 0; bpr < end; ++bpr) {
            pr = bpr % duples_len;
            if (used[pr] == false) {
                if (isSubset(&duplesR[pr], &tr->indicators[i], gsm)) {
                    used[pr] = true;
                    if (addChains(&tr->indicators[i], &duplesL[pr], gsm)) {
                        end = bpr + duples_len;
                    }
                }
            }
        }
        free(used);
    }
}

uint32_t calculate_buffer_for_indicators(Tracer* tr)
{
    uint32_t sum = 0;
    for (uint32_t ind = 0; ind < tr->indicators_len; ++ind) {
        sum += tr->indicators[ind].chains_len;
    }
    return sum;
}

void extract_indicators(
    uint32_t chains_len[], ChainId_t chains_ids[], ChainVal_t chains_values[], ChainCon_t chains_constants[],
    Tracer* tr)
{
    uint32_t idx = 0;
    for (uint32_t ind = 0; ind < tr->indicators_len; ++ind) {
        chains_len[ind] = tr->indicators[ind].chains_len;
        for (uint32_t ch = 0; ch < chains_len[ind]; ++ch) {
            chains_ids[idx] = tr->indicators[ind].chains[ch].id;
            chains_values[idx] = tr->indicators[ind].chains[ch].value;
            chains_constants[idx] = tr->indicators[ind].chains[ch].constant;
            ++idx;
        }
    }
}

/* --- */
/* --- */
/* --- */
/* --- */

static int segment_chooseItemIn_maxSizeKnown(segmentHead* out, int maxvalue, int* buffer)
{
    segmentReader reader;
    segmentReader_set(&reader, out);
    int count = 0;
    int choose = rand() % maxvalue;
    while (segmentReader_nextItem(&reader)) {
        buffer[count] = segmentReader_currentItem(&reader);
        if (count == choose) return buffer[count];
        count++;
    }
    IF_THEN_ABORT(count == 0, "Segment_chooseItemIn_maxSizeKnown: segment must not be empty");
    return buffer[rand() % count];
}

/* las and constToStoredDifCoTraces are read in consecutive order following the order
 * (already shuffled) of the list of constants */
void simplifyFromConstants_inner_loop(
    segmentHead** ret_selected, const uint32_t constants_len, segmentHead* las[], segmentHead* tD[],
    segmentHead* constToStoredDifCoTraces[], const uint32_t atomization_len, segmentHead* atomization_cotraces[],
    const uint32_t total_indicators_len, bool enforce_sixth_axiom, unsigned int seed, generalSegmentManager* gsm)
{
    (void)atomization_len;  // Unused, kept for API compatibility with Python callers
    srand(seed);

    segmentHead* maxTrace = NULL;
    segment_fillWithRange(&maxTrace, 0, total_indicators_len, gsm);

    segmentHead* out = NULL;
    for (uint32_t c_idx = 0; c_idx < constants_len; ++c_idx) {
        segment_clone_to(&out, constToStoredDifCoTraces[c_idx], gsm);


        // Sixth axiom: leave at least one atom per constant
        if (enforce_sixth_axiom && !out) {
            if (segment_isDisjoint(las[c_idx], *ret_selected)) {
                if (las[c_idx]) {
                    int at_idx = segment_chooseItemIn(las[c_idx]);
                    segment_addItem(ret_selected, at_idx, gsm);
                }
            }
        }

        while (out) {
            int eta_idx = segment_chooseItemIn(out);

            segmentHead* candidates = NULL;
            segment_intersect_to(&candidates, tD[eta_idx], las[c_idx], gsm);

            if (IGNORE_ERROR_B) {
                IF_THEN_WARN(!candidates, "Simplify From Constants: Trace error B");
                if (!candidates) {
                    segment_removeItem(&out, eta_idx, gsm);
                    continue;
                }
            } else {
                IF_THEN_ABORT(!candidates, "Simplify From Constants: Trace error B");
            }

            segmentHead* aux = NULL;
            segment_intersect_to(&aux, candidates, *ret_selected, gsm);
            {
                int at_idx;
                if (!aux) {
                    at_idx = segment_chooseItemIn(candidates);
                    segment_addItem(ret_selected, at_idx, gsm);
                } else {
                    at_idx = segment_chooseItemIn(aux);
                }
                segment_subtract(&out, atomization_cotraces[at_idx], gsm);
            }
            generalSegmentManager_returnSegment(gsm, &aux);
            generalSegmentManager_returnSegment(gsm, &candidates);
        }
    }
    generalSegmentManager_returnSegment(gsm, &out);
    generalSegmentManager_returnSegment(gsm, &maxTrace);
}

void updateUnionModelWithSetOfPduples(
    segmentHead** atoms_to_keep, segmentHead** atoms_deleted, segmentHead** exclude_from_pinningterm,
    Atomization* unionModel, Duples* duples, int64_t* unionUpdateEntrance, int64_t* lastUnionUpdate,
    generalSegmentManager* gsm)
{
    IF_THEN_ABORT(*atoms_to_keep, "output atoms_to_keep must be empty on entry");
    IF_THEN_ABORT(*atoms_deleted, "output atoms_deleted must be empty on entry");
    IF_THEN_ABORT(*exclude_from_pinningterm, "output exclude_from_pinningterm must be empty on entry");

    uint32_t threads = 64 * 3 * 5;
    uint32_t loadsize = unionModel->len / threads + 1;
    uint32_t loadsizeStoredSize = loadsize / 64 + 1;

    size_t size = loadsizeStoredSize * sizeof(uint64_t);

    uint64_t* keep[threads];
    uint64_t* exclude[threads];
    uint64_t* deleted[threads];
    for (uint32_t t = 0; t < threads; ++t) {
        keep[t] = (uint64_t*)malloc(size);
        exclude[t] = (uint64_t*)malloc(size);
        deleted[t] = (uint64_t*)malloc(size);
    }

    #pragma omp parallel for
    for (uint32_t t = 0; t < threads; ++t) {
        for (uint32_t ldb = 0; ldb < loadsizeStoredSize; ++ldb) {
            *(keep[t] + ldb) = (uint64_t)0;
            *(exclude[t] + ldb) = (uint64_t)0;
            *(deleted[t] + ldb) = (uint64_t)0;
        }

        for (uint32_t ld = 0; ld < loadsize; ++ld) {
            uint32_t at_idx = ld * threads + t;
            if (at_idx >= unionModel->len) continue;

            bool take = true;
            UCS* atom_ucs = unionModel->atoms[at_idx].ucs;
            LCS* rel_L = NULL;
            LCS* rel_R = NULL;

            for (uint32_t rel_idx = 0; rel_idx < duples->len; ++rel_idx) {
                /* Rels are sorted by update time. If atom is newer than relation, skip the rest */
                if (unionUpdateEntrance[at_idx] <= lastUnionUpdate[rel_idx]) break;
                /* If relation is newer, update atoms in union model */
                rel_L = &duples->L[rel_idx];
                if (!isDisjoint(atom_ucs, rel_L)) {
                    rel_R = &duples->R[rel_idx];
                    if (isDisjoint(atom_ucs, rel_R)) {
                        if (!duples->hyp[rel_idx]) {
                            take = false;
                            *(deleted[t] + ld / 64) |= ((uint64_t)1 << (ld % 64));
                            *(exclude[t] + ld / 64) &= ~((uint64_t)1 << (ld % 64));
                            break;  // Escape inner for
                        }
                        // A failed hypothesis only excludes the atom from pinning
                        // terms: keep checking the real duples
                        *(exclude[t] + ld / 64) |= ((uint64_t)1 << (ld % 64));
                    }
                }
            }
            if (take) *(keep[t] + ld / 64) |= ((uint64_t)1 << (ld % 64));
        }
    }

    {
        segmentWriter writerA;
        segmentWriter writerB;
        segmentWriter writerC;
        segmentWriter_set(&writerA, atoms_to_keep, gsm);
        segmentWriter_set(&writerB, atoms_deleted, gsm);
        segmentWriter_set(&writerC, exclude_from_pinningterm, gsm);
        for (uint32_t t = 0; t < threads; ++t) {
            for (uint32_t ld = 0; ld < loadsize; ++ld) {
                uint32_t at_idx = ld * threads + t;
                if (at_idx >= unionModel->len) continue;

                if ((*(keep[t] + ld / 64) >> (ld % 64)) & (uint64_t)1) {
                    segmentWriter_addItem(&writerA, at_idx);
                }
                if ((*(deleted[t] + ld / 64) >> (ld % 64)) & (uint64_t)1) {
                    segmentWriter_addItem(&writerB, at_idx);
                }
                if ((*(exclude[t] + ld / 64) >> (ld % 64)) & (uint64_t)1) {
                    segmentWriter_addItem(&writerC, at_idx);
                }
            }
        }

        for (uint32_t t = 0; t < threads; ++t) {
            free(keep[t]);
            free(exclude[t]);
            free(deleted[t]);
        }
    }
}

void calculateLowerAtomicSegments(
    segmentHead** element_las[], Space* space, segmentHead* las[], uint32_t las_idx[], uint32_t las_len,
    Atomization* atomization, generalSegmentManager* gsm)
{
    if (!las_len) {
        #pragma omp parallel for
        for (uint32_t e = 0; e < space->len; ++e) {
            IF_THEN_ABORT(*element_las[e], "output element_las[e] must be empty on entry");
            for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
                if (!isDisjoint(atomization->atoms[at_idx].ucs, space->cset[e])) {
                    segment_addItem(element_las[e], at_idx, gsm);
                }
            }
        }
    } else {
        #pragma omp parallel for
        for (uint32_t e = 0; e < space->len; ++e) {
            IF_THEN_ABORT(*element_las[e], "output element_las[e] must be empty on entry");
            segmentReader reader;
            segmentHead* constants_as_indexes = NULL;
            // constant may no be in array
            array_indexes(&constants_as_indexes, las_idx, las_len, space->cset[e]->constants, false, gsm);
            segmentReader_set(&reader, constants_as_indexes);
            while (segmentReader_nextItem(&reader)) {
                uint32_t constant_idx = segmentReader_currentItem(&reader);
                segment_add(element_las[e], las[constant_idx], gsm);
            }
            generalSegmentManager_returnSegment(gsm, &constants_as_indexes);
        }
    }
}

void calculateLowerAtomicSegment(
    segmentHead** ret_las[], Atomization* atomization, CS* constantSet, generalSegmentManager* gsm)
{
    // Isolated constants
    {
        // Precompute isolated constants from all atoms
        segmentHead* isolatedConstants = NULL;
        for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
            segment_add(&isolatedConstants, atomization->atoms[at_idx].ucs->isolatedConstants, gsm);
        }
        segment_intersect(&isolatedConstants, constantSet->constants, gsm);
        uint32_t isolatedConstants_len = segment_countItems(isolatedConstants);
        uint32_t* isolatedConstants_as_array = (uint32_t*)malloc(isolatedConstants_len * sizeof(uint32_t));
        as_array(isolatedConstants, isolatedConstants_as_array);

        // Build las from isolated constants (transpose)
        #pragma omp parallel for
        for (uint32_t c_idx = 0; c_idx < isolatedConstants_len; ++c_idx) {
            uint32_t c = isolatedConstants_as_array[c_idx];
            uint32_t indx_las = array_index(constantSet->constants_as_array, constantSet->len, c);
            for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
                if (segment_containsItem(atomization->atoms[at_idx].ucs->isolatedConstants, c)) {
                    segment_addItem(ret_las[indx_las], at_idx, gsm);
                }
            }
        }
        free(isolatedConstants_as_array);
        generalSegmentManager_returnSegment(gsm, &isolatedConstants);
    }

    // Chain constants
    {
        // Build las from chains
        #pragma omp parallel for
        for (uint32_t k_cs = 0; k_cs < constantSet->chains_len; ++k_cs) {
            ChainCon_t c = constantSet->chains_as_dict[k_cs].constant;
            uint32_t indx_las = array_index(constantSet->constants_as_array, constantSet->len, c);
            // Intersection ucs & constant in constantSet
            for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
                UCS* ucs = atomization->atoms[at_idx].ucs;
                for (uint32_t k_ucs = 0; k_ucs < ucs->chains_len; ++k_ucs) {
                    if (ucs->chains[k_ucs].id == constantSet->chains_as_dict[k_cs].id) {
                        if (ucs->chains[k_ucs].value <= constantSet->chains_as_dict[k_cs].value) {
                            segment_addItem(ret_las[indx_las], at_idx, gsm);
                        }
                    }
                }
            }
        }
    }
}

// crossPositiveDuples

typedef struct SegmentSetNode {
    char* key;
} SegmentSetNode;

char* BitarrayMap_getKey(pointer data) { return ((SegmentSetNode*)data)->key; }

bool SegmentSet_contains(hashMap* map, segmentHead* segment)
{
    char* key = segment_to_str(segment);
    SegmentSetNode* ret = (SegmentSetNode*)hashMap_get_masked(map, key);
    return ret != NULL;
}

void SegmentSet_add(hashMap* map, segmentHead* segment)
{
    char* key = segment_to_str(segment);
    SegmentSetNode* node = (SegmentSetNode*)malloc(sizeof(SegmentSetNode));
    node->key = key;
    hashMap_map_masked(map, key, (pointer)node);
}

// ----------

void get_repeated_atoms(segmentHead** ret_repeated, Atomization_s* atomization, generalSegmentManager* gsm)
{
    // build ucs including chains
    segmentWriter writer;
    segmentHead** ucs_extended = calloc(atomization->len, sizeof(segmentHead*));
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        segmentWriter_set(&writer, &ucs_extended[at_idx], gsm);
        segmentWriter_cloneFrom(&writer, atomization->atoms[at_idx].ucs->isolatedConstants);
        for (uint32_t ch = 0; ch < atomization->atoms[at_idx].ucs->chains_len; ++ch) {
            ChainCon_t c_idx = atomization->atoms[at_idx].ucs->chains[ch].constant;
            // NOTE: implicit cast of c_idx, from ChainCon_t to int
            segmentWriter_addItem(&writer, c_idx);
        }
    }

    // new hasmap for storing atoms' ucs
    hashMap* map = hashMap_new(NULL, 42, &BitarrayMap_getKey);

    // Add all ucs to the map. Add index to output if ucs is already in map.
    generalSegmentManager_returnSegment(gsm, ret_repeated);
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        if (!SegmentSet_contains(map, ucs_extended[at_idx])) {
            SegmentSet_add(map, ucs_extended[at_idx]);
        } else {
            segment_addItem(ret_repeated, at_idx, gsm);
        }
    }

    // The nodes only point to the segments in ucs_extended (segment_to_str does
    // not copy): free them before returning the segments
    hashMap_startIteration(map);
    SegmentSetNode* node;
    while ((node = hashMap_next(map))) {
        free(node);
    }
    hashMap_delete(&map);

    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        generalSegmentManager_returnSegment(gsm, &ucs_extended[at_idx]);
    }
    free(ucs_extended);
}

int sort_by_id(const void* at1, const void* at2) { return (int)((Atom_s*)at1)->ID - (int)((Atom_s*)at2)->ID; }

void Atomization_s_sort_by_id(Atomization_s* atomization)
{
    qsort(atomization->atoms, atomization->len, sizeof(Atom_s), sort_by_id);
}

void Atomization_s_remove_atoms(Atomization_s* atomization, segmentHead* atoms_to_remove, generalSegmentManager* gsm)
{
    if (!atoms_to_remove) return;
    uint32_t i = 0;
    uint32_t prev_at_idx = 0;
    segmentReader reader;
    segmentReader_set(&reader, atoms_to_remove);
    while (segmentReader_nextItem(&reader)) {
        uint32_t at_idx = segmentReader_currentItem(&reader);
        // cleanup
        generalSegmentManager_returnSegment(gsm, &atomization->atoms[at_idx].trace);
        // NOTE: If passing UCS as a pointer from Python we don't need to do the cleanup
        // NOTE: ucs allocation coming from Python
        if (atomization->cloned_ucs || atomization->atoms[at_idx].epoch > atomization->epoch_on_entry) {
            // NOTE: This function uses Atom_s, so we need to return the memory
            //       unless we pass the whole UCS
            generalSegmentManager_returnSegment(gsm, &atomization->atoms[at_idx].ucs->isolatedConstants);
            free(atomization->atoms[at_idx].ucs->chains);
            IF_THEN_ABORT(atomization->atoms[at_idx].ucs->cache, "UCS cache must be empty");
            free(atomization->atoms[at_idx].ucs);
        }

        if (prev_at_idx == 0) {
            i = at_idx;
        } else {
            memmove(&atomization->atoms[i], &atomization->atoms[prev_at_idx], (at_idx - prev_at_idx) * sizeof(Atom_s));
            i += at_idx - prev_at_idx;
        }
        prev_at_idx = at_idx + 1;
    }
    memmove(
        &atomization->atoms[i], &atomization->atoms[prev_at_idx], (atomization->len - prev_at_idx) * sizeof(Atom_s));
    i += atomization->len - prev_at_idx;
    atomization->len = i;
    atomization->atoms = (Atom_s*)realloc(atomization->atoms, atomization->len * sizeof(Atom_s));
}

void remove_repeated_atoms(Atomization_s* atomization, generalSegmentManager* gsm)
{
    segmentHead* repeated_atoms = NULL;
    get_repeated_atoms(&repeated_atoms, atomization, gsm);
    Atomization_s_remove_atoms(atomization, repeated_atoms, gsm);
    generalSegmentManager_returnSegment(gsm, &repeated_atoms);

    // TODO(logging);
}

bool lowerOrEqual(LCS* L, LCS* R, Atomization_s* atomization)
{
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        if (!isDisjoint(atomization->atoms[at_idx].ucs, L)) {
            if (isDisjoint(atomization->atoms[at_idx].ucs, R)) {
                return false;
            }
        }
    }
    return true;
}

typedef struct NodeI64I64 {
    ChainCon_t key;
    ChainCon_t value;
} NodeI64I64;
char* MapI64I64_getKey(pointer data) { return (char*)&((NodeI64I64*)data)->key; }

void getGeneratorConstants(
    segmentHead** ret, UCS* ucs, CS* constants, hashMap* constToSurrogate, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, ret);
    segment_clone_to(ret, ucs->isolatedConstants, gsm);

    if (constToSurrogate) {
        for (uint32_t ch = 0; ch < ucs->chains_len; ++ch) {
            NodeI64I64* node_cSurr = hashMapI64_get(constToSurrogate, ucs->chains[ch].constant);
            if (node_cSurr) {
                segment_addItem(ret, node_cSurr->value, gsm);
            } else {
                segment_addItem(ret, ucs->chains[ch].constant, gsm);
            }
        }
    }

    segment_intersect(ret, constants->constants, gsm);
}

// TraceHelper for C ---------------------

typedef struct TraceHelper {
    segmentHead* maxTrace;
    segmentHead** tD;
    segmentHead** las;
    segmentHead* atomIDs;
    CS* constants;
    uint32_t nextID;
    uint32_t* IDlist;
    uint32_t lasMaxID;
} TraceHelper;

void TraceHelper_init(TraceHelper* th, CS* constants, int indicators_num, generalSegmentManager* gsm)
{
    th->atomIDs = NULL;
    th->constants = constants;
    th->tD = (segmentHead**)calloc(indicators_num, sizeof(segmentHead*));
    th->nextID = 0;
    th->IDlist = NULL;
    th->las = NULL;
    th->lasMaxID = 0;

    segment_fillWithRange(&th->maxTrace, 0, indicators_num, gsm);
    int maxTrace_len = segment_countItems(th->maxTrace);
    IF_THEN_ABORT(maxTrace_len != indicators_num, "TraceHelper initialization: incorrect number of indicators.");
}

void TraceHelper_delete(TraceHelper* th, generalSegmentManager* gsm)
{
    int indicators_num = segment_countItems(th->maxTrace);
    for (int ind_idx = 0; ind_idx < indicators_num; ++ind_idx) {
        generalSegmentManager_returnSegment(gsm, &th->tD[ind_idx]);
    }
    free(th->tD);

    if (th->las) {
        for (uint32_t c_idx = 0; c_idx < th->constants->len; ++c_idx) {
            generalSegmentManager_returnSegment(gsm, &th->las[c_idx]);
        }
        free(th->las);
    }
    generalSegmentManager_returnSegment(gsm, &th->atomIDs);
    generalSegmentManager_returnSegment(gsm, &th->maxTrace);
    if (th->IDlist) {
        free(th->IDlist);
    }
}

__maybe_unused static Atom_s* atom_from_id_binary(TraceHelper* th, Atomization_s* atomization, uint32_t id)
{
    if (atomization->len == 0) return NULL;
    // if (id < atomization->len && atomization->atoms[id].ID == id) return &atomization->atoms[id];  // short-circuit
    int32_t m = 0;
    int32_t l = 0;
    int32_t r = atomization->len - 1;
    while (l <= r) {
        m = (r + l) / 2;
        // Use IDlist to aboid indirection via at.ID
        if (th->IDlist[m] < id) {
            l = m + 1;
        } else if (th->IDlist[m] > id) {
            r = m - 1;
        } else {
            IF_THEN_ABORT(atomization->atoms[m].ID != id, "Error: binary search ID");
            return &atomization->atoms[m];
        }
    }
    IF_THEN_ABORT(true, "Atom ID not in atomization");
    return NULL;
}

__maybe_unused static void ids_to_indexes_binary(
    TraceHelper* th, segmentHead** result, Atomization_s* atomization, segmentHead* ids, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, result);

    if (atomization->len == 0) return;
    if (ids == NULL) return;

    bool found = false;

    int32_t l = 0;
    int32_t r = 0;
    uint32_t id = 0;
    int32_t m = 0;

    int32_t prev_m = 0;
    int32_t n = atomization->len - 1;

    segmentWriter writer;
    segmentWriter_set(&writer, result, gsm);

    segmentReader reader;
    segmentReader_set(&reader, ids);
    while (segmentReader_nextItem(&reader)) {
        id = segmentReader_currentItem(&reader);
        l = prev_m;
        r = n;
        found = false;
        while (l <= r) {
            m = (r + l) / 2;
            // Use IDlist to aboid indirection via at.ID
            if (th->IDlist[m] < id) {
                l = m + 1;
            } else if (th->IDlist[m] > id) {
                r = m - 1;
            } else if (th->IDlist[m] == id) {

                segmentWriter_addItem(&writer, m);
                prev_m = m + 1;
                found = true;
                break;
            }
        }
        IF_THEN_ABORT(!found, "Atom ID not in atomization");
    }
}

bool checkSorted(Atomization_s* atomization, char* legend)
{
    uint32_t lastID = 0;
    bool started = false;
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        uint32_t ID = atomization->atoms[at_idx].ID;
        if (started && (ID <= lastID)) {
            fprintf(stdout, "warning, atomization not sorted %s (%u before %u)\n", legend, lastID, ID);
            return false;
        }
        lastID = ID;
        started = true;
    }
    return true;
}

void TraceHelper_update(TraceHelper* th, Atomization_s* atomization, bool complete, generalSegmentManager* gsm)
{
    segmentHead* ids = NULL;

    if (!checkSorted(atomization, "at TraceHelper_update")) {
        Atomization_s_sort_by_id(atomization);
    }

    if (th->IDlist) free(th->IDlist);
    th->IDlist = (uint32_t*)malloc(sizeof(uint32_t) * atomization->len);
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        th->IDlist[at_idx] = atomization->atoms[at_idx].ID;
    }

    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        segment_addItem(&ids, atomization->atoms[at_idx].ID, gsm);
    }

    segmentHead* newatoms = NULL;
    segment_subtract_to(&newatoms, ids, th->atomIDs, gsm);

    if (complete) {
        segment_clone_to(&th->atomIDs, ids, gsm);
    } else {
        segment_add(&th->atomIDs, ids, gsm);
    }

    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        if (segment_containsItem(newatoms, atomization->atoms[at_idx].ID)) {
            segmentReader reader_cotrace;
            // read cotrace of atom
            segmentReader_set(&reader_cotrace, atomization->atoms[at_idx].trace);
            while (segmentReader_nextItem(&reader_cotrace)) {
                int ind_idx = segmentReader_currentItem(&reader_cotrace);
                segment_addItem(&th->tD[ind_idx], atomization->atoms[at_idx].ID, gsm);
            }
        }
    }
    generalSegmentManager_returnSegment(gsm, &ids);
    generalSegmentManager_returnSegment(gsm, &newatoms);
}

// -----
void reduction_by_traces(
    Atomization_s* atomization, TraceHelper* th, CS* constants, segmentHead* stored_dif_cotrace_of_constant[],
    uint32_t total_indicators_len, hashMap* constToSurrogate, bool enforce_sixth_axiom, bool verbose,
    generalSegmentManager* gsm)
{
    // NOTE: stored_dif_cotrace_of_constant are calculated between closing traces and
    // enforcing positive duples
    // They are up to date at this stage and remain unmodified in crossPositiveDuples

    // compute traces and las
    segmentHead* maxTrace = NULL;
    segment_fillWithRange(&maxTrace, 0, total_indicators_len, gsm);

    segmentHead** tD = aml_calloc(total_indicators_len, sizeof(segmentHead*));

    segmentHead** las = (segmentHead**)malloc(sizeof(segmentHead*) * constants->len);
    for (uint32_t c_idx = 0; c_idx < constants->len; ++c_idx) las[c_idx] = NULL;

    if (th) {
        // update trace helper
        TraceHelper_update(th, atomization, false, gsm);

        // utranslate IDs into positions
        #pragma omp parallel for
        for (uint32_t k = 0; k < total_indicators_len; ++k) {
            segment_intersect(&th->tD[k], th->atomIDs, gsm);
            ids_to_indexes_binary(th, &tD[k], atomization, th->tD[k], gsm);
        }

        if (!th->las) {
            th->las = (segmentHead**)calloc(constants->len, sizeof(segmentHead*));
        }

        // Update las in trace heleper
        segmentReader reader;
        segmentHead* atom_ucs = NULL;
        segmentHead* atom_ucs_as_indexes = NULL;
        uint32_t maxID = th->lasMaxID;
        for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
            if (atomization->atoms[at_idx].ID >= th->lasMaxID) {
                getGeneratorConstants(&atom_ucs, atomization->atoms[at_idx].ucs, constants, constToSurrogate, gsm);
                array_indexes(&atom_ucs_as_indexes, constants->constants_as_array, constants->len, atom_ucs, true, gsm);
                segmentReader_set(&reader, atom_ucs_as_indexes);
                while (segmentReader_nextItem(&reader)) {
                    uint32_t c_idx = (uint32_t)segmentReader_currentItem(&reader);
                    assert(c_idx < constants->len);
                    segment_addItem(&th->las[c_idx], atomization->atoms[at_idx].ID, gsm);
                }
                maxID = MAX(maxID, atomization->atoms[at_idx].ID + 1);
            }
        }
        th->lasMaxID = maxID;
        generalSegmentManager_returnSegment(gsm, &atom_ucs);
        generalSegmentManager_returnSegment(gsm, &atom_ucs_as_indexes);

        // translate las from IDs to positions
        #pragma omp parallel for
        for (uint32_t c_idx = 0; c_idx < constants->len; ++c_idx) {
            segment_intersect(&th->las[c_idx], th->atomIDs, gsm);
            ids_to_indexes_binary(th, &las[c_idx], atomization, th->las[c_idx], gsm);
        }
    } else {
        segmentHead* atom_ucs = NULL;
        segmentHead* atom_ucs_as_indexes = NULL;
        for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
            segmentReader reader;

            segmentHead* cotrace = atomization->atoms[at_idx].trace;
            segmentReader_set(&reader, cotrace);
            while (segmentReader_nextItem(&reader)) {
                int ind_idx = segmentReader_currentItem(&reader);
                segment_addItem(&tD[ind_idx], at_idx, gsm);
            }

            getGeneratorConstants(&atom_ucs, atomization->atoms[at_idx].ucs, constants, constToSurrogate, gsm);
            array_indexes(&atom_ucs_as_indexes, constants->constants_as_array, constants->len, atom_ucs, true, gsm);
            segmentReader_set(&reader, atom_ucs_as_indexes);
            while (segmentReader_nextItem(&reader)) {
                uint32_t c_idx = (uint32_t)segmentReader_currentItem(&reader);
                assert(c_idx < constants->len);
                segment_addItem(&las[c_idx], at_idx, gsm);
            }
        }
        generalSegmentManager_returnSegment(gsm, &atom_ucs);
        generalSegmentManager_returnSegment(gsm, &atom_ucs_as_indexes);
    }

    uint32_t* shuffled_constants = (uint32_t*)malloc(sizeof(uint32_t) * constants->len);
    for (uint32_t k = 0; k < constants->len; ++k) shuffled_constants[k] = k;
    shuffle_array(shuffled_constants, constants->len);

    segmentHead* selectedPos = NULL;

    if (false) {
        #pragma omp parallel for
        for (uint32_t idx = 0; idx < constants->len; ++idx) {
            uint32_t c_idx = shuffled_constants[idx];
            segmentHead* out = NULL;

            segmentHead* difcotrace = stored_dif_cotrace_of_constant[c_idx];
            segment_clone_to(&out, difcotrace, gsm);

            // Sixth axiom: leave at least one atom per constant
            if (enforce_sixth_axiom && !out) {
                if (las[c_idx]) {
                    #pragma omp critical
                    {
                        if (segment_isDisjoint(las[c_idx], selectedPos)) {
                            int at_idx = segment_chooseItemIn(las[c_idx]);
                            segment_addItem(&selectedPos, at_idx, gsm);
                        }
                    }
                }
            }

            while (out) {
                int eta_idx = segment_chooseItemIn(out);

                segmentHead* candidates = NULL;
                segment_intersect_to(&candidates, tD[eta_idx], las[c_idx], gsm);

                if (IGNORE_ERROR_B) {
                    IF_THEN_WARN(!candidates, "Simplify From Constants: Trace error B");
                    if (!candidates) {
                        segment_removeItem(&out, eta_idx, gsm);
                        continue;
                    }
                } else {
                    IF_THEN_ABORT(!candidates, "Simplify From Constants: Trace error B");
                }

                segmentHead* aux = NULL;
                #pragma omp critical
                {
                    segment_intersect_to(&aux, candidates, selectedPos, gsm);
                }
                {
                    int at_idx;
                    if (!aux) {
                        at_idx = segment_chooseItemIn(candidates);
                        #pragma omp critical
                        {
                            segment_addItem(&selectedPos, at_idx, gsm);
                        }
                    } else {
                        at_idx = segment_chooseItemIn(aux);
                    }
                    // subtract cotrace
                    segment_subtract(&out, atomization->atoms[at_idx].trace, gsm);
                }
                generalSegmentManager_returnSegment(gsm, &aux);
                generalSegmentManager_returnSegment(gsm, &candidates);
            }
            generalSegmentManager_returnSegment(gsm, &out);
        }
    } else {
        uint32_t buffer_size = total_indicators_len > atomization->len ? total_indicators_len : atomization->len;
        int* buffer = (int*)malloc(sizeof(int) * buffer_size);
        segmentHead* out = NULL;
        for (uint32_t idx = 0; idx < constants->len; ++idx) {
            uint32_t c_idx = shuffled_constants[idx];

            segmentHead* difcotrace = stored_dif_cotrace_of_constant[c_idx];
            segment_clone_to(&out, difcotrace, gsm);

            // Sixth axiom: leave at least one atom per constant
            if (enforce_sixth_axiom && !out) {
                if (las[c_idx]) {
                    if (segment_isDisjoint(las[c_idx], selectedPos)) {
                        int at_idx = segment_chooseItemIn(las[c_idx]);
                        segment_addItem(&selectedPos, at_idx, gsm);
                    }
                }
            }

            while (out) {
                int eta_idx = segment_chooseItemIn_maxSizeKnown(out, total_indicators_len, buffer);

                segmentHead* candidates = NULL;
                segment_intersect_to(&candidates, tD[eta_idx], las[c_idx], gsm);

                if (IGNORE_ERROR_B) {
                    IF_THEN_WARN(!candidates, "Simplify From Constants: Trace error B");
                    if (!candidates) {
                        segment_removeItem(&out, eta_idx, gsm);
                        continue;
                    }
                } else {
                    IF_THEN_ABORT(!candidates, "Simplify From Constants: Trace error B");
                }

                segmentHead* aux = NULL;
                segment_intersect_to(&aux, candidates, selectedPos, gsm);
                {
                    int at_idx;
                    if (!aux) {
                        at_idx = segment_chooseItemIn_maxSizeKnown(candidates, atomization->len, buffer);
                        segment_addItem(&selectedPos, at_idx, gsm);
                    } else {
                        at_idx = segment_chooseItemIn_maxSizeKnown(aux, atomization->len, buffer);
                    }
                    // subtract cotrace
                    segment_subtract(&out, atomization->atoms[at_idx].trace, gsm);
                }
                generalSegmentManager_returnSegment(gsm, &aux);
                generalSegmentManager_returnSegment(gsm, &candidates);
            }
        }
        generalSegmentManager_returnSegment(gsm, &out);
        free(buffer);
    }

    generalSegmentManager_returnSegment(gsm, &maxTrace);

    // NOTE(logging)
    if (verbose) printf("<Trace simplification> Result: %d to %d\n", atomization->len, segment_countItems(selectedPos));

    // Remove atoms
    segmentHead* atoms_to_remove = NULL;
    segment_fillWithRange(&atoms_to_remove, 0, atomization->len, gsm);
    segment_subtract(&atoms_to_remove, selectedPos, gsm);
    Atomization_s_remove_atoms(atomization, atoms_to_remove, gsm);
    generalSegmentManager_returnSegment(gsm, &atoms_to_remove);

    // clean-up

    free(shuffled_constants);
    generalSegmentManager_returnSegment(gsm, &selectedPos);
    for (uint32_t k = 0; k < total_indicators_len; ++k) {
        generalSegmentManager_returnSegment(gsm, &tD[k]);
    }
    for (uint32_t c_idx = 0; c_idx < constants->len; ++c_idx) {
        generalSegmentManager_returnSegment(gsm, &las[c_idx]);
    }
    free(las);
    free(tD);
    if (th) {
        // Update traceHelper
        TraceHelper_update(th, atomization, true, gsm);
    }
}

UCS* addUCS(UCS* ucs_a, UCS* ucs_b, generalSegmentManager* gsm)
{
    UCS* dest = (UCS*)calloc(1, sizeof(UCS));
    segment_add_to(&dest->isolatedConstants, ucs_a->isolatedConstants, ucs_b->isolatedConstants, gsm);

    if (!ucs_a->chains_len && !ucs_b->chains_len) return dest;

    uint32_t chain_max_len = ucs_a->chains_len + ucs_b->chains_len;
    dest->chains = calloc(chain_max_len, sizeof(Chain));

    uint32_t idx_a = 0;     // ucs_a
    uint32_t idx_b = 0;     // ucs_b
    uint32_t idx_dest = 0;  // dest
    while (idx_a < ucs_a->chains_len || idx_b < ucs_b->chains_len) {
        if (idx_a == ucs_a->chains_len) {
            while (idx_b < ucs_b->chains_len) {
                dest->chains[idx_dest++] = ucs_b->chains[idx_b++];
            }
            break;
        }
        if (idx_b == ucs_b->chains_len) {
            while (idx_a < ucs_a->chains_len) {
                dest->chains[idx_dest++] = ucs_a->chains[idx_a++];
            }
            break;
        }

        Chain chain_a = ucs_a->chains[idx_a];
        Chain chain_b = ucs_b->chains[idx_b];

        if (chain_a.id < chain_b.id) {
            dest->chains[idx_dest++] = chain_a;
            ++idx_a;
        } else if (chain_a.id > chain_b.id) {
            dest->chains[idx_dest++] = chain_b;
            ++idx_b;
        } else {
            if (chain_a.value <= chain_b.value) {
                // NOTE: Using equals for floating point numbers
                bool same_value = chain_a.value == chain_b.value;
                bool same_constant = chain_a.constant == chain_b.constant;
                if (same_value && !same_constant) {
                    IF_THEN_ABORT(true, "Error: same chain and value, different constant");
                }
                dest->chains[idx_dest++] = chain_a;
            } else {
                dest->chains[idx_dest++] = chain_b;
            }
            ++idx_a;
            ++idx_b;
        }
    }
    dest->chains_len = idx_dest;
    dest->chains = realloc(dest->chains, idx_dest * sizeof(Chain));

    return dest;
}

Atom_s atom_union(Atom_s* atomA, Atom_s* atomB, uint32_t epoch, generalSegmentManager* gsm)
{
    Atom_s atom = {0};
    atom.ucs = addUCS(atomA->ucs, atomB->ucs, gsm);

    //  intersect cotraces
    segment_intersect_to(&atom.trace, atomA->trace, atomB->trace, gsm);

    atom.gen = atomA->gen > atomB->gen ? atomA->gen : atomB->gen;
    atom.G = atomA->G + 1 > atomB->G ? atomA->G + 1 : atomB->G;
    atom.epoch = epoch;

    return atom;
}

// discriminant and LrR contain the idx of the corresponding atoms in atomization
// NOTE: use the correct index for discriminant and LrR.
//  I need to read them as arrays and run over them, not the plain index.
//  for idx in LrR_len: at = at_as_array[idx]
Atomization_s* atomization_product(
    Atomization_s* atomization, segmentHead* discriminant, segmentHead* LrR, TraceHelper* th,
    uint32_t total_indicators_len, uint32_t epoch, bool enforce_sixth_axiom, generalSegmentManager* gsm)
{
    segmentHead** tD = aml_calloc(total_indicators_len, sizeof(segmentHead*));

    if (th) {
        TraceHelper_update(th, atomization, false, gsm);
    } else {
        segmentReader reader_cotrace;
        segmentReader reader;
        segmentReader_set(&reader, LrR);
        while (segmentReader_nextItem(&reader)) {
            int at_r_idx = segmentReader_currentItem(&reader);
            segmentReader_set(&reader_cotrace, atomization->atoms[at_r_idx].trace);
            while (segmentReader_nextItem(&reader_cotrace)) {
                uint32_t ind = segmentReader_currentItem(&reader_cotrace);
                segment_addItem(&tD[ind], at_r_idx, gsm);
            }
        }
    }
    segmentHead* setRIDs = NULL;
    segmentReader reader;
    segmentReader_set(&reader, LrR);
    while (segmentReader_nextItem(&reader)) {
        int at_idx = segmentReader_currentItem(&reader);
        segment_addItem(&setRIDs, atomization->atoms[at_idx].ID, gsm);
    }

    // Output atomization
    Atomization_s* ret = (Atomization_s*)calloc(1, sizeof(Atomization_s));
    uint32_t ret_capacity = 1000;
    ret->atoms = calloc(ret_capacity, sizeof(Atom_s));
    ret->cloned_ucs = atomization->cloned_ucs;
    ret->epoch_on_entry = atomization->epoch_on_entry;

    segmentHead* setLIDs = NULL;
    segmentHead* out = NULL;
    segmentReader_set(&reader, discriminant);
    while (segmentReader_nextItem(&reader)) {
        int at_disc_idx = segmentReader_currentItem(&reader);
        Atom_s* at_disc = &atomization->atoms[at_disc_idx];  // atL
        if (th) {
            segment_addItem(&setLIDs, at_disc->ID, gsm);
        }

        segment_clone_to(&out, at_disc->trace, gsm);
        bool picked = false;
        while (out) {
            int eta_idx = segment_chooseItemIn(out);
            if (th) {
                if (!tD[eta_idx]) {
                    segment_intersect(&th->tD[eta_idx], th->atomIDs, gsm);
                    segment_intersect_to(&tD[eta_idx], th->tD[eta_idx], setRIDs, gsm);
                }
            }
            segmentHead* tDeta = tD[eta_idx];

            IF_THEN_ABORT(!tDeta, "atomization_product trace error");

            // if tDeta is not NULL
            int at_r_id = segment_chooseItemIn(tDeta);
            Atom_s* at_r = NULL;
            if (th) {
                at_r = atom_from_id_binary(th, atomization, at_r_id);
            } else {
                at_r = &atomization->atoms[at_r_id];
            }
            segment_subtract(&out, at_r->trace, gsm);

            // Atom union
            if (ret->len >= ret_capacity) {
                ret_capacity *= 2;
                ret->atoms = realloc(ret->atoms, ret_capacity * sizeof(Atom_s));
                IF_THEN_ABORT(!(ret->len < ret_capacity), "Capacity exceeded");
            }
            ret->atoms[ret->len] = atom_union(at_disc, at_r, epoch, gsm);
            if (th) {
                ret->atoms[ret->len].ID = th->nextID;
                ++th->nextID;
            }
            ++ret->len;
            picked = true;
        }

        // Sixth axiom: the atoms of the discriminant are removed, so when none was crossed
        // (its cotrace is empty), cross it with one atom of L(rR) to keep its constants with atoms
        if (enforce_sixth_axiom && !picked) {
            IF_THEN_ABORT(!LrR, "atomization_product: cannot enforce the sixth axiom, L(rR) is empty");
            int at_r_idx = segment_chooseItemIn(LrR);
            Atom_s* at_r = &atomization->atoms[at_r_idx];

            // Atom union
            if (ret->len >= ret_capacity) {
                ret_capacity *= 2;
                ret->atoms = realloc(ret->atoms, ret_capacity * sizeof(Atom_s));
                IF_THEN_ABORT(!(ret->len < ret_capacity), "Capacity exceeded");
            }
            ret->atoms[ret->len] = atom_union(at_disc, at_r, epoch, gsm);
            if (th) {
                ret->atoms[ret->len].ID = th->nextID;
                ++th->nextID;
            }
            ++ret->len;
        }
    }
    IF_THEN_ABORT(out, "atomization_product out not null");
    if (th) {
        generalSegmentManager_returnSegment(gsm, &setRIDs);
        segment_subtract(&th->atomIDs, setLIDs, gsm);
        generalSegmentManager_returnSegment(gsm, &setLIDs);
    } else {
        generalSegmentManager_returnSegment(gsm, &setRIDs);
    }

    for (uint32_t k = 0; k < total_indicators_len; ++k) generalSegmentManager_returnSegment(gsm, &tD[k]);
    free(tD);

    return ret;
}

// Remove the discriminant L - R from the atomization.
// Then, add the product dis x R to the atomization.
// NOTE we could return the cutoff position to know what atoms are new and which ones are old
void sparseCross(
    Atomization_s* atomization, LCS* rL, LCS* rR, TraceHelper* th, uint32_t total_indicators_len, uint32_t epoch,
    bool enforce_sixth_axiom, generalSegmentManager* gsm)
{
    if (th) {
        if (!checkSorted(atomization, "at sparseCross")) {
            Atomization_s_sort_by_id(atomization);
        }
    }

    // Discriminant L(rL) - L(rR)
    segmentHead* discriminant = NULL;
    segmentHead* LrR = NULL;
    // Discriminant L(rL) - L(rR)
    for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
        if (isDisjoint(atomization->atoms[at_idx].ucs, rR)) {
            if (!isDisjoint(atomization->atoms[at_idx].ucs, rL)) {
                segment_addItem(&discriminant, at_idx, gsm);
            }
        } else {
            segment_addItem(&LrR, at_idx, gsm);
        }
    }

    IF_THEN_ABORT(!discriminant, "sparseCross, no discriminant");

    // Discriminant x L(rR)
    Atomization_s* ret = atomization_product(
        atomization, discriminant, LrR, th, total_indicators_len, epoch, enforce_sixth_axiom, gsm);

    // M - (L(rL)-L(rR))
    Atomization_s_remove_atoms(atomization, discriminant, gsm);

    // Union
    if (ret) {
        uint32_t final_len = atomization->len + ret->len;
        atomization->atoms = (Atom_s*)realloc(atomization->atoms, final_len * sizeof(Atom_s));
        memcpy(&atomization->atoms[atomization->len], ret->atoms, ret->len * sizeof(Atom_s));
        atomization->len = final_len;
        free(ret->atoms);
        free(ret);
    }

    // cleanup
    generalSegmentManager_returnSegment(gsm, &discriminant);
    generalSegmentManager_returnSegment(gsm, &LrR);
}

void enforce(
    Atomization_s* atomization, LCS* L, LCS* R, TraceHelper* th, uint32_t total_indicators_len, uint32_t* epoch,
    struct CrossPositiveDuples_Params params, generalSegmentManager* gsm)
{
    (*epoch) += 1;

    sparseCross(atomization, L, R, th, total_indicators_len, *epoch, params.enforce_sixth_axiom, gsm);

    if (params.remove_repetitions) remove_repeated_atoms(atomization, gsm);

    if (params.calculate_redundancy) IF_THEN_ABORT(true, "Redundancy not implemented");

    // TODO(logging);
    /* if self.verbose: */
    /*     printGSpectrum(self.atomization, self.metrixFile) */
    /*     printLSpectrum(self.atomization, self.metrixFile) */
    /*     printGENSpectrum(self.atomization, self.metrixFile) */
}

uint32_t countSizeNotOne(Atomization_s* atomization)
{
    uint32_t count = 0;
    for (uint32_t k = 0; k < atomization->len; ++k) {
        if (atomization->atoms[k].ucs->chains_len > 1) {
            count += 1;
        } else if (segment_countItems_upto2(atomization->atoms[k].ucs->isolatedConstants) + atomization->atoms[k].ucs->chains_len > 1) {
            count += 1;
        }
    }
    return count;
}

// Print the crossing progress on a single line that is rewritten in place
static void print_crossing_progress(
    uint32_t percent, uint32_t atoms_before, Atomization_s* atomization, bool ignore_single_const_ucs)
{
    if (ignore_single_const_ucs) {
        fprintf(
            stdout, "\r%u%% - (%u ->  %u) <Trace simplification> Result: %u to %u\033[K", percent, atomization->len,
            countSizeNotOne(atomization), atoms_before, atomization->len);
    } else {
        fprintf(
            stdout, "\r%u%% - <Trace simplification> Result: %u to %u\033[K", percent, atoms_before,
            atomization->len);
    }
    fflush(stdout);
}

// NOTE We could intersect crossed and notCrossed with the duples to ignore at
//  the end and do the maths for j and last j. We would avoid checking one if
//  for each duple.
uint32_t crossPositiveDuples(
    segmentHead** ret_crossed, segmentHead** ret_not_crossed, int* ret_lastj, uint32_t* ret_epoch,
    Atomization_s* atomization, CS* constants, Duples* positive_duples, segmentHead** stored_dif_cotrace_of_constant,
    int64_t constToSurrogate_len, int64_t* constToSurrogate_keys, int64_t* constToSurrogate_values,
    uint32_t total_indicators_len, _Bool* do_not_store_these_rels, struct CrossPositiveDuples_Params params, unsigned int seed,
    generalSegmentManager* gsm)
{
    srand(seed);
    atomization->epoch_on_entry = *ret_epoch;

    IF_THEN_ABORT(*ret_crossed, "crossPositiveDuples (ret_crossed): Output bitarrays must be initialized to NULL.");
    IF_THEN_ABORT(
        *ret_not_crossed,
        "crossPositiveDuples (ret_not_crossed): Output "
        "bitarrays must be initialized to NULL.");

    // DO NOT SHUFFLE

    __maybe_unused TraceHelper tracehelper = {0};
    TraceHelper* th = NULL;
    if (params.use_tracehelper) {
        th = &tracehelper;
        TraceHelper_init(th, constants, total_indicators_len, gsm);
        for (uint32_t at_idx = 0; at_idx < atomization->len; ++at_idx) {
            atomization->atoms[at_idx].ID = at_idx;
        }
        th->nextID = atomization->len;

        if (!checkSorted(atomization, "at crossPositiveDuples start")) {
            Atomization_s_sort_by_id(atomization);
        }
    }

    // build constToSurrogate as a hashmap
    hashMap* constToSurrogate = hashMap_new(NULL, 42, &MapI64I64_getKey);
    for (int k = 0; k < constToSurrogate_len; ++k) {
        NodeI64I64* new_node = (NodeI64I64*)malloc(sizeof(NodeI64I64));
        new_node->key = constToSurrogate_keys[k];
        new_node->value = constToSurrogate_values[k];
        hashMapI64_map(constToSurrogate, constToSurrogate_keys[k], (pointer)new_node);
    }

    uint32_t last_number_of_atoms;
    if (params.ignore_single_const_ucs) {
        last_number_of_atoms = countSizeNotOne(atomization);
    } else {
        last_number_of_atoms = atomization->len;
    }

    segmentHead* crossed = NULL;
    segmentHead* not_crossed = NULL;

    uint32_t j = 0;
    uint32_t lastj = 0;
    for (uint32_t rel_idx = 0; rel_idx < positive_duples->len; ++rel_idx) {
        LCS* L = &positive_duples->L[rel_idx];
        LCS* R = &positive_duples->R[rel_idx];
        if (lowerOrEqual(L, R, atomization)) {
            if (!do_not_store_these_rels[rel_idx]) {
                segment_addItem(&not_crossed, rel_idx, gsm);
                ++j;
            }
        } else {
            enforce(atomization, L, R, th, total_indicators_len, ret_epoch, params, gsm);
            if (!do_not_store_these_rels[rel_idx]) {
                lastj = j;
                segment_addItem(&crossed, rel_idx, gsm);
                ++j;
            }
            bool modelGettingLarger;
            if (params.ignore_single_const_ucs) {
                modelGettingLarger = countSizeNotOne(atomization) > params.simplify_threshold * last_number_of_atoms;
            } else {
                modelGettingLarger = atomization->len > params.simplify_threshold * last_number_of_atoms;
            }
            if (modelGettingLarger) {
                uint32_t atoms_before = atomization->len;
                reduction_by_traces(
                    atomization, th, constants, stored_dif_cotrace_of_constant, total_indicators_len, constToSurrogate,
                    params.enforce_sixth_axiom, false, gsm);
                if (params.ignore_single_const_ucs) {
                    last_number_of_atoms = countSizeNotOne(atomization);  // atomization->len;
                } else {
                    last_number_of_atoms = atomization->len;
                }
                if (params.verbose)
                    print_crossing_progress(
                        (rel_idx * 100) / positive_duples->len, atoms_before, atomization,
                        params.ignore_single_const_ucs);
            }
        }
    }

    uint32_t atoms_before = atomization->len;
    reduction_by_traces(
        atomization, th, constants, stored_dif_cotrace_of_constant, total_indicators_len, constToSurrogate,
        params.enforce_sixth_axiom, false, gsm);

    if (params.use_tracehelper) {
        TraceHelper_delete(th, gsm);
    }

    // NOTE(logging)
    if (params.verbose) {
        print_crossing_progress(100, atoms_before, atomization, params.ignore_single_const_ucs);
        fprintf(stdout, "\n");
    }

    *ret_crossed = crossed;
    *ret_not_crossed = not_crossed;
    *ret_lastj = lastj;

    // Clean constToSurrogate
    hashMap_startIteration(constToSurrogate);
    NodeI64I64* node_del = NULL;
    while ((node_del = hashMap_next(constToSurrogate))) {
        free(node_del);
    }
    hashMap_delete(&constToSurrogate);

    return atomization->len;
}

void selectAllUsefulIndicators(
    segmentHead** take, segmentHead** duples_keep, uint32_t duples_len, segmentHead* discardedIndicators,
    segmentHead* rel_L_freeTrace[], segmentHead* rel_R_freeTrace[], bool duples_hyp[], bool verbose,
    generalSegmentManager* gsm)
{
    /* clang-format off */
    IF_THEN_ABORT(discardedIndicators != NULL, "selectAllUsefulIndicators error discardedIndicators");
    IF_THEN_ABORT(*take != NULL, "selectAllUsefulIndicators error: take must be null");
    IF_THEN_ABORT(*duples_keep != NULL, "selectAllUsefulIndicators: duples_to_keep must be null");
    /* clang-format on */

    segmentHead** tDisc = aml_calloc(duples_len, sizeof(segmentHead*));

    #pragma omp parallel for
    for (uint32_t k = 0; k < duples_len; ++k) {
        segmentHead* tR = rel_R_freeTrace[k];
        segmentHead* tL = rel_L_freeTrace[k];
        tDisc[k] = NULL;
        segment_subtract_to(&tDisc[k], tR, tL, gsm);
    }

    uint32_t deleted_hypotheses = 0;
    for (uint32_t nr = 0; nr < duples_len; ++nr) {
        if (tDisc[nr]) {
            segment_add(take, tDisc[nr], gsm);
            segment_addItem(duples_keep, nr, gsm);
        } else {
            IF_THEN_ABORT(
                !duples_hyp[nr],
                "inconsistent training set: negative duple %u (of %u) follows from the positive duples, "
                "so no model can satisfy it (its free-trace discriminant is empty). "
                "The Python version (compiledFunc.selectAllUsefulIndicators = False) prints the duple's terms",
                nr, duples_len);
            ++deleted_hypotheses;
        }
        generalSegmentManager_returnSegment(gsm, &tDisc[nr]);
    }
    if (verbose && deleted_hypotheses > 0) printf("Hypotheses deleted: %u\n", deleted_hypotheses);
    free(tDisc);
}

void reduceIndicators(
    uint32_t duples_len, uint32_t num_indicators, segmentHead** discardedIndicators, segmentHead* rel_L_freeTrace[],
    segmentHead* rel_R_freeTrace[], segmentHead** singles, bool verbose, unsigned int seed, generalSegmentManager* gsm)
{
    srand(seed);

    // Create index array to be shuffled
    uint32_t* idx_arr = aml_calloc(duples_len, sizeof(uint32_t));
    for (uint32_t k = 0; k < duples_len; ++k) {
        idx_arr[k] = k;
    }

    segmentHead* indexes = NULL;
    segment_fillWithRange(&indexes, 0, duples_len, gsm);

    segmentHead** tDisc = aml_calloc(duples_len, sizeof(segmentHead*));

    #pragma omp parallel for
    for (uint32_t k = 0; k < duples_len; ++k) {
        segmentHead* tR = rel_R_freeTrace[k];
        segmentHead* tL = tL = rel_L_freeTrace[k];
        tDisc[k] = NULL;
        segment_subtract_to(&tDisc[k], tR, tL, gsm);
    }

    int unique_indicators_len = num_indicators;
    int unique_indicators_len_prev = num_indicators;
    uint32_t indexes_len = duples_len;

    segmentHead* duplesOut = NULL;

    segmentWriter writer;
    segmentReader reader;
    do {
        unique_indicators_len_prev = unique_indicators_len;

        shuffle_array(idx_arr, indexes_len);

        segmentHead* take = NULL;
        for (uint32_t k = 0; k < indexes_len; ++k) {
            uint32_t nr = idx_arr[k];
            segmentWriter_set(&writer, &tDisc[nr], gsm);
            segmentWriter_subtractSegmentNoReturn(&writer, *discardedIndicators);

            IF_THEN_ABORT(
                !tDisc[nr],
                "reduceIndicators error\n"
                "Inconsistent\n"
                "Try using the Python version for debugging.");

            if (segment_isDisjoint(tDisc[nr], *singles)) {
                segmentReader_set(&reader, tDisc[nr]);
                segmentReader_nextItem(&reader);
                int ind = segmentReader_currentItem(&reader);
                if (!segmentReader_nextItem(&reader)) {
                    /* if tDisc has exactly one element */
                    segment_addItem(singles, ind, gsm);
                    segment_addItem(&duplesOut, nr, gsm);
                } else if (segment_isDisjoint(tDisc[nr], take)) {
                    segment_addItem(&take, segment_chooseItemIn(tDisc[nr]), gsm);
                }
            } else {
                segment_addItem(&duplesOut, nr, gsm);
            }
        }

        segment_add(&take, *singles, gsm);

        unique_indicators_len = segment_countItems(take);
        if (verbose) {
            // Rewrite the same line in place on every iteration
            printf("\rNumber of unique indicators after reduction %d\033[K", unique_indicators_len);
            fflush(stdout);
        }

        segment_subtract(&indexes, duplesOut, gsm);
        as_array(indexes, idx_arr);
        indexes_len = segment_countItems(indexes);

        segment_fillWithRange(discardedIndicators, 0, num_indicators, gsm);
        segment_subtract(discardedIndicators, take, gsm);

        generalSegmentManager_returnSegment(gsm, &take);
    } while (unique_indicators_len < unique_indicators_len_prev && indexes_len);
    if (verbose) printf("\n");

    for (uint32_t k = 0; k < duples_len; ++k) {
        generalSegmentManager_returnSegment(gsm, &tDisc[k]);
    }
    generalSegmentManager_returnSegment(gsm, &duplesOut);
    generalSegmentManager_returnSegment(gsm, &indexes);
    free(tDisc);
    free(idx_arr);
}
