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

#include "cbar.h"

void segment_add(segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm);

void segment_add_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm);

void segment_intersect(segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm);

void segment_intersect_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm);

void segment_subtract(segmentHead** destination, segmentHead* subtract, generalSegmentManager* gsm);

void segment_subtract_to(
    segmentHead** destination, segmentHead* segmentA, segmentHead* segmentB, generalSegmentManager* gsm);

void segment_addItem(segmentHead** segment, int item, generalSegmentManager* gsm);

void segment_removeItem(segmentHead** segment, int item, generalSegmentManager* gsm);

void segment_clone_to(segmentHead** destination, segmentHead* segment, generalSegmentManager* gsm);
