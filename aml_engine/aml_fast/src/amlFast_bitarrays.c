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

#include <stdio.h>

#include "cbar.h"


void bitarray_delete(
    segmentHead** segment, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, segment);
}

int bitarray_howManyAreOut(generalSegmentManager* gsm)
{
    return generalSegmentManager_countSegmentsOut(gsm);
}

void bitarray_clone(
    segmentHead** new_segment, segmentHead* segment, generalSegmentManager* gsm)
{
    generalSegmentManager_returnSegment(gsm, new_segment);

    segmentWriter writer;
    segmentWriter_set(&writer, new_segment, gsm);
    segmentWriter_cloneFrom(&writer, segment);
}

int bitarray_length(segmentHead* segment)
{
    return segment_countItems(segment);
}

int bitarray_length_upto2(segmentHead* segment)
{
    return segment_countItems_upto2(segment);
}

int bitarray_compare(segmentHead* segmentA, segmentHead* segmentB)
{
    return segment_compareSegments(segmentA, segmentB) ? false : true;
}

int bitarray_contains(segmentHead* segment, int item)
{
    return segment_containsItem(segment, item);
}

int bitarray_isdisjoint(segmentHead* segmentA, segmentHead* segmentB)
{
    return segment_isDisjoint(segmentA, segmentB);
}

int bitarray_issubset(segmentHead* segment, segmentHead* container)
{
    return segment_inSegment(segment, container);
}

osUnsignedLong bitarray_getsize(segmentHead* segment)
{
    return segment_size(segment);
}

void bitarray_unpack(int ret[], segmentHead* segment)
{
    segmentReader reader;
    segmentReader_set(&reader, segment);
    int idx = 0;
    while (segmentReader_nextItem(&reader)) {
        ret[idx++] = segmentReader_currentItem(&reader);
    }
}

void bitarray_addItem(
    segmentHead** segment, int item,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segment, gsm);
    segmentWriter_addItem(&writer, item);
}

void bitarray_addItems(
    segmentHead** segment, int items[], int items_len,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    int __attribute__((unused)) iH = -1;
    int __attribute__((unused)) unit = -1;
    segmentWriter_set(&writer, segment, gsm);
    for (int idx = 0; idx < items_len; ++idx) {
        segmentWriter_addItemRepeatedExclusiveUse(
            &writer, items[idx], &iH, &unit);
    }
}

void bitarray_removeItem(
    segmentHead** segment, int item,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segment, gsm);
    segmentWriter_removeItem(&writer, item);
}

void bitarray_add(
    segmentHead** segmentA, segmentHead* segmentB,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segmentA, gsm);
    segmentWriter_addSegmentNoReturn(&writer, segmentB);
}

void bitarray_intersect(
    segmentHead** segmentA, segmentHead* segmentB,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segmentA, gsm);
    segmentWriter_intersectSegmentNoReturn(&writer, segmentB);
}

void bitarray_subtract(
    segmentHead** segmentA, segmentHead* segmentB,
    generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segmentA, gsm);
    segmentWriter_subtractSegmentNoReturn(&writer, segmentB);
}
