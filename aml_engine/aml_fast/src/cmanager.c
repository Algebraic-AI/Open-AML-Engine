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

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "bitarrays.h"
#include "aml_errors.h"
#include "cbar.h"
#include "cmanager_structs.h"
#include "hashMap.h"
#include "lcsegment_structs.h"

#define COLOR_RED "\033[1;31m"
#define COLOR_RESET "\033[0m"



// map["string"] = int
typedef struct NodeStrI64 {
    char* key;
    ChainCon_t value;
} NodeStrI64;
char* MapStrI64_getKey(pointer data) { return ((NodeStrI64*)data)->key; }

// map[int] = "string"
typedef struct NodeI64Str {
    ChainCon_t key;
    char* value;
} NodeI64Str;
char* MapI64Str_getKey(pointer data) { return (char*)&((NodeI64Str*)data)->key; }

// map[chain:int][value:float] = const:int
typedef struct NodeU32Node {
    hashMap* node;
    ChainId_t key;
} NodeU32Node;
char* MapU32Node_getKey(pointer data) { return (char*)&((NodeU32Node*)data)->key; }

// map[value:float] = const:int
// double has sizeof = 4, so we can use the same hashmaps we use for uint64_t
typedef struct NodeFloatI64 {
    ChainCon_t value;
    ChainVal_t key;
} NodeFloatI64;
char* MapFloatI64_getKey(pointer data) { return (char*)&((NodeFloatI64*)data)->key; }

// map[const:int] = [chain:int, value:float]
typedef struct NodeI64Pair {
    ChainCon_t key;
    ChainId_t chain;
    ChainVal_t value;
} NodeI64Pair;
char* MapI64Pair_getKey(pointer data) { return (char*)&((NodeI64Pair*)data)->key; }

// Cmanager

// Allocate and initialize memory
Cmanager* Cmanager_init()
{
    Cmanager* cm = (Cmanager*)malloc(sizeof(Cmanager));
    cm->lastDefConstantOrChain = -1;
    cm->definedWithName = hashMap_new(NULL, 42, &MapStrI64_getKey);
    cm->reversedNameDict = hashMap_new(NULL, 42, &MapI64Str_getKey);
    cm->embeddingConstants = NULL;
    return cm;
}

void Cmanager_deinit(Cmanager* cm, generalSegmentManager* gsm)
{
    // Clear and delete cm->definedWithName
    {
        hashMap_startIteration(cm->definedWithName);
        NodeStrI64* node = hashMap_next(cm->definedWithName);
        while (node) {
            free(node->key);
            free(node);
            node = hashMap_next(cm->definedWithName);
        }
        hashMap_delete(&cm->definedWithName);
    }

    // Delete cm->reversedNameDict
    {
        hashMap_startIteration(cm->reversedNameDict);
        NodeI64Str* node = hashMap_next(cm->reversedNameDict);
        while (node) {
            free(node);
            node = hashMap_next(cm->reversedNameDict);
        }
        hashMap_delete(&cm->reversedNameDict);
    }

    // Dealloc cm->embeddingConstants
    generalSegmentManager_returnSegment(gsm, &cm->embeddingConstants);

    // Free cmanager
    free(cm);
}

Cmanager* Cmanager_init_from(
    ChainCon_t lastDefConstantOrChain, size_t name_len, ChainCon_t* name_constants, char** name_values,
    segmentHead* embeddingConstants, generalSegmentManager* gsm)
{
    Cmanager* cm = (Cmanager*)malloc(sizeof(Cmanager));

    cm->lastDefConstantOrChain = lastDefConstantOrChain;

    cm->embeddingConstants = NULL;
    segment_clone_to(&cm->embeddingConstants, embeddingConstants, gsm);

    cm->definedWithName = hashMap_new(NULL, 42, &MapStrI64_getKey);
    cm->reversedNameDict = hashMap_new(NULL, 42, &MapI64Str_getKey);
    for (size_t idx = 0; idx < name_len; ++idx) {
        char* name_dup = strdup(name_values[idx]);
        {  // self.definedWithName[name] = c
            NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
            new_node->key = name_dup;
            new_node->value = name_constants[idx];
            hashMap_map(cm->definedWithName, new_node->key, (pointer)new_node);
        }
        {  // self.reversedNameDict[c] = name
            NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
            new_node->key = name_constants[idx];
            new_node->value = name_dup;
            hashMapI64_map(cm->reversedNameDict, new_node->key, (pointer)new_node);
        }
    }

    return cm;
}

ChainCon_t Cmanager_getLastDefConstantOrChain(Cmanager* cm)
{
    return cm->lastDefConstantOrChain;  //
}

void Cmanager_setLastDefConstantOrChain(Cmanager* cm, ChainCon_t value)
{
    cm->lastDefConstantOrChain = value;  //
}

