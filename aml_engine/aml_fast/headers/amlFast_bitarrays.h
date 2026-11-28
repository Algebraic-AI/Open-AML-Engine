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


void bitarray_delete(void** segment, void* gsm);

int bitarray_howManyAreOut(void* gsm);

void bitarray_clone(
    void** new_segment, void* segment, void* gsm);

int bitarray_length(void* segment);

int bitarray_length_upto2(void* segment);

int bitarray_compare(void* segmentA, void* segmentB);

int bitarray_contains(void* segment, int item);

int bitarray_isdisjoint(void* segmentA, void* segmentB);

int bitarray_issubset(void* segment, void* container);

unsigned long long bitarray_getsize(void* segment);

void bitarray_unpack(int ret[], void* segment);

void bitarray_addItem(void** segment, int item, void* gsm);

void bitarray_addItems(
    void** segment, int items[], int items_len, void* gsm);

void bitarray_removeItem(
    void** segment, int item, void* gsm);

void bitarray_add(
    void** segmentA, void* segmentB, void* gsm);

void bitarray_intersect(
    void** segmentA, void* segmentB, void* gsm);

void bitarray_subtract(
    void** segmentA, void* segmentB, void* gsm);
