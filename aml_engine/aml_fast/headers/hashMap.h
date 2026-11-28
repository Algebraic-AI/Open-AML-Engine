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
#include <stdint.h>

#include "cbar.h"

#define hashMap_baseSize 64
#define noValue null

typedef struct hashMap {
    unsigned long nodeBitMap;
    pointer values[hashMap_baseSize];
    unboundedAllocator* allocator;
    int itemsOnThis;
    boolean ownAllocator;
    unsigned int seed;
    char* (*getKey)(pointer);
    int readCounter;
} hashMap;

// hashMap
void hashMap_delete(hashMap** self);
hashMap* hashMap_new(unboundedAllocator* theAllocator, unsigned int seed, char* (*getKey)(pointer));
void hashMap_startIteration(hashMap* self);
pointer hashMap_next(hashMap* self);
int hashMap_count(hashMap* self);
boolean hashMap_remove(hashMap* self, char* key);
pointer hashMap_get(hashMap* self, char* key);
void hashMap_map(hashMap* self, char* key, pointer value);

// Masked functions use cbars as keys;
char* segment_to_str(segmentHead* segment);
pointer hashMap_get_masked(hashMap* self, char* key);
void hashMap_map_masked(hashMap* self, char* key, pointer value);

// Functions that use uint32_t as keys.
pointer hashMapU32_get(hashMap* self, uint32_t key);
void hashMapU32_map(hashMap* self, uint32_t key, pointer value);
boolean hashMapU32_remove(hashMap* self, uint32_t key);

// Functions that use int64_t as keys.
pointer hashMapI64_get(hashMap* self, int64_t key);
void hashMapI64_map(hashMap* self, int64_t key, pointer value);
boolean hashMapI64_remove(hashMap* self, int64_t key);

// Functions that use double as keys.
pointer hashMapDouble_get(hashMap* self, double key);
void hashMapDouble_map(hashMap* self, double key, pointer value);
boolean hashMapDouble_remove(hashMap* self, double key);