ChainCon_t Cmanager_setNewConstantIndex(Cmanager* cm, generalSegmentManager* gsm)
{
    cm->lastDefConstantOrChain += 1;
    segment_addItem(&cm->embeddingConstants, cm->lastDefConstantOrChain, gsm);
    return cm->lastDefConstantOrChain;
}

ChainCon_t Cmanager_setNewConstantIndexWithName(Cmanager* cm, char* name, generalSegmentManager* gsm)
{
    cm->lastDefConstantOrChain += 1;
    segment_addItem(&cm->embeddingConstants, cm->lastDefConstantOrChain, gsm);
    char* name_dup = strdup(name);

    /*     self.definedWithName[name] = c */
    {
        NodeStrI64* node = hashMap_get(cm->definedWithName, name);
        IF_THEN_ABORT(node, "constant name '%s' already exists", name);

        NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
        new_node->key = name_dup;
        new_node->value = cm->lastDefConstantOrChain;
        hashMap_map(cm->definedWithName, name_dup, (pointer)new_node);
    }

    /*     self.reversedNameDict[c] = name */
    {
        NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
        new_node->key = cm->lastDefConstantOrChain;
        new_node->value = name_dup;
        hashMapI64_map(cm->reversedNameDict, cm->lastDefConstantOrChain, (pointer)new_node);
    }

    return cm->lastDefConstantOrChain;
}

// Name an existing constant: shared by Cmanager and Cmanagerchains
static void set_constant_name(hashMap* definedWithName, hashMap* reversedNameDict, char* name, ChainCon_t index)
{
    char* name_dup = strdup(name);
    {
        NodeStrI64* node = hashMap_get(definedWithName, name);
        IF_THEN_ABORT(node, "constant name '%s' already exists", name);

        NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
        new_node->key = name_dup;
        new_node->value = index;
        hashMap_map(definedWithName, name_dup, (pointer)new_node);
    }

    {
        NodeI64Str* node = hashMapI64_get(reversedNameDict, index);
        IF_THEN_ABORT(node, "constant %" PRId64 " already has the name '%s'", (int64_t)index, node->value);

        NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
        new_node->key = index;
        new_node->value = name_dup;
        hashMapI64_map(reversedNameDict, index, (pointer)new_node);
    }
}

void Cmanager_setConstantWithNameAndIndex(Cmanager* cm, char* name, ChainCon_t index)
{
    set_constant_name(cm->definedWithName, cm->reversedNameDict, name, index);
}

void Cmanager_getConstantSet(Cmanager* cm, segmentHead** ret, generalSegmentManager* gsm)
{
    segment_clone_to(ret, cm->embeddingConstants, gsm);
}

size_t Cmanager_getReversedNameDictionaryLength(Cmanager* cm)
{
    return hashMap_count(cm->reversedNameDict);  //
}

void Cmanager_getReversedNameDictionaryKeys(ChainCon_t ret[], size_t len, Cmanager* cm)
{
    size_t idx = 0;
    hashMap_startIteration(cm->reversedNameDict);
    NodeI64Str* node = hashMap_next(cm->reversedNameDict);
    while (node) {
        ret[idx] = node->key;
        idx++;
        node = hashMap_next(cm->reversedNameDict);
    }
    IF_THEN_ABORT(idx != len, "Incorrect array size in Cmanager_getReversedNameDictionaryKeys");
}

// Returns NULL when the constant has no name
char* Cmanager_getReversedNameDictionaryValue(Cmanager* cm, ChainCon_t key)
{
    NodeI64Str* node = hashMapI64_get(cm->reversedNameDict, key);
    return node ? node->value : NULL;
}

// Index of the constant or chain with this name, -1 when no constant or chain has it
int64_t Cmanager_getIndexOfName(Cmanager* cm, char* name)
{
    NodeStrI64* node = hashMap_get(cm->definedWithName, name);
    return node ? node->value : -1;
}

void Cmanager_updateConstantsTo(
    Cmanager* cm, segmentHead* atomization[], size_t atomization_len, segmentHead* union_model[],
    size_t union_model_len, segmentHead* stored_positives[], size_t stored_positives_len, bool verbose,
    generalSegmentManager* gsm)
{
    segmentHead* standing = NULL;
    segmentWriter writer_standing;
    segmentWriter_set(&writer_standing, &standing, gsm);

    for (size_t at_idx = 0; at_idx < atomization_len; ++at_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, atomization[at_idx]);
    }

    for (size_t at_idx = 0; at_idx < union_model_len; ++at_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, union_model[at_idx]);
    }

    // stored_positives should contain both duple.L and duple.R
    for (size_t r_idx = 0; r_idx < stored_positives_len; ++r_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, stored_positives[r_idx]);
    }

    segmentHead* toDelete = NULL;
    segment_subtract_to(&toDelete, cm->embeddingConstants, standing, gsm);

    if (verbose) {
        printf("- Standing: %d\n", segment_countItems(standing));
        printf("- Deleting: %d\n", segment_countItems(toDelete));
    }

    if (toDelete) {
        segment_intersect(&cm->embeddingConstants, standing, gsm);
    }

    generalSegmentManager_returnSegment(gsm, &toDelete);
    generalSegmentManager_returnSegment(gsm, &standing);
}

