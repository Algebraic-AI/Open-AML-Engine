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
/* #include "cmanager_structs.h" */
#include "lcsegment_structs.h"
#include "ucsegment_structs.h"

#define DEBUG 0

#define COLOR_RED "\033[1;31m"
#define COLOR_RESET "\033[0m"



LCSegment* LCSegment_init()
{
    LCSegment* lcs = (LCSegment*)calloc(1, sizeof(LCSegment));
    return lcs;
}

void LCSegment_deinit(LCSegment* lcs, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, &lcs->constants);
    free(lcs->chains);
    free(lcs);
}

void LCSegment_copy_to(LCSegment* dest, LCSegment* src, generalSegmentManager* gsm)
{
    segment_clone_to(&dest->constants, src->constants, gsm);
    dest->chains = (Chain*)realloc(dest->chains, src->chains_len * sizeof(Chain));
    dest->chains_len = src->chains_len;
    memcpy(dest->chains, src->chains, src->chains_len * sizeof(Chain));
}

bool LCSegment_isSubset(LCSegment* left, LCSegment* right, generalSegmentManager* gsm)
{
    segmentHead* aux = NULL;
    segment_clone_to(&aux, left->constants, gsm);
    uint32_t idx_right = 0;
    for (uint32_t idx_left = 0; idx_left < left->chains_len; ++idx_left) {
        if (idx_right == right->chains_len) {
            generalSegmentManager_returnSegment(gsm, &aux);
            return false;
        } else {
            while (right->chains[idx_right].id < left->chains[idx_left].id) {
                ++idx_right;
                if (idx_right == right->chains_len) {
                    generalSegmentManager_returnSegment(gsm, &aux);
                    return false;
                }
            }
            if (right->chains[idx_right].id == left->chains[idx_left].id) {
                if (left->chains[idx_left].value > right->chains[idx_right].value) {
                    generalSegmentManager_returnSegment(gsm, &aux);
                    return false;
                } else {
                    segment_removeItem(&aux, left->chains[idx_left].constant, gsm);
                }
            } else if (right->chains[idx_right].id > left->chains[idx_left].id) {
                generalSegmentManager_returnSegment(gsm, &aux);
                return false;
            }
        }
    }

    bool ret = segment_inSegment(aux, right->constants);
    generalSegmentManager_returnSegment(gsm, &aux);
    return ret;
}

void LCSegment_ior(LCSegment* left, LCSegment* right, generalSegmentManager* gsm)
{
    segment_add(&left->constants, right->constants, gsm);

    if (right->chains_len > 0) {
        Chain* chains = (Chain*)calloc(left->chains_len + right->chains_len, sizeof(Chain));
        uint32_t idx_chains = 0;
        uint32_t idx_right = 0;
        uint32_t idx_left = 0;
        while (idx_right < right->chains_len || idx_left < left->chains_len) {
            if (idx_right == right->chains_len) {
                memcpy(&chains[idx_chains], &left->chains[idx_left], (left->chains_len - idx_left) * sizeof(Chain));
                idx_chains += left->chains_len - idx_left;
                break;
            }

            if (idx_left == left->chains_len) {
                memcpy(&chains[idx_chains], &right->chains[idx_right], (right->chains_len - idx_right) * sizeof(Chain));
                idx_chains += right->chains_len - idx_right;
                break;
            }

            if (left->chains[idx_left].id < right->chains[idx_right].id) {
                chains[idx_chains] = left->chains[idx_left];
                ++idx_chains;
                ++idx_left;
            } else if (left->chains[idx_left].id > right->chains[idx_right].id) {
                chains[idx_chains] = right->chains[idx_right];
                ++idx_chains;
                ++idx_right;
            } else {
                if (left->chains[idx_left].value >= right->chains[idx_right].value) {
                    chains[idx_chains] = left->chains[idx_left];
                } else {
                    chains[idx_chains] = right->chains[idx_right];
                }
                ++idx_chains;
                ++idx_left;
                ++idx_right;
            }
        }
        free(left->chains);
        left->chains = realloc(chains, idx_chains * sizeof(Chain));
        left->chains_len = idx_chains;
    }
}

uint32_t LCSegment_getConstants_len(LCSegment* lcs) { return (uint32_t)segment_countItems(lcs->constants); }

