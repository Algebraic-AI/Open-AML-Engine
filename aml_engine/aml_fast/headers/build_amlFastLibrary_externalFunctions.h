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

/* Types */
typedef uint32_t ChainId_t;
typedef double ChainVal_t;
typedef int64_t ChainCon_t;

typedef void segmentHead;
typedef void Atomization;
typedef void Atomization_s;
typedef void ChainDict;
typedef void Duples;
typedef void Space;
typedef void Tracer;
typedef void CS;
typedef void UCS;
typedef void LCS;
typedef void generalSegmentManager;

struct CrossPositiveDuples_Params {
    _Bool calculate_redundancy;
    _Bool remove_repetitions;
    _Bool verbose;
    _Bool use_tracehelper;
    float simplify_threshold;
    _Bool ignore_single_const_ucs;
    _Bool enforce_sixth_axiom;
};

/* Main Functions */
void freeTraceAll(void* space, void* tracer, void* gsm, _Bool onlyAtomIndicators);
void freeTraceAll_B(
    void* space, uint32_t constants_arr[], uint32_t constants_len, void* constants_las[], void* allAtIndicators,
    int shift, void* gsm);
void traceAll(void* space, void* tracer, void* atomization, void* gsm);
void traceAllAtoms(Tracer* tracer, Atomization* atomization, generalSegmentManager* gsm);
void updateTraces(
    uint32_t sp_len, segmentHead* sp_cset_constants[], uint32_t sp_cset_chains_len[], ChainId_t sp_cset_chains_id[],
    ChainVal_t sp_cset_chains_value[], ChainCon_t sp_cset_chains_constant[], segmentHead** sp_trace[],
    Atomization* newAtoms, void* gsm);
void updateTraces_lcs(
    uint32_t sp_len, LCS* sp_cset_lcs[], segmentHead** sp_trace[], Atomization* newAtoms, void* gsm);
void storeTracesOfConstants(
    segmentHead*** traces, uint32_t total_num_indicators, uint32_t constants_len, ChainCon_t constants[],
    int is_chain[], ChainId_t chain_id[], ChainVal_t chain_value[], Atomization* atomization,
    generalSegmentManager* gsm);
void storeTracesOfConstants_withChains(
    segmentHead*** ret_traces, segmentHead*** ret_cotraces, ChainCon_t ret_constToSurrogate[], ChainId_t* chains_ids,
    ChainVal_t* chains_values, ChainCon_t* chains_constants, _Bool is_chain[], segmentHead* glas[],
    _Bool inRequestedSet[], uint32_t all_constants_len, uint32_t sortedChains_len, uint32_t* sortedChainsChains_len,
    ChainCon_t* sortedChains_constants, uint64_t total_indicators_len, Atomization_s* atomization,
    generalSegmentManager* gsm);
void considerPositiveDuples(void* tr, void* duples, void* gsm);
uint32_t calculate_buffer_for_indicators(void* tr);
void extract_indicators(
    uint32_t chains_len[], ChainId_t chains_ids[], ChainVal_t chains_values[], ChainCon_t chains_constants[],
    Tracer* tr);
void simplifyFromConstants_inner_loop(
    void** ret_selected, const uint32_t constants_len, void* las[], void* tD[], void* constToStoredDifCoTraces[],
    const uint32_t atomization_len, void* atomization_cotraces[], const uint32_t total_indicators_len,
    _Bool enforce_sixth_axiom, unsigned int seed, void* gsm);
void updateUnionModelWithSetOfPduples(
    void** atoms_to_keep, void** atoms_deleted, void** exclude_from_pinningterm, void* unionModel, void* duples,
    int64_t* unionUpdateEntrance, int64_t* lastUnionUpdate, void* gsm);
void calculateLowerAtomicSegments(
    segmentHead** element_las[], Space* space, segmentHead* las[], uint32_t las_idx[], uint32_t las_len,
    Atomization* atomization, generalSegmentManager* gsm);
void calculateLowerAtomicSegment(
    segmentHead** ret_las[], Atomization* atomization, CS* constantSet, generalSegmentManager* gsm);
uint32_t crossPositiveDuples(
    void** ret_crossed, void** ret_not_crossed, int* ret_lastj, uint32_t* ret_epoch, void* atomization, void* constants,
    void* positive_duples, void** stored_dif_cotrace_of_constant, int64_t constToSurrogate_len,
    int64_t* constToSurrogate_keys, int64_t* constToSurrogate_values, uint32_t total_indicators_len,
    _Bool* do_not_store_these_rels, struct CrossPositiveDuples_Params params, unsigned int seed, void* gsm);
void selectAllUsefulIndicators(
    void** take, void** duples_keep, uint32_t duples_len, void* discardedIndicators, void* rel_L_freeTrace[],
    void* rel_R_freeTrace[], _Bool duples_hyp[], _Bool verbose, void* gsm);
void reduceIndicators(
    uint32_t duples_len, uint32_t num_indicators, void** discardedIndicators, void* rel_L_freeTrace[],
    void* rel_R_freeTrace[], void** singles, _Bool verbose, unsigned int seed, void* gsm);