// Cmanagerchains

// Allocate and initialize memory
Cmanagerchains* Cmanagerchains_init()
{
    Cmanagerchains* cm = (Cmanagerchains*)malloc(sizeof(Cmanagerchains));
    cm->lastDefConstantOrChain = -1;
    cm->definedWithName = hashMap_new(NULL, 42, &MapStrI64_getKey);
    cm->reversedNameDict = hashMap_new(NULL, 42, &MapI64Str_getKey);
    cm->embeddingConstants = NULL;
    cm->constOfChains = hashMap_new(NULL, 42, &MapU32Node_getKey);
    cm->valuesOfConstInChains = hashMap_new(NULL, 42, &MapI64Pair_getKey);
    cm->static_embedding = true;
    return cm;
}

void Cmanagerchains_setStatic(Cmanagerchains* cm, bool static_embedding)
{
    cm->static_embedding = static_embedding;
}

void Cmanagerchains_deinit(Cmanagerchains* cm, generalSegmentManager* gsm)
{
    {  // Clear and delete cm->definedWithName
        hashMap_startIteration(cm->definedWithName);
        NodeStrI64* node = hashMap_next(cm->definedWithName);
        while (node) {
            free(node->key);
            free(node);
            node = hashMap_next(cm->definedWithName);
        }
        hashMap_delete(&cm->definedWithName);
    }

    {  // Delete cm->reversedNameDict
        hashMap_startIteration(cm->reversedNameDict);
        NodeI64Str* node = hashMap_next(cm->reversedNameDict);
        while (node) {
            free(node);
            node = hashMap_next(cm->reversedNameDict);
        }
        hashMap_delete(&cm->reversedNameDict);
    }

    {  // Delete cm->constOfChains
        hashMap_startIteration(cm->constOfChains);
        NodeU32Node* node;
        while ((node = hashMap_next(cm->constOfChains))) {
            {
                hashMap_startIteration(node->node);
                NodeFloatI64* node_del;
                while ((node_del = hashMap_next(node->node))) {
                    free(node_del);
                }
                hashMap_delete(&node->node);
            }
            free(node);
        }
        hashMap_delete(&cm->constOfChains);
    }

    {  // Delete cm->valuesOfConstInChains
        hashMap_startIteration(cm->valuesOfConstInChains);
        NodeI64Pair* node = hashMap_next(cm->valuesOfConstInChains);
        while (node) {
            free(node);
            node = hashMap_next(cm->valuesOfConstInChains);
        }
        hashMap_delete(&cm->valuesOfConstInChains);
    }

    // Dealloc cm->embeddingConstants
    generalSegmentManager_returnSegment(gsm, &cm->embeddingConstants);

    // Free cmanager
    free(cm);
}

