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

#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "bitarrays.h"
#include "aml_errors.h"
#include "cbar.h"
#include "chains.h"
#include "cmanager_structs.h"
#include "ucsegment_structs.h"

#define DEBUG 0

#define COLOR_RED "\033[1;31m"
#define COLOR_RESET "\033[0m"



// NOTE Using a struct with 3 values instead of 3 arrays, so its compatible with
//      the current implementation of UCS in aml_fast.c/h.
//      Depending on the type of operations we could prefer one or the other.
//      3 (re/m)allocs vs being able to travers the three types independently.
// NOTE The constants set is very rarely used (cause it is expensive to build)
//      so we're goint to put it in its own struct which will most likely be
//      always a pointer to NULL. We increase indirection, but in exchange we
//      reduce the size of the UCS struct to 32b.

UCSegment* UCSegment_init_from_constants(segmentHead* isolatedConstants, generalSegmentManager* gsm)
{
    UCSegment* ucs = (UCSegment*)calloc(1, sizeof(UCSegment));
    segment_clone_to(&ucs->isolatedConstants, isolatedConstants, gsm);
    return ucs;
}

UCSegment* UCSegment_init_from_chain(ChainId_t chain_id, ChainVal_t chain_value, ChainCon_t chain_constant)
{
    UCSegment* ucs = (UCSegment*)calloc(1, sizeof(UCSegment));
    ucs->chains_len = 1;
    ucs->chains_capacity = 1;
    ucs->chains = (Chain*)malloc(sizeof(Chain));
    ucs->chains[0].id = chain_id;
    ucs->chains[0].constant = chain_constant;
    ucs->chains[0].value = chain_value;
    return ucs;
}

void UCSegment_deinit(UCSegment* ucs, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, &ucs->isolatedConstants);
    if (ucs->cache) {
        generalSegmentManager_returnSegment(gsm, &ucs->cache->constantSet);
        free(ucs->cache);
    }
    free(ucs->chains);
    free(ucs);
}

// NOTE Do we need to copy the cache?
UCSegment* UCSegment_copy(UCSegment* ucs, generalSegmentManager* gsm)
{
    UCSegment* ucs_new = (UCSegment*)calloc(1, sizeof(UCSegment));
    segment_clone_to(&ucs_new->isolatedConstants, ucs->isolatedConstants, gsm);

    if (ucs->chains_len > 0) {
        ucs_new->chains_len = ucs->chains_len;
        ucs_new->chains_capacity = ucs->chains_capacity;
        ucs_new->chains = (Chain*)malloc(ucs->chains_len * sizeof(Chain));
        memcpy(ucs_new->chains, ucs->chains, ucs->chains_len * sizeof(Chain));
    }

#if DEBUG
    {  // TODO remove this check
        bool check;
        check = segment_compareSegments(ucs->isolatedConstants, ucs_new->isolatedConstants);
        IF_THEN_ABORT(check, "Wrong copy: constants");
        check = ucs->chains_len == ucs_new->chains_len;
        IF_THEN_ABORT(!check, "Wrong copy: len");
        check = ucs->chains_capacity >= ucs_new->chains_capacity;
        IF_THEN_ABORT(!check, "Wrong copy: cap");
        for (uint32_t k = 0; k < ucs->chains_len; ++k) {
            check = ucs->chains[k].id == ucs_new->chains[k].id;
            check &= ucs->chains[k].constant == ucs_new->chains[k].constant;
            check &= ucs->chains[k].value == ucs_new->chains[k].value;
            IF_THEN_ABORT(!check, "Wrong copy: chain");
        }
    }
#endif

    return ucs_new;
}

void UCSegment_getIsolatedConstants(UCSegment* ucs, segmentHead** ret, generalSegmentManager* gsm)
{
    segment_clone_to(ret, ucs->isolatedConstants, gsm);
}

void* UCSegment_getIsolatedConstants_ptr(UCSegment* ucs)
{
    return ucs->isolatedConstants;
}

// The cached constant set depends on the isolated constants and the chains:
// every function that changes them must call this
static void invalidate_cache(UCSegment* ucs)
{
    if (ucs->cache) ucs->cache->lastDef = INT64_MIN;
}

void UCSegment_setIsolatedConstants(UCSegment* ucs, segmentHead* ret, generalSegmentManager* gsm)
{
    invalidate_cache(ucs);
    segment_clone_to(&ucs->isolatedConstants, ret, gsm);
}

uint32_t UCSegment_getChains_len(UCSegment* ucs)
{
    return ucs->chains_len;  //
}

void UCSegment_getConstantsInChains(UCSegment* ucs, segmentHead** ret, generalSegmentManager* gsm)
{
    for (uint32_t k = 0; k < ucs->chains_len; ++k) {
        segment_addItem(ret, ucs->chains[k].constant, gsm);
    }
}

void UCSegment_getChains(UCSegment* ucs, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant)
{
    for (uint32_t k = 0; k < ucs->chains_len; ++k) {
        chains_id[k] = ucs->chains[k].id;
        chains_value[k] = ucs->chains[k].value;
        chains_constant[k] = ucs->chains[k].constant;
    }
}

void UCSegment_setChains(
    UCSegment* ucs, uint32_t chains_len, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant)
{
    invalidate_cache(ucs);
    ucs->chains_len = chains_len;
    ucs->chains_capacity = chains_len;
    ucs->chains = (Chain*)realloc(ucs->chains, chains_len * sizeof(Chain));
    for (uint32_t k = 0; k < chains_len; ++k) {
        ucs->chains[k].id = chains_id[k];
        ucs->chains[k].value = chains_value[k];
        ucs->chains[k].constant = chains_constant[k];
    }
}

