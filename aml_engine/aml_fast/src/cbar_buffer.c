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

#include <stdint.h>
#include <string.h>

// NOTE: It only works with compressed bitarrays

int64_t segment_getAllSegmentsBufferLength(segmentHead** segments, int segments_len)
{
    /* get length of buffer based on cbars' size */
    int64_t total_length = 0;
    for (int bar = 0; bar < segments_len; ++bar) {
        total_length += segment_size(segments[bar]);
    }
    return (int64_t)sizeof(segments_len) + (int64_t)segments_len * sizeof(osUnsignedLong) + total_length;
}

void segment_getAllSegmentsBuffer(
    char* buffer, segmentHead** segments, int segments_len)
{
    char* ptr = buffer;

    /* Record segments length */
    memcpy(ptr, &segments_len, sizeof(segments_len));
    ptr += sizeof(segments_len);

    for (int bar = 0; bar < segments_len; ++bar) {
        osUnsignedLong size = segment_size(segments[bar]);
        /* Record length */
        memcpy(ptr, &size, sizeof(size));
        ptr += sizeof(size);
        /* Record cbar */
        memcpy(ptr, segments[bar], size);
        ptr += size;
    }
}


void segment_buildFromBuffer(
    char* buffer, segmentHead** segments[], generalSegmentManager* gsm)
{
    char* ptr = buffer;

    /* Read atomization length */
    int atomization_len;
    memcpy(&atomization_len, ptr, sizeof(atomization_len));
    ptr += sizeof(atomization_len);

    for (int bar = 0; bar < atomization_len; ++bar) {
        osUnsignedLong size;
        /* Read length */
        memcpy(&size, ptr, sizeof(size));
        ptr += sizeof(size);

        /* Return input cbar */
        generalSegmentManager_returnSegment(gsm, segments[bar]);

        if (!size) continue;

        /* Rebuild cbar */
        *segments[bar] = generalSegmentManager_getSegment(gsm, size);
        memcpy(*segments[bar], ptr, size);
        ptr += size;
    }
}