Cmanagerchains* Cmanagerchains_init_from(
    ChainCon_t lastDefConstantOrChain, size_t name_len, ChainCon_t name_constants[], char* name_values[],
    size_t constOfChains_len, ChainId_t constOfChains_chains[], size_t valuesOfConstInChains_len,
    ChainCon_t valuesOfConstInChains_constant[], ChainId_t valuesOfConstInChains_chain[],
    ChainVal_t valuesOfConstInChains_value[], segmentHead* embeddingConstants, bool static_embedding,
    generalSegmentManager* gsm)
{
    Cmanagerchains* cm = (Cmanagerchains*)malloc(sizeof(Cmanagerchains));
    cm->lastDefConstantOrChain = lastDefConstantOrChain;

    cm->definedWithName = hashMap_new(NULL, 42, &MapStrI64_getKey);
    cm->reversedNameDict = hashMap_new(NULL, 42, &MapI64Str_getKey);
    for (size_t idx = 0; idx < name_len; ++idx) {
        char* name_dup = strdup(name_values[idx]);
        {  // self.definedWithName[name] = c
            NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
            new_node->key = name_dup;
            new_node->value = name_constants[idx];
            hashMap_map(cm->definedWithName, new_node->key, (pointer)new_node);
        }
        {  // self.reversedNameDict[c] = name
            NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
            new_node->key = name_constants[idx];
            new_node->value = name_dup;
            hashMapI64_map(cm->reversedNameDict, new_node->key, (pointer)new_node);
        }
    }

    cm->embeddingConstants = NULL;
    segment_clone_to(&cm->embeddingConstants, embeddingConstants, gsm);

    cm->constOfChains = hashMap_new(NULL, 42, &MapU32Node_getKey);
    cm->valuesOfConstInChains = hashMap_new(NULL, 42, &MapI64Pair_getKey);
    for (size_t idx = 0; idx < constOfChains_len; ++idx) {
        NodeU32Node* new_node = (NodeU32Node*)malloc(sizeof(NodeU32Node));
        new_node->key = constOfChains_chains[idx];
        new_node->node = hashMap_new(NULL, 42, &MapFloatI64_getKey);
        hashMapU32_map(cm->constOfChains, new_node->key, (pointer)new_node);
    }
    for (size_t idx = 0; idx < valuesOfConstInChains_len; ++idx) {
        {  // self.constOfChains[chain][value] = constant
            NodeU32Node* node_chain = hashMapU32_get(cm->constOfChains, valuesOfConstInChains_chain[idx]);
            IF_THEN_ABORT(!node_chain, "Error: Chain does not exist.");

            NodeFloatI64* node_value_new = (NodeFloatI64*)malloc(sizeof(NodeFloatI64));
            node_value_new->key = valuesOfConstInChains_value[idx];
            node_value_new->value = valuesOfConstInChains_constant[idx];
            hashMapDouble_map(node_chain->node, node_value_new->key, (pointer)node_value_new);
        }
        {  // self.valuesOfConstInChains[constant] = [chain, value]
            NodeI64Pair* node_const_new = (NodeI64Pair*)malloc(sizeof(NodeI64Pair));
            node_const_new->key = valuesOfConstInChains_constant[idx];
            node_const_new->chain = valuesOfConstInChains_chain[idx];
            node_const_new->value = valuesOfConstInChains_value[idx];
            hashMapI64_map(cm->valuesOfConstInChains, node_const_new->key, (pointer)node_const_new);
        }
    }

    cm->static_embedding = static_embedding;
    return cm;
}

void setConstants(Cmanagerchains* cm, segmentHead* segment, generalSegmentManager* gsm)
{
    segment_clone_to(&cm->embeddingConstants, segment, gsm);
}

ChainCon_t Cmanagerchains_getLastDefConstantOrChain(Cmanagerchains* cm)
{
    return cm->lastDefConstantOrChain;  //
}

void Cmanagerchains_setLastDefConstantOrChain(Cmanagerchains* cm, ChainCon_t value)
{
    cm->lastDefConstantOrChain = value;  //
}

void Cmanagerchains_setConstantWithNameAndIndex(Cmanagerchains* cm, char* name, ChainCon_t index)
{
    set_constant_name(cm->definedWithName, cm->reversedNameDict, name, index);
}

bool Cmanagerchains_getStatic(Cmanagerchains* cm)
{
    return cm->static_embedding;  //
}

size_t Cmanagerchains_constOfChains_len(Cmanagerchains* cm)
{
    return hashMap_count(cm->constOfChains);  //
}

void Cmanagerchains_constOfChains_keys(Cmanagerchains* cm, ChainId_t* chain)
{
    int64_t idx = 0;
    hashMap_startIteration(cm->constOfChains);
    NodeU32Node* node;
    while ((node = hashMap_next(cm->constOfChains))) {
        chain[idx] = node->key;
        ++idx;
    }
    IF_THEN_ABORT(hashMap_count(cm->constOfChains) != idx, "Cmanagerchains_constOfChains_keys: Mismatched lengths");
}

bool Cmanagerchains_valuesOfConstInChains(Cmanagerchains* cm, ChainCon_t constant, ChainId_t* chain, ChainVal_t* value)
{
    NodeI64Pair* node_const = hashMapI64_get(cm->valuesOfConstInChains, constant);
    if (!node_const) return false;
    *chain = node_const->chain;
    *value = node_const->value;
    return true;
}

typedef struct IndexedChain {
    Chain chain;
    uint32_t position;  // in the input, so chains of the same id keep their order
} IndexedChain;

static int compareIndexedChains(const void* a, const void* b)
{
    const IndexedChain* x = (const IndexedChain*)a;
    const IndexedChain* y = (const IndexedChain*)b;
    if (x->chain.id != y->chain.id) return (x->chain.id < y->chain.id) ? -1 : 1;
    return (x->position < y->position) ? -1 : (x->position > y->position);
}

static int compareConstants(const void* a, const void* b)
{
    ChainCon_t x = *(const ChainCon_t*)a;
    ChainCon_t y = *(const ChainCon_t*)b;
    return (x > y) - (x < y);
}

