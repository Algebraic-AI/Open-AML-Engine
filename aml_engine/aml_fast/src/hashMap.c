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

#include "hashMap.h"

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "cbar.h"

void hashMap_finalize(hashMap* self)
{
    if (self->nodeBitMap != 0) {
        int k;
        for (k = 0; k < hashMap_baseSize; ++k) {
            if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
                if (self->values[k] != noValue) {
                    hashMap_finalize(((hashMap*)self->values[k]));
                    unboundedAllocator_returnMemory(self->allocator, &self->values[k]);
                    self->values[k] = noValue;
                }
            }
        }
        self->nodeBitMap = 0;
    }
    if ((self->allocator != null) && (self->ownAllocator)) {
        unboundedAllocator_delete(&self->allocator);
    }
}

boolean hashMap_initialize(hashMap* self, unboundedAllocator* theAllocator, unsigned int seed, char* (*getKey)(pointer))
{
    boolean ok = false;
    self->seed = seed;
    self->itemsOnThis = 0;
    self->nodeBitMap = 0;
    if (theAllocator == null) {
        self->ownAllocator = true;
        self->allocator = unboundedAllocator_new(hashMap_baseSize, sizeof(hashMap), true /*?*/);
        if (self->allocator == null) {
            d("out of memory");
            abort();
            goto done;
        }
    } else {
        self->ownAllocator = false;
        self->allocator = theAllocator;
    }
    self->getKey = getKey;
    self->readCounter = 0;
    {
        int k;
        for (k = 0; k < hashMap_baseSize; ++k) {
            self->values[k] = noValue;
        }
    }

    ok = true;
done:
    return ok;
}

void hashMap_delete(hashMap** self)
{
    hashMap_finalize(*self);
    free(*self);
    *self = null;
}

hashMap* hashMap_new(unboundedAllocator* theAllocator, unsigned int seed, char* (*getKey)(pointer))
{
    hashMap* self = null;
    self = (hashMap*)malloc(sizeof(hashMap));
    if (self != null) {
        if (!hashMap_initialize(self, theAllocator, seed, getKey)) {
            hashMap_finalize(self);
            d("init error.");
        }
    } else {
        d("malloc returned null.");
    }
    return self;
}

long long hashMap_memoryUsed(hashMap* self)
{
    int k;
    long long memory = 0;
    for (k = 0; k < hashMap_baseSize; ++k) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
            memory += sizeof(hashMap) + hashMap_memoryUsed((hashMap*)self->values[k]);
        }
    }
    return memory;
}

void hashMap_startIteration(hashMap* self)
{
    int k;
    for (k = 0; k < hashMap_baseSize; ++k) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
            hashMap_startIteration((hashMap*)self->values[k]);
        }
    }
    self->readCounter = 0;
}

pointer hashMap_next(hashMap* self)
{
    int k;
    pointer retVal;
    for (k = self->readCounter; k < hashMap_baseSize; ++k) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
            retVal = hashMap_next((hashMap*)self->values[k]);
            if (retVal != noValue) {
                return retVal;
            }
            self->readCounter = k + 1;
        } else {
            retVal = self->values[k];
            self->readCounter = k + 1;
            if (retVal != noValue) {
                return retVal;
            }
        }
    }
    return noValue;
}

int hashMap_count(hashMap* self)
{
    int k;
    int count = self->itemsOnThis;
    if (self->nodeBitMap != 0) {
        for (k = 0; k < hashMap_baseSize; ++k) {
            if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
                count += hashMap_count((hashMap*)self->values[k]);
            }
        }
    }
    return count;
}

int hashMap_countNodes(hashMap* self)
{
    int k;
    int count = 1;
    if (self->nodeBitMap != 0) {
        for (k = 0; k < hashMap_baseSize; ++k) {
            if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
                count += hashMap_countNodes((hashMap*)self->values[k]);
            }
        }
    }
    return count;
}

int hashMap_countLeaves(hashMap* self)
{
    int k;
    int count = (self->nodeBitMap == 0) ? 1 : 0;
    if (self->nodeBitMap != 0) {
        for (k = 0; k < hashMap_baseSize; ++k) {
            if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << k))) {
                count += hashMap_countLeaves((hashMap*)self->values[k]);
            }
        }
    }
    return count;
}