/* Loading and saving */
int64_t segment_getAllSegmentsBufferLength(void** segments, int segments_len);
void segment_getAllSegmentsBuffer(char* buffer, void** segments, int segments_len);
void segment_buildFromBuffer(char* buffer, void** segments[], void* gsm);

/* Linkers */
Space* linkSpace(
    uint32_t sp_len, segmentHead* sp_cset_constants[], uint32_t sp_cset_chains_len[], ChainId_t sp_cset_chains_id[],
    ChainVal_t sp_cset_chains_value[], ChainCon_t sp_cset_chains_constant[], segmentHead** sp_ftrace[],
    segmentHead** sp_trace[]);
void unlinkSpace(void* space);
Space* linkSpace_lcs(uint32_t sp_len, LCS* sp_cset_lcs[], segmentHead** sp_ftrace[], segmentHead** sp_trace[]);
void unlinkSpace_lcs(Space* space);
Tracer* linkTracer(
    uint32_t tr_ind_len, segmentHead** tr_ind_constants[], uint32_t tr_ind_chains_len[], ChainId_t tr_ind_chains_id[],
    ChainVal_t tr_ind_chains_value[], ChainCon_t tr_ind_chains_constant[], uint32_t tr_atind_len,
    segmentHead* tr_atind_constants[], uint32_t tr_atind_chains_len[], ChainId_t tr_atind_chains_id[],
    ChainVal_t tr_atind_chains_value[], ChainCon_t tr_atind_chains_constant[]);
void unlinkTracer(void* tracer);
Tracer* linkTracer_ucs(
    uint32_t tr_ind_len, segmentHead** tr_ind_constants[], uint32_t tr_ind_chains_len[], ChainId_t tr_ind_chains_id[],
    ChainVal_t tr_ind_chains_value[], ChainCon_t tr_ind_chains_constant[], uint32_t tr_atind_len, UCS* tr_atind_ucs[]);
void unlinkTracer_ucs(void* tracer);
Atomization* linkAtomization(
    uint32_t atomization_len, segmentHead* atomization_at_ucs_constants[], uint32_t atomization_at_ucs_chains_len[],
    ChainId_t atomization_at_ucs_chains_id[], ChainVal_t atomization_at_ucs_chains_value[],
    ChainCon_t atomization_at_ucs_chains_constant[], segmentHead** atomization_at_trace[]);
void unlinkAtomization(void* atomization);
Atomization* linkAtomization_ucs(
    uint32_t atomization_len, UCS* atomization_at_ucs[], segmentHead** atomization_at_trace[]);
void unlinkAtomization_ucs(Atomization* atomization);
Atomization_s* linkAtomization_s(
    uint32_t atomization_len, segmentHead* atomization_at_ucs_constants[], uint32_t atomization_at_ucs_chains_len[],
    ChainId_t atomization_at_ucs_chains_id[], ChainVal_t atomization_at_ucs_chains_value[],
    ChainCon_t atomization_at_ucs_chains_constant[], segmentHead* atomization_at_trace[], uint32_t atomization_epoch[],
    uint32_t atomization_G[], uint32_t atomization_gen[], generalSegmentManager* gsm);
void unlinkAtomization_s(void* atomization, void* gsm);
Atomization_s* linkAtomization_s_ucs(
    uint32_t atomization_len, UCS* atomization_at_ucs[], segmentHead* atomization_at_trace[],
    uint32_t atomization_epoch[], uint32_t atomization_G[], uint32_t atomization_gen[], generalSegmentManager* gsm);
void unlinkAtomization_s_ucs(Atomization_s* atomization, generalSegmentManager* gsm);
void extractAtomization_s(
    void* atomization, void** at_ucs_constants[], void** at_trace[], uint32_t at_chains_len[], uint32_t at_epoch[],
    uint32_t at_G[], uint32_t at_gen[]);
void extractChain_s(
    Atomization_s* atomization, uint32_t idx, uint32_t chains_len, ChainId_t at_chains_id[],
    ChainCon_t at_chains_constant[], ChainVal_t at_chains_value[]);
CS* linkCS_constants(
    segmentHead* cs_constants, uint32_t cs_chains_len, ChainId_t cs_chains_as_dict_id[],
    ChainVal_t cs_chains_as_dict_value[], ChainCon_t cs_chains_as_dict_constant[]);
void unlinkCS_constants(void* cs);
Duples* linkDuple(
    uint32_t rel_len, segmentHead* L_constants[], uint32_t L_chains_len[], ChainId_t L_chains_id[],
    ChainVal_t L_chains_value[], ChainCon_t L_chains_constant[], segmentHead* R_constants[], uint32_t R_chains_len[],
    ChainId_t R_chains_id[], ChainVal_t R_chains_value[], ChainCon_t R_chains_constant[], int rel_hyp[]);
void unlinkDuple(void* rels);

/* General Segment Manager */
void* createGenSegMgr();