// Fills an empty LCSegment from a list of constants in one call: the constants
// segment holds all of them, and those in a chain are also added to the chains,
// sorted by chain id (stable). Same result as the per-constant loop of
// LCSegment_impl_wChains_fast.__init__.
void Cmanagerchains_setLCSegmentFromConstants(
    Cmanagerchains* cm, LCSegment* lcs, const ChainCon_t constants[], uint32_t constants_len,
    generalSegmentManager* gsm)
{
    IF_THEN_ABORT(lcs->constants != NULL || lcs->chains_len != 0,
        "Cmanagerchains_setLCSegmentFromConstants: the LCSegment is not empty");
    if (constants_len == 0) return;

    ChainCon_t* sorted = (ChainCon_t*)malloc(constants_len * sizeof(ChainCon_t));
    IndexedChain* chains = (IndexedChain*)malloc(constants_len * sizeof(IndexedChain));
    IF_THEN_ABORT(!sorted || !chains, "Cmanagerchains_setLCSegmentFromConstants: out of memory");

    uint32_t chains_len = 0;
    for (uint32_t k = 0; k < constants_len; ++k) {
        ChainCon_t c = constants[k];
        IF_THEN_ABORT(c < 0 || c > INT32_MAX,
            "Cmanagerchains_setLCSegmentFromConstants: constant %" PRId64 " is out of range", c);
        sorted[k] = c;
        NodeI64Pair* node = hashMapI64_get(cm->valuesOfConstInChains, c);
        if (node) {
            chains[chains_len].chain.id = node->chain;
            chains[chains_len].chain.value = node->value;
            chains[chains_len].chain.constant = c;
            chains[chains_len].position = k;
            ++chains_len;
        }
    }

    // Sorted input takes the writer's append path. The segment is built apart and
    // cloned, as LCSegment_setConstants does: the clone has the exact size, without
    // the writer's spare capacity, which made updateTraces several times slower.
    qsort(sorted, constants_len, sizeof(ChainCon_t), compareConstants);
    segmentHead* built = NULL;
    segmentWriter writer;
    segmentWriter_set(&writer, &built, gsm);
    for (uint32_t k = 0; k < constants_len; ++k) {
        segmentWriter_addItem(&writer, (int)sorted[k]);
    }
    free(sorted);
    segment_clone_to(&lcs->constants, built, gsm);
    generalSegmentManager_returnSegment(gsm, &built);

    if (chains_len) {
        qsort(chains, chains_len, sizeof(IndexedChain), compareIndexedChains);
        lcs->chains = (Chain*)malloc(chains_len * sizeof(Chain));
        IF_THEN_ABORT(!lcs->chains, "Cmanagerchains_setLCSegmentFromConstants: out of memory");
        for (uint32_t k = 0; k < chains_len; ++k) {
            lcs->chains[k] = chains[k].chain;
        }
        lcs->chains_len = chains_len;
    }
    free(chains);
}

size_t Cmanagerchains_valuesOfConstInChains_len(Cmanagerchains* cm) { return hashMap_count(cm->valuesOfConstInChains); }

void Cmanagerchains_valuesOfConstInChains_items(
    Cmanagerchains* cm, ChainCon_t* constant, ChainId_t* chain, ChainVal_t* value)
{
    int64_t idx = 0;
    hashMap_startIteration(cm->valuesOfConstInChains);
    NodeI64Pair* node;
    while ((node = hashMap_next(cm->valuesOfConstInChains))) {
        constant[idx] = node->key;
        chain[idx] = node->chain;
        value[idx] = node->value;
        ++idx;
    }
    IF_THEN_ABORT(
        hashMap_count(cm->valuesOfConstInChains) != idx,
        "Cmanagerchains_valuesOfConstInChains_items: Mismatched lengths");
}

void Cmanagerchains_valuesOfConstInChains_constants(Cmanagerchains* cm, ChainCon_t* constant)
{
    int64_t idx = 0;
    hashMap_startIteration(cm->valuesOfConstInChains);
    NodeI64Pair* node;
    while ((node = hashMap_next(cm->valuesOfConstInChains))) {
        constant[idx] = node->key;
        ++idx;
    }
    IF_THEN_ABORT(
        hashMap_count(cm->valuesOfConstInChains) != idx,
        "Cmanagerchains_valuesOfConstInChains_constants: Mismatched lengths");
}

void Cmanagerchains_setValuesOfConstInChains_items(
    Cmanagerchains* cm, size_t valuesOfConstInChains_len, ChainCon_t* constant, ChainId_t* chain, ChainVal_t* value)
{
    for (size_t idx = 0; idx < valuesOfConstInChains_len; ++idx) {
        NodeI64Pair* node_const_new = (NodeI64Pair*)malloc(sizeof(NodeI64Pair));
        node_const_new->key = constant[idx];
        node_const_new->chain = chain[idx];
        node_const_new->value = value[idx];
        hashMapI64_map(cm->valuesOfConstInChains, node_const_new->key, (pointer)node_const_new);
    }
}

