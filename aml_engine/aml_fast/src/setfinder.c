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

/* C version of core.SetFinder: a binary decision tree that stores each distinct
 * term (set of constants) once. Each internal node splits on one constant (terms
 * that contain it go to A, the rest to B); each leaf holds one term. A new term is
 * split from the term at its leaf on the smallest constant of their difference,
 * as in the Python version, so both build the same tree. */

#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

#include "aml_errors.h"
#include "bitarrays.h"
#include "cbar.h"

typedef struct SetFinderNode {
    int64_t c;               // split constant, -1 at a leaf
    uint32_t A;              // terms that contain c
    uint32_t B;              // terms that do not contain c
    int64_t index;           // leaf: index of the stored term, -1 while the leaf is empty
    segmentHead* constants;  // leaf: copy of the constants of the stored term
} SetFinderNode;

typedef struct SetFinder {
    SetFinderNode* nodes;  // nodes[0] is the root
    uint32_t len;
    uint32_t capacity;
} SetFinder;

static uint32_t new_node(SetFinder* sf, int64_t index, segmentHead* constants)
{
    if (sf->len == sf->capacity) {
        sf->capacity = sf->capacity ? 2 * sf->capacity : 64;
        sf->nodes = (SetFinderNode*)realloc(sf->nodes, sf->capacity * sizeof(SetFinderNode));
        IF_THEN_ABORT(!sf->nodes, "SetFinder: out of memory for %u nodes", sf->capacity);
    }
    sf->nodes[sf->len] = (SetFinderNode){.c = -1, .A = 0, .B = 0, .index = index, .constants = constants};
    return sf->len++;
}

SetFinder* SetFinder_new()
{
    SetFinder* sf = (SetFinder*)aml_calloc(1, sizeof(SetFinder));
    new_node(sf, -1, NULL);  // empty root leaf
    return sf;
}

void SetFinder_delete(SetFinder* sf, generalSegmentManager* gsm)
{
    for (uint32_t k = 0; k < sf->len; ++k) generalSegmentManager_returnSegment(gsm, &sf->nodes[k].constants);
    free(sf->nodes);
    free(sf);
}

// Smallest constant of a - b, or -1 when a is a subset of b
static int64_t first_of_difference(segmentHead* a, segmentHead* b, generalSegmentManager* gsm)
{
    segmentHead* dif = NULL;
    segment_subtract_to(&dif, a, b, gsm);
    int64_t ret = -1;
    if (dif) {
        segmentReader reader;
        segmentReader_set(&reader, dif);
        if (segmentReader_nextItem(&reader)) ret = segmentReader_currentItem(&reader);
        generalSegmentManager_returnSegment(gsm, &dif);
    }
    return ret;
}

// Return the index of the stored term with the same constants (found = true), or
// store the term with index new_index and return new_index (found = false).
// `constants` is only read: the tree keeps its own copy.
int64_t SetFinder_find(
    SetFinder* sf, segmentHead* constants, int64_t new_index, bool* found, generalSegmentManager* gsm)
{
    IF_THEN_ABORT(new_index < 0, "SetFinder_find: new_index must not be negative (got %ld)", (long)new_index);

    uint32_t k = 0;
    while (sf->nodes[k].c >= 0) {
        k = segment_containsItem(constants, (int)sf->nodes[k].c) ? sf->nodes[k].A : sf->nodes[k].B;
    }

    if (sf->nodes[k].index < 0) {  // empty leaf: only the root before the first term
        segment_clone_to(&sf->nodes[k].constants, constants, gsm);
        sf->nodes[k].index = new_index;
        *found = false;
        return new_index;
    }

    // As in Python: first the constants of the stored term missing in the new one
    // (the stored term goes to A), then the other way (the new term goes to A)
    bool new_has_c = false;
    int64_t c = first_of_difference(sf->nodes[k].constants, constants, gsm);
    if (c < 0) {
        c = first_of_difference(constants, sf->nodes[k].constants, gsm);
        new_has_c = true;
    }
    if (c < 0) {
        *found = true;
        return sf->nodes[k].index;
    }

    segmentHead* copy = NULL;
    segment_clone_to(&copy, constants, gsm);
    uint32_t old_leaf = new_node(sf, sf->nodes[k].index, sf->nodes[k].constants);  // may move sf->nodes
    uint32_t new_leaf = new_node(sf, new_index, copy);
    SetFinderNode* node = &sf->nodes[k];
    node->c = c;
    node->A = new_has_c ? new_leaf : old_leaf;
    node->B = new_has_c ? old_leaf : new_leaf;
    node->index = -1;
    node->constants = NULL;
    *found = false;
    return new_index;
}