unsigned int hashMap_getHash(hashMap* self, char* key, unsigned int keyLength)
{
    unsigned int hash = 0;
    unsigned int i;
    // http://en.wikipedia.org/wiki/Jenkins_hash_function
    for (i = 0; i < keyLength; ++i) {
        hash += key[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    hash += (hash << 3), hash ^= (hash >> 11), hash += (hash << 15);
    return hash % hashMap_baseSize;
}

boolean hashMap_remove(hashMap* self, char* key)
{ /* true if something is removed */
    unsigned int hash = hashMap_getHash(self, key, strlen(key));
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMap_remove((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (strcmp(getKey(value), key) != 0) {
                return false;
            }
        }
        self->values[hash] = noValue;
        --self->itemsOnThis;
        return true;
    }
    return false;
}

pointer hashMap_get(hashMap* self, char* key)
{
    unsigned int hash = hashMap_getHash(self, key, strlen(key));
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMap_get((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (strcmp(getKey(value), key) != 0) {
                return noValue;
            }
        }
    }
    return value;
}

void hashMap_map(hashMap* self, char* key, pointer value)
{
    unsigned int hash = hashMap_getHash(self, key, strlen(key));

    {
        char* (*getKey)(pointer) = self->getKey;
        if (strcmp(getKey(value), key) != 0) {
            d("value key pair invalid %s != %s \n", key, getKey(value));
            abort();
        }
    }

    pointer currentValue = self->values[hash];
    if (currentValue == value) {
        return;
    }
    if (currentValue == noValue) {
        self->values[hash] = value;
        ++self->itemsOnThis;
    } else {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            hashMap_map((hashMap*)currentValue, key, value);
            return;
        } else {
            hashMap* newHashMap;
            char* (*getKey)(pointer) = self->getKey;
            char* currentKey = getKey(currentValue);
            if (strcmp(currentKey, key) == 0) {
                d("repeated key with different value pairs");
                abort();
                return;
            }

            newHashMap = (hashMap*)unboundedAllocator_getMemory(self->allocator);
            hashMap_initialize(newHashMap, self->allocator, (int)1 + self->seed, self->getKey);

            hashMap_map((hashMap*)newHashMap, key, value);
            hashMap_map((hashMap*)newHashMap, currentKey, currentValue);

            self->nodeBitMap |= (((unsigned long)1) << hash);
            self->values[hash] = (pointer)newHashMap;
            --self->itemsOnThis;
        }
    }
}

// ------------------
// Masked functions use cbars as keys.
// - Information about size is ignored (it can differ for cbars representing the same data)

char* segment_to_str(segmentHead* segment) { return (char*)segment; }

int memcmp_masked(void* s1, void* s2, size_t n)
{
    int r = memcmp(s1, s2, cbarHeaderCbarMaxLength_Offset);
    if (r != 0) return r;
    return memcmp(
        (char*)s1 + cbarHeaderLastByteOffset_Offset,  //
        (char*)s2 + cbarHeaderLastByteOffset_Offset,  //
        n - cbarHeaderLastByteOffset_Offset);
}

unsigned int hashMap_getHash_masked(hashMap* self, char* key, unsigned int keyLength)
{
    unsigned int hash = 0;
    unsigned int i;
    // http://en.wikipedia.org/wiki/Jenkins_hash_function
    for (i = 0; i < cbarHeaderCbarMaxLength_Offset; ++i) {
        hash += key[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    /* Skip cbarHeaderCbarMaxLength bytes. They can be different between equal cbars. */
    for (i = cbarHeaderLastByteOffset_Offset; i < keyLength; ++i) {
        hash += key[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    hash += (hash << 3), hash ^= (hash >> 11), hash += (hash << 15);
    return hash % hashMap_baseSize;
}

pointer hashMap_get_masked(hashMap* self, char* key)
{
    unsigned int hash = hashMap_getHash_masked(self, key, *(cbarHeaderCbarLength*)key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMap_get_masked((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (memcmp_masked(getKey(value), key, *(cbarHeaderCbarLength*)key) != 0) {
                return noValue;
            }
        }
    }
    return value;
}

void hashMap_map_masked(hashMap* self, char* key, pointer value)
{
    unsigned int hash = hashMap_getHash_masked(self, key, *(cbarHeaderCbarLength*)key);

    { /* ----------------------------------------------- */
        char* (*getKey)(pointer) = self->getKey;
        if (memcmp_masked(getKey(value), key, *(cbarHeaderCbarLength*)key) != 0) {
            d("value key pair invalid %s != %s \n", key, getKey(value));
            abort();
        }
    }

    pointer currentValue = self->values[hash];
    if (currentValue == value) {
        return;
    }
    if (currentValue == noValue) {
        self->values[hash] = value;
        ++self->itemsOnThis;
    } else {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            hashMap_map_masked((hashMap*)currentValue, key, value);
            return;
        } else {
            hashMap* newHashMap;
            char* (*getKey)(pointer) = self->getKey;
            char* currentKey = getKey(currentValue);
            if (memcmp_masked(currentKey, key, *(cbarHeaderCbarLength*)key) == 0) {
                d("repeated key with different value pairs");
                abort();
                return;
            }

            newHashMap = (hashMap*)unboundedAllocator_getMemory(self->allocator);
            hashMap_initialize(newHashMap, self->allocator, (int)1 + self->seed, self->getKey);
            hashMap_map_masked((hashMap*)newHashMap, key, value);
            hashMap_map_masked((hashMap*)newHashMap, currentKey, currentValue);

            self->nodeBitMap |= (((unsigned long)1) << hash);
            self->values[hash] = (pointer)newHashMap;
            --self->itemsOnThis;
        }
    }
}

// ------------------
// Functions that use uint32_t as keys.
// - Information about size is ignored (it can differ for cbars representing the same data)

unsigned int hashMapU32_getHash(hashMap* self, uint32_t key)
{
    unsigned int hash = 0;
    unsigned int i;
    // http://en.wikipedia.org/wiki/Jenkins_hash_function
    for (i = 0; i < sizeof(uint32_t); ++i) {
        hash += ((uint8_t*)&key)[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    hash += (hash << 3), hash ^= (hash >> 11), hash += (hash << 15);
    return hash % hashMap_baseSize;
}

pointer hashMapU32_get(hashMap* self, uint32_t key)
{
    unsigned int hash = hashMapU32_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapU32_get((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;  // hashMap struct has a char* instead of void*
            if (*(uint32_t*)getKey(value) != key) {
                return noValue;
            }
        }
    }
    return value;
}

void hashMapU32_map(hashMap* self, uint32_t key, pointer value)
{
    unsigned int hash = hashMapU32_getHash(self, key);

    char* (*getKey)(pointer) = self->getKey;
    if (*(uint32_t*)getKey(value) != key) {
        d("value key pair invalid %u != %u \n", key, *(uint32_t*)getKey(value));
        abort();
    }

    pointer currentValue = self->values[hash];
    if (currentValue == value) {
        return;
    }
    if (currentValue == noValue) {
        self->values[hash] = value;
        ++self->itemsOnThis;
    } else {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            hashMapU32_map((hashMap*)currentValue, key, value);
            return;
        } else {
            hashMap* newHashMap;
            uint32_t currentKey = *(uint32_t*)getKey(currentValue);
            if (currentKey == key) {
                d("repeated key with different value pairs");
                abort();
                return;
            }

            newHashMap = (hashMap*)unboundedAllocator_getMemory(self->allocator);
            hashMap_initialize(newHashMap, self->allocator, (int)1 + self->seed, self->getKey);
            hashMapU32_map((hashMap*)newHashMap, key, value);
            hashMapU32_map((hashMap*)newHashMap, currentKey, currentValue);

            self->nodeBitMap |= (((unsigned long)1) << hash);
            self->values[hash] = (pointer)newHashMap;
            --self->itemsOnThis;
        }
    }
}

boolean hashMapU32_remove(hashMap* self, uint32_t key)
{ /* true if something is removed */
    unsigned int hash = hashMapU32_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapU32_remove((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (*(uint32_t*)getKey(value) != key) {
                return false;
            }
        }
        self->values[hash] = noValue;
        --self->itemsOnThis;
        return true;
    }
    return false;
}

// ------------------
// Functions that use int64_t as keys.
// - Information about size is ignored (it can differ for cbars representing the same data)

unsigned int hashMapI64_getHash(hashMap* self, int64_t key)
{
    unsigned int hash = 0;
    unsigned int i;
    // http://en.wikipedia.org/wiki/Jenkins_hash_function
    for (i = 0; i < sizeof(int64_t); ++i) {
        hash += ((uint8_t*)&key)[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    hash += (hash << 3), hash ^= (hash >> 11), hash += (hash << 15);
    return hash % hashMap_baseSize;
}

pointer hashMapI64_get(hashMap* self, int64_t key)
{
    unsigned int hash = hashMapI64_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapI64_get((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;  // hashMap struct has a char* instead of void*
            if (*(int64_t*)getKey(value) != key) {
                return noValue;
            }
        }
    }
    return value;
}

void hashMapI64_map(hashMap* self, int64_t key, pointer value)
{
    unsigned int hash = hashMapI64_getHash(self, key);

    char* (*getKey)(pointer) = self->getKey;
    if (*(int64_t*)getKey(value) != key) {
        d("value key pair invalid %ld != %ld \n", key, *(int64_t*)getKey(value));
        abort();
    }

    pointer currentValue = self->values[hash];
    if (currentValue == value) {
        return;
    }
    if (currentValue == noValue) {
        self->values[hash] = value;
        ++self->itemsOnThis;
    } else {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            hashMapI64_map((hashMap*)currentValue, key, value);
            return;
        } else {
            hashMap* newHashMap;
            int64_t currentKey = *(int64_t*)getKey(currentValue);
            if (currentKey == key) {
                d("repeated key with different value pairs");
                abort();
                return;
            }

            newHashMap = (hashMap*)unboundedAllocator_getMemory(self->allocator);
            hashMap_initialize(newHashMap, self->allocator, (int)1 + self->seed, self->getKey);
            hashMapI64_map((hashMap*)newHashMap, key, value);
            hashMapI64_map((hashMap*)newHashMap, currentKey, currentValue);

            self->nodeBitMap |= (((unsigned long)1) << hash);
            self->values[hash] = (pointer)newHashMap;
            --self->itemsOnThis;
        }
    }
}

boolean hashMapI64_remove(hashMap* self, int64_t key)
{ /* true if something is removed */
    unsigned int hash = hashMapI64_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapI64_remove((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (*(int64_t*)getKey(value) != key) {
                return false;
            }
        }
        self->values[hash] = noValue;
        --self->itemsOnThis;
        return true;
    }
    return false;
}

// ------------------
// Functions that use double as keys.
// - Information about size is ignored (it can differ for cbars representing the same data)

unsigned int hashMapDouble_getHash(hashMap* self, double key)
{
    if (isnan(key)) {
        d("NaN is not a valid chain value");
        abort();
    }
    // -0.0 == 0.0 but their bytes differ: hash both as 0.0, as Python does
    if (key == 0.0) key = 0.0;

    unsigned int hash = 0;
    unsigned int i;
    // http://en.wikipedia.org/wiki/Jenkins_hash_function
    for (i = 0; i < sizeof(double); ++i) {
        hash += ((uint8_t*)&key)[i], hash += (hash << 10) + self->seed, hash ^= (hash >> 6);
    }
    hash += (hash << 3), hash ^= (hash >> 11), hash += (hash << 15);
    return hash % hashMap_baseSize;
}

pointer hashMapDouble_get(hashMap* self, double key)
{
    unsigned int hash = hashMapDouble_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapDouble_get((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;  // hashMap struct has a char* instead of void*
            if (*(double*)getKey(value) != key) {
                return noValue;
            }
        }
    }
    return value;
}

void hashMapDouble_map(hashMap* self, double key, pointer value)
{
    unsigned int hash = hashMapDouble_getHash(self, key);

    char* (*getKey)(pointer) = self->getKey;
    if (*(double*)getKey(value) != key) {
        d("value key pair invalid %f != %f \n", key, *(double*)getKey(value));
        abort();
    }

    pointer currentValue = self->values[hash];
    if (currentValue == value) {
        return;
    }
    if (currentValue == noValue) {
        self->values[hash] = value;
        ++self->itemsOnThis;
    } else {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            hashMapDouble_map((hashMap*)currentValue, key, value);
            return;
        } else {
            hashMap* newHashMap;
            double currentKey = *(double*)getKey(currentValue);
            if (currentKey == key) {
                d("repeated key with different value pairs");
                abort();
                return;
            }

            newHashMap = (hashMap*)unboundedAllocator_getMemory(self->allocator);
            hashMap_initialize(newHashMap, self->allocator, (int)1 + self->seed, self->getKey);
            hashMapDouble_map((hashMap*)newHashMap, key, value);
            hashMapDouble_map((hashMap*)newHashMap, currentKey, currentValue);

            self->nodeBitMap |= (((unsigned long)1) << hash);
            self->values[hash] = (pointer)newHashMap;
            --self->itemsOnThis;
        }
    }
}

boolean hashMapDouble_remove(hashMap* self, double key)
{ /* true if something is removed */
    unsigned int hash = hashMapDouble_getHash(self, key);
    pointer value = self->values[hash];
    if (value != noValue) {
        if (self->nodeBitMap == (self->nodeBitMap | (((unsigned long)1) << hash))) {
            return hashMapDouble_remove((hashMap*)value, key);
        } else {
            char* (*getKey)(pointer) = self->getKey;
            if (*(double*)getKey(value) != key) {
                return false;
            }
        }
        self->values[hash] = noValue;
        --self->itemsOnThis;
        return true;
    }
    return false;
}