ChainCon_t Cmanagerchains_setNewConstantIndex(Cmanagerchains* cm, generalSegmentManager* gsm)
{
    cm->lastDefConstantOrChain += 1;
    segment_addItem(&cm->embeddingConstants, cm->lastDefConstantOrChain, gsm);
    return cm->lastDefConstantOrChain;
}

ChainCon_t Cmanagerchains_setNewConstantIndexWithName(Cmanagerchains* cm, char* name, generalSegmentManager* gsm)
{
    // c = self.setNewConstantIndex()
    cm->lastDefConstantOrChain += 1;
    segment_addItem(&cm->embeddingConstants, cm->lastDefConstantOrChain, gsm);

    char* name_dup = strdup(name);

    // self.definedWithName[name] = c
    {
        NodeStrI64* node = hashMap_get(cm->definedWithName, name);
        IF_THEN_ABORT(node, "constant name '%s' already exists", name);

        NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
        new_node->key = name_dup;
        new_node->value = cm->lastDefConstantOrChain;
        hashMap_map(cm->definedWithName, name_dup, (pointer)new_node);
    }

    // self.reversedNameDict[c] = name
    {
        NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
        new_node->key = cm->lastDefConstantOrChain;
        new_node->value = name_dup;
        hashMapI64_map(cm->reversedNameDict, cm->lastDefConstantOrChain, (pointer)new_node);
    }

    return cm->lastDefConstantOrChain;
}

ChainCon_t Cmanagerchains_setNewConstantInAChainIndex(
    Cmanagerchains* cm, ChainId_t chain, ChainVal_t value, generalSegmentManager* gsm)
{
    cm->lastDefConstantOrChain += 1;
    segment_addItem(&cm->embeddingConstants, cm->lastDefConstantOrChain, gsm);

    {
        // self.constOfChains[chain][value] = self.lastDefConstantOrChain
        NodeU32Node* node_chain = hashMapU32_get(cm->constOfChains, chain);
        IF_THEN_ABORT(!node_chain, "Error: Chain does not exist.");

        NodeFloatI64* node_value = hashMapDouble_get(node_chain->node, value);
        IF_THEN_ABORT(node_value, "Error: Value already defined in chain.");

        NodeFloatI64* node_value_new = (NodeFloatI64*)malloc(sizeof(NodeFloatI64));
        node_value_new->key = value;
        node_value_new->value = cm->lastDefConstantOrChain;
        hashMapDouble_map(node_chain->node, node_value_new->key, (pointer)node_value_new);
    }

    {
        // self.valuesOfConstInChains[self.lastDefConstantOrChain] = [chain, value]
        NodeI64Pair* node_const = hashMapI64_get(cm->valuesOfConstInChains, cm->lastDefConstantOrChain);
        IF_THEN_ABORT(node_const, "Error: constant already exists.");

        NodeI64Pair* node_const_new = (NodeI64Pair*)malloc(sizeof(NodeI64Pair));
        node_const_new->key = cm->lastDefConstantOrChain;
        node_const_new->chain = chain;
        node_const_new->value = value;
        hashMapI64_map(cm->valuesOfConstInChains, node_const_new->key, (pointer)node_const_new);
    }

    return cm->lastDefConstantOrChain;
}

ChainId_t Cmanagerchains_setNewChainIndex(Cmanagerchains* cm)
{
    /* self.lastDefConstantOrChain += 1 */
    cm->lastDefConstantOrChain += 1;

    /* self.constOfChains[self.lastDefConstantOrChain] = {} */
    {
        IF_THEN_ABORT(cm->lastDefConstantOrChain > UINT32_MAX, "too many constants for a 32-bit chain index");
        NodeU32Node* node = hashMapU32_get(cm->constOfChains, (ChainId_t)cm->lastDefConstantOrChain);
        IF_THEN_ABORT(node, "chain %" PRId64 " already exists", (int64_t)cm->lastDefConstantOrChain);

        // NOTE: we assume chains are created with the embedding (not a huge amount)
        //       and not during training -> we cast the key from u64 to u32
        NodeU32Node* new_node = (NodeU32Node*)malloc(sizeof(NodeU32Node));
        new_node->key = (ChainId_t)cm->lastDefConstantOrChain;
        new_node->node = hashMap_new(NULL, 42, &MapFloatI64_getKey);
        hashMapU32_map(cm->constOfChains, new_node->key, (pointer)new_node);
    }

    /* return self.lastDefConstantOrChain */
    return cm->lastDefConstantOrChain;
}

