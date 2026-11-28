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

typedef uint32_t ChainId_t;
typedef double ChainVal_t;
typedef int64_t ChainCon_t;

typedef void UCSegment;
typedef void LCSegment;
typedef void segmentHead;
typedef void generalSegmentManager;

LCSegment* LCSegment_init();
void LCSegment_deinit(LCSegment* lcs, generalSegmentManager* gsm);

void LCSegment_copy_to(LCSegment* dest, LCSegment* src, generalSegmentManager* gsm);

void LCSegment_getConstants(LCSegment* lcs, segmentHead** ret, generalSegmentManager* gsm);
uint32_t LCSegment_getConstants_len(LCSegment* lcs);
segmentHead* LCSegment_getConstants_ptr(LCSegment* lcs);  /* not a copy: do not modify or free */
void LCSegment_setConstants(LCSegment* lcs, segmentHead* constants, generalSegmentManager* gsm);
uint32_t LCSegment_getChains_len(LCSegment* lcs);
void LCSegment_getChains(LCSegment* lcs, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant);
void LCSegment_getChains_flat(
    LCSegment* lcs[], uint32_t lcs_len, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant);
void LCSegment_getChains_flat_len(uint32_t ret[], uint32_t* ret_sum, LCSegment* lcs[], uint32_t lcs_len);
void LCSegment_setChains(
    LCSegment* lcs, uint32_t chains_len, ChainId_t* chains_id, ChainVal_t* chains_value, ChainCon_t* chains_constant);

_Bool LCSegment_isSubset(LCSegment* left, LCSegment* right, generalSegmentManager* gsm);
void LCSegment_ior(LCSegment* left, LCSegment* right, generalSegmentManager* gsm);

void LCSegment_subConstants(segmentHead** ret, LCSegment* left, LCSegment* right, generalSegmentManager* gsm);
_Bool LCSegment_contains(LCSegment* lcs, int c);
_Bool LCSegment_isDisjointUCSLCS(UCSegment* ucs, LCSegment* lcs);
_Bool LCSegment_isSubsetLCSLCS(LCSegment* left, LCSegment* right);
