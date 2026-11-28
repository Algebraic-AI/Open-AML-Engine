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

void* UCSegment_init_from_constants(void* isolatedConstants, void* gsm);
void* UCSegment_init_from_chain(uint32_t chain_id, double chain_value, uint64_t chain_constant);
void UCSegment_deinit(void* ucs, void* gsm);

void* UCSegment_copy(void* ucs, void* gsm);

void UCSegment_getIsolatedConstants(void* ucs, void** ret, void* gsm);
void* UCSegment_getIsolatedConstants_ptr(void* ucs);
void UCSegment_setIsolatedConstants(void* ucs, void* ret, void* gsm);
void UCSegment_getConstantsInChains(void* ucs, void** ret, void* gsm);
uint32_t UCSegment_getChains_len(void* ucs);
void UCSegment_getConstantSet(void* ucs, void* cm, void** ret, void* gsm);
void UCSegment_getChains(void* ucs, uint32_t* chains_id, double* chains_value, int64_t* chains_constant);
void UCSegment_setChains(
    void* ucs, uint32_t chains_len, uint32_t* chains_id, double* chains_value, int64_t* chains_constant);

_Bool UCSegment_isSubset(void* ucs_left, void* ucs_right);
void UCSegment_or(void* ucs_left, void* ucs_right);