ChainId_t Cmanagerchains_setNewChainIndexWithName(Cmanagerchains* cm, char* name)
{
    // First advance lastDefConstantOrChain index and create memory for constOfChains
    ChainId_t c = Cmanagerchains_setNewChainIndex(cm);

    char* name_dup = strdup(name);

    /*     self.definedWithName[name] = c */
    {
        NodeStrI64* node = hashMap_get(cm->definedWithName, name);
        IF_THEN_ABORT(node, "constant name '%s' already exists", name);

        NodeStrI64* new_node = (NodeStrI64*)malloc(sizeof(NodeStrI64));
        new_node->key = name_dup;
        new_node->value = cm->lastDefConstantOrChain;
        hashMap_map(cm->definedWithName, name_dup, (pointer)new_node);
    }

    /*     self.reversedNameDict[c] = name */
    {
        NodeI64Str* new_node = (NodeI64Str*)malloc(sizeof(NodeI64Str));
        new_node->key = cm->lastDefConstantOrChain;
        new_node->value = name_dup;
        hashMapI64_map(cm->reversedNameDict, cm->lastDefConstantOrChain, (pointer)new_node);
    }

    return c;
}

bool Cmanagerchains_isInChain(Cmanagerchains* cm, ChainCon_t constant)
{
    return hashMapI64_get(cm->valuesOfConstInChains, constant) != NULL;
}

void Cmanagerchains_getConstantSet(Cmanagerchains* cm, segmentHead** ret, generalSegmentManager* gsm)
{
    segment_clone_to(ret, cm->embeddingConstants, gsm);
}

void Cmanagerchains_getCSof(
    segmentHead** ret, Cmanagerchains* cm, ChainId_t chain, ChainVal_t value, generalSegmentManager* gsm)
{
    IF_THEN_ABORT(*ret, "The return bitarray must be empty");

    NodeU32Node* node_chain = hashMapU32_get(cm->constOfChains, chain);
    if (!node_chain) return;

    hashMap_startIteration(node_chain->node);
    NodeFloatI64* node;
    while ((node = hashMap_next(node_chain->node))) {
        if (node->key >= value) {
            segment_addItem(ret, node->value, gsm);
        }
    }
}

void Cmanagerchains_getCSof_unsafe(
    segmentHead** ret, Cmanagerchains* cm, ChainId_t chain, ChainVal_t value, generalSegmentManager* gsm)
{
    NodeU32Node* node_chain = hashMapU32_get(cm->constOfChains, chain);
    if (!node_chain) return;

    hashMap_startIteration(node_chain->node);
    NodeFloatI64* node;
    while ((node = hashMap_next(node_chain->node))) {
        if (node->key >= value) {
            segment_addItem(ret, node->value, gsm);
        }
    }
}

// Returns false when the constant is not in a chain
bool Cmanagerchains_getUCSof(ChainId_t* ret_chain, ChainVal_t* ret_value, Cmanagerchains* cm, ChainCon_t constant)
{
    NodeI64Pair* node = hashMapI64_get(cm->valuesOfConstInChains, constant);
    if (!node) return false;
    *ret_chain = node->chain;
    *ret_value = node->value;
    return true;
}

// Returns -1 when the chain or the value does not exist
ChainCon_t Cmanagerchains_getConstantInChain(Cmanagerchains* cm, ChainId_t chain, ChainVal_t value)
{
    NodeU32Node* node_chain = hashMapU32_get(cm->constOfChains, chain);
    if (!node_chain) return -1;
    NodeFloatI64* node_value = hashMapDouble_get(node_chain->node, value);
    if (node_value) {
        return node_value->value;
    } else {
        return -1;
    }
}

// NOTE: This code is strikingly no faster despite calling hashMap functions way fewer times
ChainCon_t Cmanagerchains_getOrSetConstantIndexFromChainAndValue(
    Cmanagerchains* cm, ChainId_t chain, ChainVal_t value, generalSegmentManager* gsm)
{
    ChainCon_t ret = Cmanagerchains_getConstantInChain(cm, chain, value);
    if (ret == -1) {
        return Cmanagerchains_setNewConstantInAChainIndex(cm, chain, value, gsm);
    } else {
        return ret;
    }
}

size_t Cmanagerchains_getReversedNameDictionaryLength(Cmanagerchains* cm)
{
    return hashMap_count(cm->reversedNameDict);
}

void Cmanagerchains_getReversedNameDictionaryKeys(ChainCon_t ret[], size_t len, Cmanagerchains* cm)
{
    size_t idx = 0;
    hashMap_startIteration(cm->reversedNameDict);
    NodeI64Str* node = hashMap_next(cm->reversedNameDict);
    while (node) {
        ret[idx] = node->key;
        idx++;
        node = hashMap_next(cm->reversedNameDict);
    }
    IF_THEN_ABORT(idx != len, "Incorrect array size in Cmanagerchains_getReversedNameDictionaryKeys");
}

