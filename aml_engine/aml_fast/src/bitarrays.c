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

#include "cbar.h"

void segment_add(segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_addSegmentNoReturn(&writer, segment);
}

void segment_add_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_cloneFrom(&writer, segmentA);
    segmentWriter_addSegmentNoReturn(&writer, segmentB);
}

void segment_intersect(
    segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_intersectSegmentNoReturn(&writer, segment);
}

void segment_intersect_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_cloneFrom(&writer, segmentA);
    segmentWriter_intersectSegmentNoReturn(&writer, segmentB);
}

void segment_subtract(
    segmentHead** destination, segmentHead* subtract, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_subtractSegmentNoReturn(&writer, subtract);
}

void segment_subtract_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_cloneFrom(&writer, segmentA);
    segmentWriter_subtractSegmentNoReturn(&writer, segmentB);
}

void segment_addItem(segmentHead** segment, int item, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segment, gsm);
    segmentWriter_addItem(&writer, item);
}

void segment_removeItem(segmentHead** segment, int item, generalSegmentManager* gsm)
{
    segmentWriter writer;
    segmentWriter_set(&writer, segment, gsm);
    segmentWriter_removeItem(&writer, item);
}

void segment_clone_to(segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm)
{
    // An empty segment is NULL. The writer skips NULL sources, so empty the destination here
    if (segment == NULL) {
        generalSegmentManager_returnSegment(gsm, destination);
        return;
    }
    segmentWriter writer;
    segmentWriter_set(&writer, destination, gsm);
    segmentWriter_cloneFrom(&writer, segment);
}

