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

typedef void Cmanager;
typedef void generalSegmentManager;
typedef void Cmanagerchains;

// Cmanager

void* Cmanager_init();
void Cmanager_deinit(void* cm, void* gsm);

void* Cmanager_init_from(
    int64_t lastDefConstantOrChain, size_t name_len, int64_t* name_constants, char** name_values,
    void* embeddingConstants, void* gsm);

int64_t Cmanager_getLastDefConstantOrChain(void* cm);
void Cmanager_setLastDefConstantOrChain(Cmanager* cm, ChainCon_t value);

int64_t Cmanager_setNewConstantIndex(void* cm, void* gsm);
int64_t Cmanager_setNewConstantIndexWithName(void* cm, char* name, void* gsm);

void Cmanager_setConstantWithNameAndIndex(Cmanager* cm, char* name, ChainCon_t index);

void Cmanager_getConstantSet(void* cm, void** ret, void* gsm);

void Cmanager_updateConstantsTo(
    void* cm, void* atomization[], size_t atomization_len, void* union_model[], size_t union_model_len,
    void* stored_positives[], size_t stored_positives_len, _Bool verbose, void* gsm);

size_t Cmanager_getReversedNameDictionaryLength(void* cm);
void Cmanager_getReversedNameDictionaryKeys(int64_t ret[], size_t len, void* cm);
char* Cmanager_getReversedNameDictionaryValue(void* cm, int64_t key);
int64_t Cmanager_getIndexOfName(void* cm, char* name);

// Cmanager chains

void* Cmanagerchains_init();
void Cmanagerchains_deinit(void* cm, void* gsm);

void* Cmanagerchains_init_from(
    int64_t lastDefConstantOrChain, size_t name_len, int64_t name_constants[], char* name_values[],
    size_t constOfChains_len, uint32_t constOfChains_chains[], size_t valuesOfConstInChains_len,
    int64_t valuesOfConstInChains_constant[], uint32_t valuesOfConstInChains_chain[],
    double valuesOfConstInChains_value[], void* embeddingConstants, _Bool static_embedding, void* gsm);

void setConstants(Cmanagerchains* cm, segmentHead* segment, generalSegmentManager* gsm);

int64_t Cmanagerchains_getLastDefConstantOrChain(void* cm);
void Cmanagerchains_setLastDefConstantOrChain(Cmanagerchains* cm, ChainCon_t value);
void Cmanagerchains_setConstantWithNameAndIndex(Cmanagerchains* cm, char* name, ChainCon_t index);
_Bool Cmanagerchains_getStatic(void* cm);
void Cmanagerchains_setStatic(Cmanagerchains* cm, _Bool static_embedding);
size_t Cmanagerchains_constOfChains_len(void* cm);
void Cmanagerchains_constOfChains_keys(void* cm, uint32_t* chain);
_Bool Cmanagerchains_valuesOfConstInChains(void* cm, int64_t constant, uint32_t* chain, double* value);
size_t Cmanagerchains_valuesOfConstInChains_len(void* cm);
void Cmanagerchains_setLCSegmentFromConstants(
    void* cm, void* lcs, const int64_t constants[], uint32_t constants_len, void* gsm);
void Cmanagerchains_valuesOfConstInChains_items(void* cm, int64_t* constant, uint32_t* chain, double* value);
void Cmanagerchains_valuesOfConstInChains_constants(void* cm, int64_t* constant);
void Cmanagerchains_setValuesOfConstInChains_items(
    Cmanagerchains* cm, size_t valuesOfConstInChains_len, ChainCon_t* constant, ChainId_t* chain, ChainVal_t* value);

// Create constants
int64_t Cmanagerchains_setNewConstantIndex(void* cm, void* gsm);
int64_t Cmanagerchains_setNewConstantIndexWithName(void* cm, char* name, void* gsm);
// Create chains
uint32_t Cmanagerchains_setNewChainIndex(void* cm);
uint32_t Cmanagerchains_setNewChainIndexWithName(void* cm, char* name);
// Add value to chains
int64_t Cmanagerchains_setNewConstantInAChainIndex(void* cm, uint32_t chain, double value, void* gsm);
int64_t Cmanagerchains_getOrSetConstantIndexFromChainAndValue(void* cm, uint32_t chain, double value, void* gsm);

_Bool Cmanagerchains_isInChain(void* cm, int64_t constant);
void Cmanagerchains_getConstantSet(void* cm, void** ret, void* gsm);
void Cmanagerchains_getCSof(void** ret, void* cm, uint32_t chain, double value, void* gsm);
_Bool Cmanagerchains_getUCSof(uint32_t* ret_chain, double* ret_value, void* cm, int64_t constant);
int64_t Cmanagerchains_getConstantInChain(void* cm, uint32_t chain, double value);

void Cmanagerchains_updateConstantsTo(
    void* cm, void* atomization[], size_t atomization_len, void* union_model[], size_t union_model_len,
    void* stored_positives[], size_t stored_positives_len, _Bool verbose, void* gsm);

size_t Cmanagerchains_getReversedNameDictionaryLength(void* cm);
void Cmanagerchains_getReversedNameDictionaryKeys(int64_t ret[], size_t len, void* cm);
char* Cmanagerchains_getReversedNameDictionaryValue(void* cm, int64_t key);
int64_t Cmanagerchains_getIndexOfName(void* cm, char* name);