// Returns NULL when the constant has no name
char* Cmanagerchains_getReversedNameDictionaryValue(Cmanagerchains* cm, ChainCon_t key)
{
    NodeI64Str* node = hashMapI64_get(cm->reversedNameDict, key);
    return node ? node->value : NULL;
}

// Index of the constant or chain with this name, -1 when no constant or chain has it
int64_t Cmanagerchains_getIndexOfName(Cmanagerchains* cm, char* name)
{
    NodeStrI64* node = hashMap_get(cm->definedWithName, name);
    return node ? node->value : -1;
}

void Cmanagerchains_updateConstantsTo(
    Cmanagerchains* cm, segmentHead* atomization[], size_t atomization_len, segmentHead* union_model[],
    size_t union_model_len, segmentHead* stored_positives[], size_t stored_positives_len, bool verbose,
    generalSegmentManager* gsm)
{
    segmentHead* standing = NULL;
    segmentWriter writer_standing;
    segmentWriter_set(&writer_standing, &standing, gsm);

    for (size_t at_idx = 0; at_idx < atomization_len; ++at_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, atomization[at_idx]);
    }

    for (size_t at_idx = 0; at_idx < union_model_len; ++at_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, union_model[at_idx]);
    }

    // stored_positives should contain both duple.L and duple.R
    for (size_t r_idx = 0; r_idx < stored_positives_len; ++r_idx) {
        segmentWriter_addSegmentNoReturn(&writer_standing, stored_positives[r_idx]);
    }

    segmentHead* toDelete = NULL;
    segment_subtract_to(&toDelete, cm->embeddingConstants, standing, gsm);

    if (verbose) {
        printf("- Standing: %d\n", segment_countItems(standing));
        printf("- Deleting: %d\n", segment_countItems(toDelete));
    }

    if (toDelete) {
        {  // Remove deleted values from constOfChains
           // NOTE Creating a new hashmap is more expensive, but deleting values
           // on the fly was producing corruption errors
            // Create new constOfChains
            hashMap* constOfChains_new = hashMap_new(NULL, 42, &MapU32Node_getKey);

            // Iterate over old constOfChains
            hashMap_startIteration(cm->constOfChains);
            NodeU32Node* node_chain;
            while ((node_chain = hashMap_next(cm->constOfChains))) {
                // Create new node for chain:dict
                NodeU32Node* node_chain_new = (NodeU32Node*)malloc(sizeof(NodeU32Node));
                node_chain_new->key = node_chain->key;
                node_chain_new->node = hashMap_new(NULL, 42, &MapFloatI64_getKey);
                hashMapU32_map(constOfChains_new, node_chain_new->key, (pointer)node_chain_new);

                // Iterate old node
                hashMap_startIteration(node_chain->node);
                NodeFloatI64* node_value;
                while ((node_value = hashMap_next(node_chain->node))) {
                    if (!segment_containsItem(toDelete, node_value->value)) {
                        // If we keep it, we add new node to the new hashmap
                        NodeFloatI64* node_value_new = (NodeFloatI64*)malloc(sizeof(NodeFloatI64));
                        node_value_new->key = node_value->key;
                        node_value_new->value = node_value->value;
                        hashMapDouble_map(node_chain_new->node, node_value_new->key, (pointer)node_value_new);
                    }
                }
            }

            // Delete old cm->constOfChains
            {
                hashMap_startIteration(cm->constOfChains);
                NodeU32Node* node;
                while ((node = hashMap_next(cm->constOfChains))) {
                    {
                        hashMap_startIteration(node->node);
                        NodeFloatI64* node_del;
                        while ((node_del = hashMap_next(node->node))) {
                            free(node_del);
                        }
                        hashMap_delete(&node->node);
                    }
                    free(node);
                }
                hashMap_delete(&cm->constOfChains);
            }

            // Reassign new constOfChains
            cm->constOfChains = constOfChains_new;
        }

        {  // Remove deleted values from valuesOfConstInChains
            segmentReader reader;
            segmentReader_set(&reader, toDelete);
            while (segmentReader_nextItem(&reader)) {
                ChainCon_t c_idx = segmentReader_currentItem(&reader);
                void* node_to_free = hashMapI64_get(cm->valuesOfConstInChains, c_idx);
                hashMapI64_remove(cm->valuesOfConstInChains, c_idx);
                free(node_to_free);
            }
        }

        // Delete constants
        segment_intersect(&cm->embeddingConstants, standing, gsm);
    }

    generalSegmentManager_returnSegment(gsm, &standing);
    generalSegmentManager_returnSegment(gsm, &toDelete);
}