// The constants segment itself, not a copy: the caller must not modify or free it
segmentHead* LCSegment_getConstants_ptr(LCSegment* lcs) { return lcs->constants; }

void LCSegment_getConstants(LCSegment* lcs, segmentHead** ret, generalSegmentManager* gsm)
{
    segment_clone_to(ret, lcs->constants, gsm);
}

void LCSegment_setConstants(LCSegment* lcs, segmentHead* constants, generalSegmentManager* gsm)
{
    segment_clone_to(&lcs->constants, constants, gsm);
}

uint32_t LCSegment_getChains_len(LCSegment* lcs) { return lcs->chains_len; }

void LCSegment_getChains(LCSegment* lcs, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant)
{
    for (uint32_t k = 0; k < lcs->chains_len; ++k) {
        chains_id[k] = lcs->chains[k].id;
        chains_value[k] = lcs->chains[k].value;
        chains_constant[k] = lcs->chains[k].constant;
    }
}

void LCSegment_getChains_flat(
    LCSegment* lcs[], uint32_t lcs_len, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant)
{
    uint32_t idx = 0;
    for (uint32_t idx_lcs = 0; idx_lcs < lcs_len; ++idx_lcs) {
        for (uint32_t k = 0; k < lcs[idx_lcs]->chains_len; ++k) {
            chains_id[idx] = lcs[idx_lcs]->chains[k].id;
            chains_value[idx] = lcs[idx_lcs]->chains[k].value;
            chains_constant[idx] = lcs[idx_lcs]->chains[k].constant;
            ++idx;
        }
    }
}

void LCSegment_getChains_flat_len(uint32_t ret[], uint32_t* ret_sum, LCSegment* lcs[], uint32_t lcs_len)
{
    *ret_sum = 0;
    for (uint32_t idx_lcs = 0; idx_lcs < lcs_len; ++idx_lcs) {
        ret[idx_lcs] = lcs[idx_lcs]->chains_len;
        *ret_sum += lcs[idx_lcs]->chains_len;
    }
}

void LCSegment_setChains(
    LCSegment* lcs, uint32_t chains_len, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant)
{
    lcs->chains_len = chains_len;
    lcs->chains = (Chain*)realloc(lcs->chains, chains_len * sizeof(Chain));
    for (uint32_t k = 0; k < chains_len; ++k) {
        lcs->chains[k].id = chains_id[k];
        lcs->chains[k].value = chains_value[k];
        lcs->chains[k].constant = chains_constant[k];
    }
}

void LCSegment_subConstants(segmentHead** ret, LCSegment* left, LCSegment* right, generalSegmentManager* gsm)
{
    segment_subtract_to(ret, left->constants, right->constants, gsm);
}

// NOTE: c should be a ChainCon_t, but segment_containsItem uses int
bool LCSegment_contains(LCSegment* lcs, int c) { return segment_containsItem(lcs->constants, c); }

// NOTE: function to speed up UCSegment_impl_wChains_fast.isdisjoint
//       It's a bit overkill, but it's wasting so much time when loading examples
bool LCSegment_isDisjointUCSLCS(UCSegment* ucs, LCSegment* lcs)
{
    if (!segment_isDisjoint(ucs->isolatedConstants, lcs->constants)) {
        return false;
    }

    ChainId_t loc = lcs->chains_len;
    if (loc) {
        ChainId_t i = 0;
        for (ChainId_t idx_ucs = 0; idx_ucs < ucs->chains_len; ++idx_ucs) {
            ChainId_t chain = ucs->chains[idx_ucs].id;
            if ((chain < loc) && (lcs->chains[chain].id == chain)) {
                i = chain;
            }
            while (lcs->chains[i].id < chain) {
                ++i;
                if (i == loc) {
                    return true;
                }
            }
            if (chain == lcs->chains[i].id) {
                if (ucs->chains[idx_ucs].value <= lcs->chains[i].value) {
                    return false;
                }
            }
        }
    }

    return true;
}

// NOTE: function to speed up LCSegment_impl_wChains_fast.issubset
//       It's a bit overkill, but it's wasting so much time
bool LCSegment_isSubsetLCSLCS(LCSegment* left, LCSegment* right)
{
    return segment_inSegment(left->constants, right->constants);
}