void Cmanagerchains_getCSof_unsafe(
    segmentHead** ret, Cmanagerchains* cm, ChainId_t chain_id, ChainVal_t chain_value, generalSegmentManager* gsm);

void UCSegment_getConstantSet(UCSegment* ucs, Cmanagerchains* cm, segmentHead** ret, generalSegmentManager* gsm)
{
    if ((!ucs->cache) || (cm->lastDefConstantOrChain != ucs->cache->lastDef)) {
        if (!ucs->cache) {
            ucs->cache = (ConstantSet*)calloc(1, sizeof(ConstantSet));
        }
        segment_clone_to(&ucs->cache->constantSet, ucs->isolatedConstants, gsm);
        for (uint32_t k = 0; k < ucs->chains_len; ++k) {
            Cmanagerchains_getCSof_unsafe(&ucs->cache->constantSet, cm, ucs->chains[k].id, ucs->chains[k].value, gsm);
        }

        ucs->cache->lastDef = cm->lastDefConstantOrChain;
    }

    segment_clone_to(ret, ucs->cache->constantSet, gsm);
}

// Compares the chains only: the caller checks the isolated constants
bool UCSegment_isSubset(UCSegment* ucs_left, UCSegment* ucs_right)
{
    // Each chain of the left segment must also be in the right one
    if (ucs_right->chains_len == 0) return ucs_left->chains_len == 0;

    uint32_t k_right = 0;
    for (uint32_t k_left = 0; k_left < ucs_left->chains_len; ++k_left) {
        while (ucs_right->chains[k_right].id < ucs_left->chains[k_left].id) {
            k_right += 1;
            if (k_right == ucs_right->chains_len) return false;
        }

        if (ucs_right->chains[k_right].id == ucs_left->chains[k_left].id) {
            if (ucs_left->chains[k_left].value < ucs_right->chains[k_right].value) {
                return false;
            }
        } else {
            return false;
        }
    }
    return true;
}

static void append_to_chain(UCSegment* ucs, ChainId_t chain_id, ChainVal_t chain_value, ChainCon_t chain_constant)
{
    while (ucs->chains_len >= ucs->chains_capacity) {
        ucs->chains_capacity *= 2;
        if (ucs->chains_capacity < 1) ucs->chains_capacity = 1;
        ucs->chains = (Chain*)realloc(ucs->chains, ucs->chains_capacity * sizeof(Chain));
    }

    ucs->chains[ucs->chains_len].id = chain_id;
    ucs->chains[ucs->chains_len].constant = chain_constant;
    ucs->chains[ucs->chains_len].value = chain_value;

    ++ucs->chains_len;
}

void UCSegment_or(UCSegment* ucs_left, UCSegment* ucs_right)
{
    invalidate_cache(ucs_left);
    UCSegment aux = {0};   // aux = []
    uint32_t k_left = 0;   // j = 0
    uint32_t k_right = 0;  // i = 0

    while ((k_left < ucs_left->chains_len) | (k_right < ucs_right->chains_len)) {
        if (k_right == ucs_right->chains_len) {
            for (uint32_t k = k_left; k < ucs_left->chains_len; ++k) {
                append_to_chain(
                    &aux,                           //
                    ucs_left->chains[k].id,         //
                    ucs_left->chains[k].value,      //
                    ucs_left->chains[k].constant);  //
            }
            break;
        }

        if (k_left == ucs_left->chains_len) {
            for (uint32_t k = k_right; k < ucs_right->chains_len; ++k) {
                append_to_chain(
                    &aux,                            //
                    ucs_right->chains[k].id,         //
                    ucs_right->chains[k].value,      //
                    ucs_right->chains[k].constant);  //
            }
            break;
        }

        ChainId_t chains_id_left = ucs_left->chains[k_left].id;
        ChainId_t chains_id_right = ucs_right->chains[k_right].id;
        if (chains_id_left < chains_id_right) {
            append_to_chain(
                &aux,                                //
                ucs_left->chains[k_left].id,         //
                ucs_left->chains[k_left].value,      //
                ucs_left->chains[k_left].constant);  //
            ++k_left;
        } else if (chains_id_right < chains_id_left) {
            append_to_chain(
                &aux,                                  //
                ucs_right->chains[k_right].id,         //
                ucs_right->chains[k_right].value,      //
                ucs_right->chains[k_right].constant);  //
            ++k_right;
        } else {
            ChainVal_t chains_value_left = ucs_left->chains[k_left].value;
            ChainVal_t chains_value_right = ucs_right->chains[k_right].value;
            if (chains_value_left <= chains_value_right) {
                bool same_value = chains_value_left == chains_value_right;
                bool diff_constant = ucs_left->chains[k_left].constant != ucs_right->chains[k_right].constant;
                IF_THEN_ABORT(same_value & diff_constant, "Error: same chain and value, different constant");
                append_to_chain(
                    &aux,                                //
                    ucs_left->chains[k_left].id,         //
                    ucs_left->chains[k_left].value,      //
                    ucs_left->chains[k_left].constant);  //
            } else {
                append_to_chain(
                    &aux,                                  //
                    ucs_right->chains[k_right].id,         //
                    ucs_right->chains[k_right].value,      //
                    ucs_right->chains[k_right].constant);  //
            }
            ++k_left;
            ++k_right;
        }
    }

    ucs_left->chains_len = aux.chains_len;
    ucs_left->chains_capacity = aux.chains_capacity;
    free(ucs_left->chains);
    ucs_left->chains = aux.chains;
}
