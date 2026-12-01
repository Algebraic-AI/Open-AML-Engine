# ----------------------------------------------------------------------------
#
#        A L G E B R A I C   A I
#
# Copyright (C) 2026 Algebraic AI
# SPDX-License-Identifier: GPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ----------------------------------------------------------------------------

from .amlCompiledLibrary import ffi
from .amlCompiledLibrary import lib as caml
from .amlFastBitarrays import bitarray
import functools
import random
import time

from .. import amlset
from .. import USE_CHAINS
from .. import USE_BITARRAYS
from .. import USE_TRACEHELPER
from .. import USE_FAST_UCSEGMENT
from .. import USE_FAST_LCSEGMENT
from ..io import logDebug, logInfo
from .. import config


def runCompiled(fast=True, name=None):
    """Run the C version of the decorated function when config.compiledFunc.<name>
    is True. name defaults to the function's name.
    """
    def outer(func):
        key = name or func.__name__

        @functools.wraps(func)
        def inner(*args, **kwargs):
            if fast and getattr(config.compiledFunc, key):
                return __func_dict[key](*args, **kwargs)
            else:
                return func(*args, **kwargs)

        return inner

    return outer


# Helper functions


def flatten_and_split(l):
    chain = []
    value = []
    constant = []
    for e in l:
        for r in e:
            chain.append(r[0])
            value.append(r[1])
            constant.append(r[2])
    return (chain, value, constant)


def get_space_elements(space):
    if not USE_CHAINS:
        if not USE_BITARRAYS:
            sp_cset_constants = [bitarray(wt.term) for wt in space.elements]
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]
        elif USE_BITARRAYS:
            sp_cset_constants = []
            sp_cset_constants_ptr = [wt.term._segment_handle[0] for wt in space.elements]  # fmt:skip
        sp_cset_chains_len = [0 for wt in space.elements]
        sp_cset_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            sp_cset_constants = [bitarray(wt.term.constants) for wt in space.elements]
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]
        elif USE_BITARRAYS:
            sp_cset_constants = [wt.term.constants for wt in space.elements]  # fmt:skip
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]  # fmt:skip
        sp_cset_chains_len = [len(wt.term.chains) for wt in space.elements]
        sp_cset_chains = [wt.term.chains for wt in space.elements]
    (
        sp_cset_chains_chain,
        sp_cset_chains_value,
        sp_cset_chains_constant,
    ) = flatten_and_split(sp_cset_chains)

    return (
        sp_cset_constants,
        sp_cset_constants_ptr,
        sp_cset_chains_len,
        sp_cset_chains_chain,
        sp_cset_chains_value,
        sp_cset_chains_constant,
    )


def get_tracer_indicators(tracer):
    if not USE_CHAINS:
        if not USE_BITARRAYS:
            tr_ind_constants = [bitarray(ind) for ind in tracer.indicators]
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]
        elif USE_BITARRAYS:
            tr_ind_constants = []
            tr_ind_constants_ptr = [ind._segment_handle for ind in tracer.indicators]
        tr_ind_chains_len = [0 for ind in tracer.indicators]
        tr_ind_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            tr_ind_constants = [bitarray(ind.constants) for ind in tracer.indicators]
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]
        elif USE_BITARRAYS:
            tr_ind_constants = [ind.constants for ind in tracer.indicators]  # fmt:skip
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]  # fmt:skip
        tr_ind_chains_len = [len(ind.chains) for ind in tracer.indicators]
        tr_ind_chains = [ind.chains for ind in tracer.indicators]
    (
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    ) = flatten_and_split(tr_ind_chains)

    return (
        tr_ind_constants,
        tr_ind_constants_ptr,
        tr_ind_chains_len,
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    )


def get_tracer_atomIndicators(tracer):
    if not USE_CHAINS:
        if not USE_BITARRAYS:
            tr_atind_constants = [bitarray(atind.ucs) for atind in tracer.atomIndicators]  # fmt:skip
            tr_atind_constants_ptr = [b._segment_handle[0] for b in tr_atind_constants]
        elif USE_BITARRAYS:
            tr_atind_constants = []
            tr_atind_constants_ptr = [atind.ucs._segment_handle[0] for atind in tracer.atomIndicators]  # fmt:skip
        tr_atind_chains_len = [0 for atind in tracer.atomIndicators]
        tr_atind_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            tr_atind_constants = [bitarray(atind.ucs.isolatedConstants) for atind in tracer.atomIndicators ]  # fmt:skip
            tr_atind_constants_ptr = [b._segment_handle[0] for b in tr_atind_constants]
        elif USE_BITARRAYS:
            tr_atind_constants = []
            tr_atind_constants_ptr = [atind.ucs.isolatedConstants._segment_handle[0] for atind in tracer.atomIndicators]  # fmt:skip
        tr_atind_chains_len = [len(atind.ucs.chains) for atind in tracer.atomIndicators]  # fmt:skip
        tr_atind_chains = [atind.ucs.chains for atind in tracer.atomIndicators]
    (
        tr_atind_chains_chain,
        tr_atind_chains_value,
        tr_atind_chains_constant,
    ) = flatten_and_split(tr_atind_chains)

    return (
        tr_atind_constants,
        tr_atind_constants_ptr,
        tr_atind_chains_len,
        tr_atind_chains_chain,
        tr_atind_chains_value,
        tr_atind_chains_constant,
    )


def get_atomization_ucs(atomization):
    if not USE_CHAINS:
        if not USE_BITARRAYS:
            atomization_at_ucs_constants = [bitarray(at.ucs) for at in atomization]
            atomization_at_ucs_constants_ptr = [b._segment_handle[0] for b in atomization_at_ucs_constants]  # fmt:skip
        elif USE_BITARRAYS:
            atomization_at_ucs_constants = []
            atomization_at_ucs_constants_ptr = [at.ucs._segment_handle[0] for at in atomization]  # fmt:skip
        atomization_at_ucs_chains_len = [0 for at in atomization]
        atomization_at_ucs_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            atomization_at_ucs_constants = [bitarray(at.ucs.isolatedConstants) for at in atomization]  # fmt:skip
            atomization_at_ucs_constants_ptr = [b._segment_handle[0] for b in atomization_at_ucs_constants]  # fmt:skip
        elif USE_BITARRAYS:
            atomization_at_ucs_constants = []
            atomization_at_ucs_constants_ptr = [at.ucs.isolatedConstants._segment_handle[0] for at in atomization]  # fmt:skip
        atomization_at_ucs_chains_len = [len(at.ucs.chains) for at in atomization]
        atomization_at_ucs_chains = [at.ucs.chains for at in atomization]
    (
        atomization_at_ucs_chains_chain,
        atomization_at_ucs_chains_value,
        atomization_at_ucs_chains_constant,
    ) = flatten_and_split(atomization_at_ucs_chains)

    return (
        atomization_at_ucs_constants,
        atomization_at_ucs_constants_ptr,
        atomization_at_ucs_chains_len,
        atomization_at_ucs_chains_chain,
        atomization_at_ucs_chains_value,
        atomization_at_ucs_chains_constant,
    )


def get_duples_use_fast_lcsegment(pduples):
    rels_L_lcs_constants = [duple.L.constants for duple in pduples]  # fmt:skip
    rels_L_lcs_constants_ptr = [b._segment_handle[0] for b in rels_L_lcs_constants]  # fmt:skip
    rels_R_lcs_constants = [duple.R.constants for duple in pduples]  # fmt:skip
    rels_R_lcs_constants_ptr = [b._segment_handle[0] for b in rels_R_lcs_constants]  # fmt:skip

    rels_L_lcs_ptr = [duple.L._pointer for duple in pduples]
    rels_L_lcs_chains_len = ffi.new("uint32_t[]", len(pduples))
    rels_L_lcs_chains = None
    rels_L_lcs_chains_flat_len = ffi.new("uint32_t[]", 1)
    caml.LCSegment_getChains_flat_len(
        rels_L_lcs_chains_len,
        rels_L_lcs_chains_flat_len,
        rels_L_lcs_ptr,
        len(pduples),
    )
    rels_L_lcs_chains_chain = ffi.new("uint32_t[]", rels_L_lcs_chains_flat_len[0])
    rels_L_lcs_chains_value = ffi.new("double[]", rels_L_lcs_chains_flat_len[0])
    rels_L_lcs_chains_constant = ffi.new("int64_t[]", rels_L_lcs_chains_flat_len[0])
    caml.LCSegment_getChains_flat(
        rels_L_lcs_ptr,
        len(rels_L_lcs_ptr),
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
    )

    rels_R_lcs_ptr = [duple.R._pointer for duple in pduples]
    rels_R_lcs_chains_len = ffi.new("uint32_t[]", len(pduples))
    rels_R_lcs_chains = None
    rels_R_lcs_chains_flat_len = ffi.new("uint32_t[]", 1)
    caml.LCSegment_getChains_flat_len(
        rels_R_lcs_chains_len,
        rels_R_lcs_chains_flat_len,
        rels_R_lcs_ptr,
        len(pduples),
    )
    rels_R_lcs_chains_chain = ffi.new("uint32_t[]", rels_R_lcs_chains_flat_len[0])
    rels_R_lcs_chains_value = ffi.new("double[]", rels_R_lcs_chains_flat_len[0])
    rels_R_lcs_chains_constant = ffi.new("int64_t[]", rels_R_lcs_chains_flat_len[0])
    caml.LCSegment_getChains_flat(
        rels_R_lcs_ptr,
        len(rels_R_lcs_ptr),
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    )

    return (
        rels_L_lcs_constants,
        rels_L_lcs_constants_ptr,
        rels_R_lcs_constants,
        rels_R_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    )


def get_duples_normal(pduples):
    if not USE_CHAINS:
        if not USE_BITARRAYS:
            rels_L_lcs_constants = [bitarray(duple.L) for duple in pduples]
            rels_L_lcs_constants_ptr = [b._segment_handle[0] for b in rels_L_lcs_constants]  # fmt:skip
            rels_R_lcs_constants = [bitarray(duple.R) for duple in pduples]
            rels_R_lcs_constants_ptr = [b._segment_handle[0] for b in rels_R_lcs_constants]  # fmt:skip
        elif USE_BITARRAYS:
            rels_L_lcs_constants = []
            rels_L_lcs_constants_ptr = [duple.L._segment_handle[0] for duple in pduples]
            rels_R_lcs_constants = []
            rels_R_lcs_constants_ptr = [duple.R._segment_handle[0] for duple in pduples]
        rels_L_lcs_chains = []
        rels_R_lcs_chains = []
        rels_L_lcs_chains_len = [0 for duple in pduples]
        rels_R_lcs_chains_len = [0 for duple in pduples]
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            rels_L_lcs_constants = [bitarray(duple.L.constants) for duple in pduples]
            rels_L_lcs_constants_ptr = [b._segment_handle[0] for b in rels_L_lcs_constants]  # fmt:skip
            rels_R_lcs_constants = [bitarray(duple.R.constants) for duple in pduples]
            rels_R_lcs_constants_ptr = [b._segment_handle[0] for b in rels_R_lcs_constants]  # fmt:skip
        elif USE_BITARRAYS:
            rels_L_lcs_constants = [duple.L.constants for duple in pduples]  # fmt:skip
            rels_L_lcs_constants_ptr = [b._segment_handle[0] for b in rels_L_lcs_constants]  # fmt:skip
            rels_R_lcs_constants = [duple.R.constants for duple in pduples]  # fmt:skip
            rels_R_lcs_constants_ptr = [b._segment_handle[0] for b in rels_R_lcs_constants]  # fmt:skip
        rels_L_lcs_chains_len = [len(duple.L.chains) for duple in pduples]
        rels_L_lcs_chains = [duple.L.chains for duple in pduples]
        rels_R_lcs_chains_len = [len(duple.R.chains) for duple in pduples]
        rels_R_lcs_chains = [duple.R.chains for duple in pduples]
    (
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
    ) = flatten_and_split(rels_L_lcs_chains)
    (
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    ) = flatten_and_split(rels_R_lcs_chains)

    return (
        rels_L_lcs_constants,
        rels_L_lcs_constants_ptr,
        rels_R_lcs_constants,
        rels_R_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    )


def get_duples(pduples):
    if USE_FAST_LCSEGMENT:
        return get_duples_use_fast_lcsegment(pduples)
    elif not USE_FAST_LCSEGMENT:
        return get_duples_normal(pduples)


# Functions


def freeTraceAll(space, tracer, verbose=True, onlyAtomIndicators=False):
    if bool(tracer.discardedIndicators):
        raise ValueError("getFreeTraceOfTerm error discardedIndicators")

    logInfo("Calculating free traces")

    timing_start = time.time_ns()

    sp_ftrace = [bitarray() for wt in space.elements]
    sp_ftrace_ptr = [b._segment_handle for b in sp_ftrace]
    sp_trace = [bitarray() for wt in space.elements]
    sp_trace_ptr = [b._segment_handle for b in sp_trace]

    if USE_FAST_LCSEGMENT:
        sp_cset_lcs_ptr = [wt.term._pointer for wt in space.elements]
        space_ptr = caml.linkSpace_lcs(
            len(space.elements),
            sp_cset_lcs_ptr,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )
    elif not USE_FAST_LCSEGMENT:
        (
            sp_cset_constants,
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
        ) = get_space_elements(space)
        space_ptr = caml.linkSpace(
            len(space.elements),
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )

    (
        tr_ind_constants,
        tr_ind_constants_ptr,
        tr_ind_chains_len,
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    ) = get_tracer_indicators(tracer)

    if USE_FAST_UCSEGMENT:
        tr_atind_ucs_ptr = [atind.ucs._pointer for atind in tracer.atomIndicators]  # fmt:skip
        tracer_ptr = caml.linkTracer_ucs(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_ucs_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            tr_atind_constants,
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        ) = get_tracer_atomIndicators(tracer)
        tracer_ptr = caml.linkTracer(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        )

    timing_prev = time.time_ns()
    caml.freeTraceAll(
        space_ptr,
        tracer_ptr,
        bitarray.gsm,
        onlyAtomIndicators,
    )
    timing_post = time.time_ns()

    if not USE_BITARRAYS:
        for wt, ft in zip(space.elements, sp_ftrace):
            wt.freeTrace_ba = ft
            wt.freeTrace = set(ft)
    elif USE_BITARRAYS:
        for wt, ft in zip(space.elements, sp_ftrace):
            wt.freeTrace = ft

    if USE_FAST_UCSEGMENT:
        caml.unlinkTracer_ucs(tracer_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkTracer(tracer_ptr)
    if USE_FAST_LCSEGMENT:
        caml.unlinkSpace_lcs(space_ptr)
    elif not USE_FAST_LCSEGMENT:
        caml.unlinkSpace(space_ptr)

    timing_end = time.time_ns()
    timing_res_total = (timing_end - timing_start) / 1000_000_000
    timing_res_c = (timing_post - timing_prev) / 1000_000_000
    timing_res_faff = timing_res_total - timing_res_c
    logDebug(
        f"- ({timing_res_total:.3f}s : c {timing_res_c:.3f}s - py {timing_res_faff:.3f}s)"
    )


def freeTraceAll_B(space, tracer):
    logInfo("Calculating free traces B")

    timing_start = time.time_ns()

    # Free trace over the indicators (not the atom indicators)
    # ---------------------------

    atomIndicators = tracer.atomIndicators
    tracer.atomIndicators = []

    # space.freeTraceAll(tracer)

    if not USE_CHAINS:
        if not USE_BITARRAYS:
            sp_cset_constants = [bitarray(wt.term) for wt in space.elements]
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]
        elif USE_BITARRAYS:
            sp_cset_constants_ptr = [wt.term._segment_handle[0] for wt in space.elements]  # fmt:skip
        sp_cset_chains_len = [0 for wt in space.elements]
        sp_cset_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            sp_cset_constants = [bitarray(wt.term.constants) for wt in space.elements]
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]
        elif USE_BITARRAYS:
            # .constants returns a new bitarray: keep it alive while C uses its segment
            sp_cset_constants = [wt.term.constants for wt in space.elements]
            sp_cset_constants_ptr = [b._segment_handle[0] for b in sp_cset_constants]
        sp_cset_chains_len = [len(wt.term.chains) for wt in space.elements]
        sp_cset_chains = [wt.term.chains for wt in space.elements]
    (
        sp_cset_chains_chain,
        sp_cset_chains_value,
        sp_cset_chains_constant,
    ) = flatten_and_split(sp_cset_chains)

    sp_ftrace = [bitarray() for wt in space.elements]
    sp_ftrace_ptr = [b._segment_handle for b in sp_ftrace]
    sp_trace = [bitarray() for wt in space.elements]
    sp_trace_ptr = [b._segment_handle for b in sp_trace]

    if not USE_CHAINS:
        if not USE_BITARRAYS:
            tr_ind_constants = [bitarray(ind) for ind in tracer.indicators]
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]
        elif USE_BITARRAYS:
            tr_ind_constants_ptr = [ind._segment_handle for ind in tracer.indicators]
        tr_ind_chains_len = [0 for ind in tracer.indicators]
        tr_ind_chains = []
    elif USE_CHAINS:
        if not USE_BITARRAYS:
            tr_ind_constants = [bitarray(ind.constants) for ind in tracer.indicators]
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]
        elif USE_BITARRAYS:
            # .constants returns a new bitarray: keep it alive while C uses its segment
            tr_ind_constants = [ind.constants for ind in tracer.indicators]
            tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]
        tr_ind_chains_len = [len(ind.chains) for ind in tracer.indicators]
        tr_ind_chains = [ind.chains for ind in tracer.indicators]
    (
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    ) = flatten_and_split(tr_ind_chains)

    assert len(tracer.atomIndicators) == 0

    tr_atind_constants = []
    tr_atind_constants_ptr = []
    tr_atind_chains_len = []
    tr_atind_chains = []
    (
        tr_atind_chains_chain,
        tr_atind_chains_value,
        tr_atind_chains_constant,
    ) = flatten_and_split(tr_atind_chains)

    space_ptr = caml.linkSpace(
        len(space.elements),
        sp_cset_constants_ptr,
        sp_cset_chains_len,
        sp_cset_chains_chain,
        sp_cset_chains_value,
        sp_cset_chains_constant,
        sp_ftrace_ptr,
        sp_trace_ptr,
    )
    tracer_ptr = caml.linkTracer(
        len(tracer.indicators),
        tr_ind_constants_ptr,
        tr_ind_chains_len,
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
        len(tracer.atomIndicators),
        tr_atind_constants_ptr,
        tr_atind_chains_len,
        tr_atind_chains_chain,
        tr_atind_chains_value,
        tr_atind_chains_constant,
    )

    caml.freeTraceAll(
        space_ptr,
        tracer_ptr,
        bitarray.gsm,
    )

    caml.unlinkTracer(tracer_ptr)

    tracer.atomIndicators = atomIndicators

    # compute constants lower atomic segments
    # ---------------------------

    timing_after_freeTraceAll = time.time_ns()

    constLowAtomicSegment = {}
    # Equivalent to: if UCSegment == UCSegment_impl_wChains:
    if USE_CHAINS:
        constToLCS = {}
        for i in range(len(tracer.atomIndicators)):
            atucs = tracer.atomIndicators[i].ucs
            if atucs.cmanager is None:
                ucs = atucs.isolatedConstants
                if len(atucs.chains) > 0:
                    raise ValueError()
            else:
                ucs = amlset()
                ucs |= atucs.isolatedConstants
                for chain, value, c in atucs.chains:
                    if c not in constToLCS:
                        constToLCS[c] = atucs.cmanager.getCSof(chain, value)
                    ucs |= constToLCS[c]

            for c in ucs:
                if c in constLowAtomicSegment:
                    constLowAtomicSegment[c].add(i)
                else:
                    constLowAtomicSegment[c] = amlset([i])
    elif not USE_CHAINS:
        for i in range(len(tracer.atomIndicators)):
            for c in tracer.atomIndicators[i].ucs:
                if c in constLowAtomicSegment:
                    constLowAtomicSegment[c].add(i)
                else:
                    constLowAtomicSegment[c] = amlset([i])

    timing_after_las = time.time_ns()

    # Free trace over the atom indicators
    # ---------------------------

    shift = len(tracer.indicators)
    allAtIndicators = bitarray([i for i in range(len(tracer.atomIndicators))])

    constants_arr = sorted(list(constLowAtomicSegment.keys()))
    constants_las = [bitarray(constLowAtomicSegment[c]) for c in constants_arr]
    constants_las_ptr = [b._segment_handle[0] for b in constants_las]

    caml.freeTraceAll_B(
        space_ptr,
        constants_arr,
        len(constants_arr),
        constants_las_ptr,
        allAtIndicators._segment_handle[0],
        shift,
        bitarray.gsm,
    )

    if not USE_BITARRAYS:
        for elem_idx, wt in enumerate(space.elements):
            wt.freeTrace_ba = sp_ftrace[elem_idx]
            wt.freeTrace = set(sp_ftrace[elem_idx])
    elif USE_BITARRAYS:
        for elem_idx, wt in enumerate(space.elements):
            wt.freeTrace = sp_ftrace[elem_idx]

    caml.unlinkSpace(space_ptr)

    timing_end = time.time_ns()
    timing_res_total = (timing_end - timing_start) / 1000_000_000
    timing_res_freeTraceAll = (timing_after_freeTraceAll - timing_start) / 1000_000_000
    timing_res_las = (timing_after_las - timing_after_freeTraceAll) / 1000_000_000
    timing_res_freeTraceAll_B = (timing_end - timing_after_las) / 1000_000_000
    logDebug(
        f"- (Tot: {timing_res_total:.3f}s - ",
        f"Tr. ind: {timing_res_freeTraceAll:.3f}s - ",
        f"Tr. at: {timing_res_freeTraceAll_B:.3f}s - ",
        f"LAS: {timing_res_las:.3f}s)",
    )


def traceAll(space, tracer, atomization, verbose=True):
    if bool(tracer.discardedIndicators):
        raise ValueError("getFreeTraceOfTerm error discardedIndicators")

    logInfo("Calculating traces")

    timing_start = time.time_ns()

    sp_ftrace = [bitarray() for wt in space.elements]
    sp_ftrace_ptr = [b._segment_handle for b in sp_ftrace]
    sp_trace = [bitarray() for wt in space.elements]
    sp_trace_ptr = [b._segment_handle for b in sp_trace]

    if USE_FAST_LCSEGMENT:
        sp_cset_lcs_ptr = [wt.term._pointer for wt in space.elements]
        space_ptr = caml.linkSpace_lcs(
            len(space.elements),
            sp_cset_lcs_ptr,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )
    elif not USE_FAST_LCSEGMENT:
        (
            sp_cset_constants,
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
        ) = get_space_elements(space)
        space_ptr = caml.linkSpace(
            len(space.elements),
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )

    (
        tr_ind_constants,
        tr_ind_constants_ptr,
        tr_ind_chains_len,
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    ) = get_tracer_indicators(tracer)

    atomization_trace = [bitarray() for at in atomization]
    atomization_trace_ptr = [b._segment_handle for b in atomization_trace]

    if USE_FAST_UCSEGMENT:
        tr_atind_ucs_ptr = [atind.ucs._pointer for atind in tracer.atomIndicators]  # fmt:skip
        atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
        tracer_ptr = caml.linkTracer_ucs(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_ucs_ptr,
        )
        atomization_ptr = caml.linkAtomization_ucs(
            len(atomization),
            atomization_at_ucs_ptr,
            atomization_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            tr_atind_constants,
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        ) = get_tracer_atomIndicators(tracer)
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(atomization)
        tracer_ptr = caml.linkTracer(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        )
        atomization_ptr = caml.linkAtomization(
            len(atomization),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_trace_ptr,
        )

    timing_prev = time.time_ns()
    caml.traceAll(
        space_ptr,
        tracer_ptr,
        atomization_ptr,
        bitarray.gsm,
    )
    timing_post = time.time_ns()

    if not USE_BITARRAYS:
        for wt, tr in zip(space.elements, sp_trace):
            wt.trace = set(tr)
        for at, tr in zip(atomization, atomization_trace):
            at.trace = [set(tr), tracer.period, False]
    elif USE_BITARRAYS:
        for wt, tr in zip(space.elements, sp_trace):
            wt.trace = tr
        for at, tr in zip(atomization, atomization_trace):
            at.trace = [tr, tracer.period, False]

    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(atomization_ptr)
        caml.unlinkTracer_ucs(tracer_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(atomization_ptr)
        caml.unlinkTracer(tracer_ptr)
    if USE_FAST_LCSEGMENT:
        caml.unlinkSpace_lcs(space_ptr)
    elif not USE_FAST_LCSEGMENT:
        caml.unlinkSpace(space_ptr)

    timing_end = time.time_ns()
    timing_res_total = (timing_end - timing_start) / 1000_000_000
    timing_res_c = (timing_post - timing_prev) / 1000_000_000
    timing_res_faff = timing_res_total - timing_res_c

    logDebug(
        f"> ({timing_res_total:.3f}s : c {timing_res_c:.3f}s - py {timing_res_faff:.3f}s)"
    )


def updateTraces(space, tracer, newAtoms):
    if not space.elements or not newAtoms:
        return

    # The traces of the new atoms, calculated (or taken from the cache) in Python
    atomization_trace = [tracer.getTraceOfAtom(at) for at in newAtoms]
    if not USE_BITARRAYS:
        atomization_trace = [bitarray(tr) for tr in atomization_trace]
        sp_trace = [bitarray(wt.trace) for wt in space.elements]
        sp_trace_ptr = [b._segment_handle for b in sp_trace]
    elif USE_BITARRAYS:
        sp_trace_ptr = [wt.trace._segment_handle for wt in space.elements]
    atomization_trace_ptr = [b._segment_handle for b in atomization_trace]

    if USE_FAST_UCSEGMENT:
        atomization_ptr = caml.linkAtomization_ucs(
            len(newAtoms),
            [at.ucs._pointer for at in newAtoms],
            atomization_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(newAtoms)
        atomization_ptr = caml.linkAtomization(
            len(newAtoms),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_trace_ptr,
        )

    if USE_FAST_LCSEGMENT:
        caml.updateTraces_lcs(
            len(space.elements),
            [wt.term._pointer for wt in space.elements],
            sp_trace_ptr,
            atomization_ptr,
            bitarray.gsm,
        )
    elif not USE_FAST_LCSEGMENT:
        (
            sp_cset_constants,
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
        ) = get_space_elements(space)
        caml.updateTraces(
            len(space.elements),
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
            sp_trace_ptr,
            atomization_ptr,
            bitarray.gsm,
        )

    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(atomization_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(atomization_ptr)

    # The traces were intersected in place. Sets are updated in place too, as in Python
    if not USE_BITARRAYS:
        for wt, tr in zip(space.elements, sp_trace):
            wt.trace &= set(tr)


def traceAllAtoms(tracer, atomization, verbose=True):
    if bool(tracer.discardedIndicators):
        raise ValueError("getFreeTraceOfTerm error discardedIndicators")

    (
        tr_ind_constants,
        tr_ind_constants_ptr,
        tr_ind_chains_len,
        tr_ind_chains_chain,
        tr_ind_chains_value,
        tr_ind_chains_constant,
    ) = get_tracer_indicators(tracer)

    atomization_trace = [bitarray() for at in atomization]
    atomization_trace_ptr = [b._segment_handle for b in atomization_trace]

    if USE_FAST_UCSEGMENT:
        tr_atind_ucs_ptr = [atind.ucs._pointer for atind in tracer.atomIndicators]  # fmt:skip
        atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
        tracer_ptr = caml.linkTracer_ucs(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_ucs_ptr,
        )
        atomization_ptr = caml.linkAtomization_ucs(
            len(atomization),
            atomization_at_ucs_ptr,
            atomization_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            tr_atind_constants,
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        ) = get_tracer_atomIndicators(tracer)
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(atomization)
        tracer_ptr = caml.linkTracer(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        )
        atomization_ptr = caml.linkAtomization(
            len(atomization),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_trace_ptr,
        )

    caml.traceAllAtoms(
        tracer_ptr,
        atomization_ptr,
        bitarray.gsm,
    )

    if not USE_BITARRAYS:
        for at, tr in zip(atomization, atomization_trace):
            at.trace = [set(tr), tracer.period, False]
    elif USE_BITARRAYS:
        for at, tr in zip(atomization, atomization_trace):
            at.trace = [tr, tracer.period, False]

    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(atomization_ptr)
        caml.unlinkTracer_ucs(tracer_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(atomization_ptr)
        caml.unlinkTracer(tracer_ptr)


def storeTracesOfConstants(tracer, constants, atomization, verbose=True):
    logInfo("Traces of constants")
    if bool(tracer.discardedIndicators):
        raise ValueError("getFreeTraceOfTerm error discardedIndicators")

    if USE_CHAINS:
        maxtrace = amlset([i for i in range(tracer.numIndicators())])
        glas = {}
        # sort every chain in cmanager
        sortedChains = {}
        constsInChains = []
        for c, pair in tracer.cmanager.valuesOfConstInChains.items():
            constsInChains.append(c)
            glas[c] = amlset()
            chain, value = pair
            if chain not in sortedChains:
                sortedChains[chain] = []
            sortedChains[chain].append([value, c])

        constsInChains.sort()
        constsInChains = amlset(constsInChains)
        for chain, pairlist in sortedChains.items():
            pairlist.sort(key=lambda pair: pair[0])

        isolatedConstants = tracer.cmanager.getConstantSet().constants - constsInChains

        # generating lower atomic seegment of all the constants in the atoms
        for i, at in enumerate(atomization):
            for chain, value, c in at.ucs.chains:
                glas[c].add(i)

        # effcient query
        queryc = {}
        for c in constants.constants:
            queryc[c] = True

        if USE_FAST_UCSEGMENT:
            atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
        elif not USE_FAST_UCSEGMENT:
            if not USE_BITARRAYS:
                atomization_at_ucs_constants = [bitarray(at.ucs.isolatedConstants) for at in atomization]  # fmt:skip
                atomization_at_ucs_constants_ptr = [b._segment_handle[0] for b in atomization_at_ucs_constants]  # fmt:skip
            elif USE_BITARRAYS:
                atomization_at_ucs_constants_ptr = [at.ucs.isolatedConstants._segment_handle[0] for at in atomization]  # fmt:skip
            atomization_at_ucs_chains_len = [len(at.ucs.chains) for at in atomization]
            atomization_at_ucs_chains = [at.ucs.chains for at in atomization]

            (
                atomization_at_ucs_chains_chain,
                atomization_at_ucs_chains_value,
                atomization_at_ucs_chains_constant,
            ) = flatten_and_split(atomization_at_ucs_chains)

        # NOTE: Precompute traces of atoms if needed
        # (for instance when using enforceTraceConstraints)
        atoms_to_compute_trace = any([at.trace is None for at in atomization])
        if atoms_to_compute_trace:
            traceAllAtoms(tracer, atomization)

        if not USE_BITARRAYS:
            atomization_trace = [bitarray(at.trace[0]) for at in atomization]
            atomization_trace_ptr = [b._segment_handle for b in atomization_trace]
        elif USE_BITARRAYS:
            atomization_trace_ptr = [at.trace[0]._segment_handle for at in atomization]

        if USE_FAST_UCSEGMENT:
            atomization_ptr = caml.linkAtomization_ucs(
                len(atomization),
                atomization_at_ucs_ptr,
                atomization_trace_ptr,
            )
        elif not USE_FAST_UCSEGMENT:
            atomization_ptr = caml.linkAtomization(
                len(atomization),
                atomization_at_ucs_constants_ptr,
                atomization_at_ucs_chains_len,
                atomization_at_ucs_chains_chain,
                atomization_at_ucs_chains_value,
                atomization_at_ucs_chains_constant,
                atomization_trace_ptr,
            )

        traces = [bitarray() for c in constants]
        traces_ptr = [b._segment_handle for b in traces]
        is_chain = []
        chain_chain = []
        chain_value = []

        sortedChainsList_constants = []
        sortedChainsList_lengths = []
        for chain, pairlist in sortedChains.items():
            sortedChainsList_lengths.append(len(pairlist))
            sortedChainsList_constants.extend([x[1] for x in pairlist])

        all_constants = sorted(list(set(sortedChainsList_constants)))
        all_chains = []
        all_values = []
        is_chain = []
        inRequestedSet_list = []
        glasc_list = []
        for c in all_constants:
            inRequestedSet_list.append(c in queryc)
            glasc_list.append(glas[c]._segment_handle[0])
            if tracer.cmanager.isInChain(c):
                is_chain.append(True)
                ch, v = tracer.cmanager.valuesOfConstInChains[c]
                all_chains.append(ch)
                all_values.append(v)
            else:
                is_chain.append(False)
                all_chains.append(0)
                all_values.append(0)

        traces = [bitarray() for c in all_constants]
        traces_ptr = [b._segment_handle for b in traces]
        cotraces = [bitarray() for c in all_constants]
        cotraces_ptr = [b._segment_handle for b in cotraces]
        constToSurrogate = ffi.new("int64_t[]", len(all_constants))
        for idx, c in enumerate(all_constants):
            constToSurrogate[idx] = -1
            if c in tracer.constToSurrogate:
                constToSurrogate[idx] = tracer.constToSurrogate[c]

        caml.storeTracesOfConstants_withChains(
            traces_ptr,
            cotraces_ptr,
            constToSurrogate,
            all_chains,
            all_values,
            all_constants,
            is_chain,
            glasc_list,
            inRequestedSet_list,
            len(all_constants),
            len(sortedChainsList_lengths),
            sortedChainsList_lengths,
            sortedChainsList_constants,
            len(tracer.indicators) + len(tracer.atomIndicators),
            atomization_ptr,
            bitarray.gsm,
        )

        if not USE_BITARRAYS:
            for c, t, tt in zip(all_constants, traces, cotraces):
                tracer.constToStoredTraces[c] = [
                    set(t),
                    set(tt),
                    tracer.period,
                ]
        elif USE_BITARRAYS:
            for c, t, tt in zip(all_constants, traces, cotraces):
                tracer.constToStoredTraces[c] = [
                    t,
                    tt,
                    tracer.period,
                ]
        for idx, c in enumerate(all_constants):
            if constToSurrogate[idx] != -1:
                tracer.constToSurrogate[c] = constToSurrogate[idx]

        raw_constants = list(isolatedConstants & constants.constants)
        valuesOfConstInChains = tracer.cmanager.valuesOfConstInChains
        is_chain2 = []
        chain_chain = []
        chain_value = []
        for c in raw_constants:
            if tracer.cmanager.isInChain(c):
                is_chain2.append(True)
                ch0, v0 = valuesOfConstInChains[c]
                chain_chain.append(ch0)
                chain_value.append(v0)
            else:
                is_chain2.append(False)
                chain_chain.append(0)
                chain_value.append(0)

        assert len(chain_value) == len(raw_constants)

        traces2 = [bitarray() for c in raw_constants]
        traces2_ptr = [b._segment_handle for b in traces2]

        caml.storeTracesOfConstants(
            traces2_ptr,
            len(tracer.indicators) + len(tracer.atomIndicators),
            len(raw_constants),
            raw_constants,
            is_chain2,
            chain_chain,
            chain_value,
            atomization_ptr,
            bitarray.gsm,
        )

        if not USE_BITARRAYS:
            for c, t in zip(raw_constants, traces2):
                tracer.constToStoredTraces[c] = [
                    set(t),
                    set(maxtrace - t),
                    tracer.period,
                ]
        elif USE_BITARRAYS:
            for c, t in zip(raw_constants, traces2):
                tracer.constToStoredTraces[c] = [t, maxtrace - t, tracer.period]

        if USE_FAST_UCSEGMENT:
            caml.unlinkAtomization_ucs(atomization_ptr)
        elif not USE_FAST_UCSEGMENT:
            caml.unlinkAtomization(atomization_ptr)

    else:
        # NOTE: Precompute traces of atoms if needed
        # (for instance when using enforceTraceConstraints)
        atoms_to_compute_trace = any([at.trace is None for at in atomization])
        if atoms_to_compute_trace:
            traceAllAtoms(tracer, atomization)

        if not USE_BITARRAYS:
            atomization_trace = [bitarray(at.trace[0]) for at in atomization]
            atomization_trace_ptr = [b._segment_handle for b in atomization_trace]
        elif USE_BITARRAYS:
            atomization_trace_ptr = [at.trace[0]._segment_handle for at in atomization]

        if USE_FAST_UCSEGMENT:
            atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
            atomization_ptr = caml.linkAtomization_ucs(
                len(atomization),
                atomization_at_ucs_ptr,
                atomization_trace_ptr,
            )
        elif not USE_FAST_UCSEGMENT:
            (
                atomization_at_ucs_constants,
                atomization_at_ucs_constants_ptr,
                atomization_at_ucs_chains_len,
                atomization_at_ucs_chains_chain,
                atomization_at_ucs_chains_value,
                atomization_at_ucs_chains_constant,
            ) = get_atomization_ucs(atomization)
            atomization_ptr = caml.linkAtomization(
                len(atomization),
                atomization_at_ucs_constants_ptr,
                atomization_at_ucs_chains_len,
                atomization_at_ucs_chains_chain,
                atomization_at_ucs_chains_value,
                atomization_at_ucs_chains_constant,
                atomization_trace_ptr,
            )

        traces = [bitarray() for c in constants]
        traces_ptr = [b._segment_handle for b in traces]
        is_chain = []
        chain_chain = []
        chain_value = []

        if not USE_CHAINS:
            raw_constants = list(constants)
            for c in raw_constants:
                is_chain.append(0)
                chain_chain.append(0)
                chain_value.append(0)
        elif USE_CHAINS:
            raw_constants = list(constants.constants)
            valuesOfConstInChains = tracer.cmanager.valuesOfConstInChains
            for c in raw_constants:
                # NOTE: originally this was creating a new LCS, just to immediately
                #       discard it and only use its chains: tracer.LCS([c]).chains
                #       This code comes from the particular case of __init__
                if tracer.cmanager.isInChain(c):
                    is_chain.append(True)
                    ch0, v0 = valuesOfConstInChains[c]
                    chain_chain.append(ch0)
                    chain_value.append(v0)
                else:
                    is_chain.append(False)
                    chain_chain.append(0)
                    chain_value.append(0)

        assert len(chain_value) == len(chain_chain)
        assert len(chain_value) == len(constants)

        caml.storeTracesOfConstants(
            traces_ptr,
            len(tracer.indicators) + len(tracer.atomIndicators),
            len(raw_constants),
            raw_constants,
            is_chain,
            chain_chain,
            chain_value,
            atomization_ptr,
            bitarray.gsm,
        )

        maxtrace = amlset([i for i in range(tracer.numIndicators())])
        if not USE_BITARRAYS:
            for c, t in zip(raw_constants, traces):
                tracer.constToStoredTraces[c] = [
                    set(t),
                    set(maxtrace - t),
                    tracer.period,
                ]
        elif USE_BITARRAYS:
            for c, t in zip(raw_constants, traces):
                tracer.constToStoredTraces[c] = [t, maxtrace - t, tracer.period]

        if USE_FAST_UCSEGMENT:
            caml.unlinkAtomization_ucs(atomization_ptr)
        elif not USE_FAST_UCSEGMENT:
            caml.unlinkAtomization(atomization_ptr)


def considerPositiveDuples(tracer, pduples):
    logInfo("Extending the indicators with the positive duples...")
    tracer.period += 1

    for i in range(len(tracer.indicators)):
        tracer.indicators[i] = tracer.indicators[i].copy()

    if USE_FAST_LCSEGMENT:
        tr_ind_constants = [ind.constants for ind in tracer.indicators]  # fmt:skip
        tr_ind_constants_ptr = [b._segment_handle for b in tr_ind_constants]  # fmt:skip
        tr_ind_lcs_ptr = [ind._pointer for ind in tracer.indicators]
        tr_ind_chains_len = ffi.new("uint32_t[]", len(tracer.indicators))
        tr_ind_chains_flat_len = ffi.new("uint32_t[]", 1)
        caml.LCSegment_getChains_flat_len(
            tr_ind_chains_len,
            tr_ind_chains_flat_len,
            tr_ind_lcs_ptr,
            len(tracer.indicators),
        )
        tr_ind_chains_chain = ffi.new("uint32_t[]", tr_ind_chains_flat_len[0])
        tr_ind_chains_value = ffi.new("double[]", tr_ind_chains_flat_len[0])
        tr_ind_chains_constant = ffi.new("int64_t[]", tr_ind_chains_flat_len[0])
        caml.LCSegment_getChains_flat(
            tr_ind_lcs_ptr,
            len(tr_ind_lcs_ptr),
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
        )
    elif not USE_FAST_LCSEGMENT:
        (
            tr_ind_constants,
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
        ) = get_tracer_indicators(tracer)

    if USE_FAST_UCSEGMENT:
        tr_atind_ucs_ptr = [atind.ucs._pointer for atind in tracer.atomIndicators]  # fmt:skip
        tracer_ptr = caml.linkTracer_ucs(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            list(tr_ind_chains_chain),
            list(tr_ind_chains_value),
            list(tr_ind_chains_constant),
            len(tracer.atomIndicators),
            tr_atind_ucs_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            tr_atind_constants,
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        ) = get_tracer_atomIndicators(tracer)
        tracer_ptr = caml.linkTracer(
            len(tracer.indicators),
            tr_ind_constants_ptr,
            tr_ind_chains_len,
            tr_ind_chains_chain,
            tr_ind_chains_value,
            tr_ind_chains_constant,
            len(tracer.atomIndicators),
            tr_atind_constants_ptr,
            tr_atind_chains_len,
            tr_atind_chains_chain,
            tr_atind_chains_value,
            tr_atind_chains_constant,
        )

    pduples = pduples
    (
        rels_L_lcs_constants,
        rels_L_lcs_constants_ptr,
        rels_R_lcs_constants,
        rels_R_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    ) = get_duples(pduples)
    duples_hyp = [duple.hypothesis for duple in pduples]
    rel_ptr = caml.linkDuple(
        len(pduples),
        rels_L_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_constants_ptr,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
        duples_hyp,
    )
    ###

    caml.considerPositiveDuples(
        tracer_ptr,
        rel_ptr,
        bitarray.gsm,
    )
    # NOTE: Python/C HELL
    if USE_FAST_LCSEGMENT:
        for ind, ind_new in zip(tracer.indicators, tr_ind_constants):
            ind._setConstants(ind_new)

    ## Update tracer indicators

    buffer_size = caml.calculate_buffer_for_indicators(tracer_ptr)
    chains_len = ffi.new("uint32_t[]", len(tracer.indicators))
    chains_chains = ffi.new("uint32_t[]", buffer_size)    # ChainId_t
    chains_values = ffi.new("double[]", buffer_size)      # ChainVal_t
    chains_constants = ffi.new("int64_t[]", buffer_size)  # ChainCon_t

    caml.extract_indicators(
        chains_len,
        chains_chains,
        chains_values,
        chains_constants,
        tracer_ptr,
    )

    ch_idx = 0

    if tracer.indicators:  # if emtpy, skip this block
        if USE_FAST_LCSEGMENT:
            for ind, ch_len in zip(tracer.indicators, chains_len):
                chains = []
                for _ in range(ch_len):
                    c, v = tracer.cmanager.valuesOfConstInChains[chains_constants[ch_idx]]  # fmt:skip
                    assert c == chains_chains[ch_idx]
                    chains.append([chains_chains[ch_idx], v, chains_constants[ch_idx]])  # fmt:skip
                    ch_idx += 1
                ind.chains = chains
        elif not USE_BITARRAYS:
            if not USE_CHAINS:
                for idx, (ind_new, ch_len) in enumerate(zip(tr_ind_constants, chains_len)):  # fmt:skip
                    tracer.indicators[idx] = ind_new
                    assert ch_len == 0
            elif USE_CHAINS:
                for ind, ind_new, ch_len in zip(tracer.indicators, tr_ind_constants, chains_len):  # fmt:skip
                    ind.constants = set(ind_new)
                    ind.chains = []
                    for _ in range(ch_len):
                        c, v = tracer.cmanager.valuesOfConstInChains[chains_constants[ch_idx]]  # fmt:skip
                        assert c == chains_chains[ch_idx]
                        ind.chains.append([chains_chains[ch_idx], v, chains_constants[ch_idx]])  # fmt:skip
                        ch_idx += 1
        elif USE_BITARRAYS:
            if not USE_CHAINS:
                for ch_len in chains_len:
                    assert ch_len == 0
            elif USE_CHAINS:
                for ind, ch_len in zip(tracer.indicators, chains_len):
                    ind.chains = []
                    for _ in range(ch_len):
                        c, v = tracer.cmanager.valuesOfConstInChains[chains_constants[ch_idx]]  # fmt:skip
                        assert c == chains_chains[ch_idx]
                        ind.chains.append([chains_chains[ch_idx], v, chains_constants[ch_idx]])  # fmt:skip
                        ch_idx += 1

    assert ch_idx == buffer_size

    caml.unlinkDuple(rel_ptr)
    if USE_FAST_UCSEGMENT:
        caml.unlinkTracer_ucs(tracer_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkTracer(tracer_ptr)


def simplifyFromConstants(tracer, constants, atoms, generation, verbose=True, enforceSixthAxiom=False):
    if tracer.traceHelper is not None:
        tracer.traceHelper.update(atoms, tracer, False)
        maxTrace = tracer.traceHelper.maxTrace

        tD = [None] * len(maxTrace)
        for eta in maxTrace:
            tracer.traceHelper.tD[eta] &= tracer.traceHelper.atomIDs
            tD[eta] = tracer.traceHelper.IDstoIndexes(tracer.traceHelper.tD[eta])

        maxID = tracer.traceHelper.lasMaxID
        for x, at in enumerate(atoms):
            if at.ID > tracer.traceHelper.lasMaxID:
                cgenerators = tracer.getGeneratorConstantsForAtom(at, constants)
                # for c in at.ucs & constants:
                for c in cgenerators:
                    tracer.traceHelper.las[c].add(at.ID)
                maxID = max(maxID, at.ID)
        tracer.traceHelper.lasMaxID = maxID

        las = {}
        for c in constants:
            tracer.traceHelper.las[c] &= tracer.traceHelper.atomIDs
            las[c] = tracer.traceHelper.IDstoIndexes(tracer.traceHelper.las[c])

    else:
        maxTrace = amlset([i for i in range(tracer.numIndicators())])
        tD = [None] * len(maxTrace)
        for i in maxTrace:
            tD[i] = amlset([])

        las = {}
        for c in constants:
            las[c] = amlset([])
        for x, at in enumerate(atoms):
            for i in tracer.getCotraceOfAtom(at, maxTrace):
                tD[i].add(x)
            cgenerators = tracer.getGeneratorConstantsForAtom(at, constants)
            # for c in at.ucs & constants:
            for c in cgenerators:
                las[c].add(x)

    # ------------------------------------------------------------

    constantList = list(constants)
    random.shuffle(constantList)

    # ------------------------------------------------------------

    selectedIds = bitarray()
    selectedIds_ptr = selectedIds._segment_handle

    # las and the stored dif cotraces are read in consecutive order following the order
    # (already shuffled) of the constantList
    b_las = []
    b_constToStoredDifTraces = []
    if not USE_BITARRAYS:
        for c in constantList:
            b_las.append(bitarray(las[c]))
            b_constToStoredDifTraces.append(bitarray(tracer.getStoredComplementedDifTraceOfConstant(c)))  # fmt:skip
    elif USE_BITARRAYS:
        for c in constantList:
            b_las.append(las[c])
            b_constToStoredDifTraces.append(tracer.getStoredComplementedDifTraceOfConstant(c))  # fmt:skip
    b_las_ptr = [b._segment_handle[0] for b in b_las]
    b_constToStoredDifTraces_ptr = [b._segment_handle[0] for b in b_constToStoredDifTraces]  # fmt:skip

    if not USE_BITARRAYS:
        b_tD = [bitarray(s) for s in tD]
        b_tD_ptr = [b._segment_handle[0] for b in b_tD]
        b_at_cotraces = [bitarray(tracer.getCotraceOfAtom(at, maxTrace)) for at in atoms]  # fmt:skip
        b_at_cotraces_ptr = [b._segment_handle[0] for b in b_at_cotraces]
    elif USE_BITARRAYS:
        b_tD = tD
        b_tD_ptr = [b._segment_handle[0] for b in b_tD]
        b_at_cotraces = [tracer.getCotraceOfAtom(at, maxTrace) for at in atoms]
        b_at_cotraces_ptr = [b._segment_handle[0] for b in b_at_cotraces]

    caml.simplifyFromConstants_inner_loop(
        selectedIds_ptr,
        len(constantList),
        b_las_ptr,
        b_tD_ptr,
        b_constToStoredDifTraces_ptr,
        len(atoms),
        b_at_cotraces_ptr,
        tracer.numIndicators(),
        enforceSixthAxiom,
        random.randint(0, 4_294_967_295),
        bitarray.gsm,
    )

    selected = []
    for x in selectedIds:
        selected.append(atoms[x])

    if not tracer.traceHelper is None:
        # call even if not in chache mode
        tracer.traceHelper.update(selected, tracer, True)

    if verbose:
        logInfo(f"Trace simplification: {len(atoms)} to {len(selected)}")

    return selected


def updateUnionModelWithSetOfPduples(learner, pDuples):
    logInfo("Updating unionModel...", len(learner.unionModel))

    learner.vars.unionUpdates += 1

    atoms_to_keep = bitarray()
    atoms_to_keep_ptr = atoms_to_keep._segment_handle
    exclude_from_pinningterm = bitarray()
    exclude_from_pinningterm_ptr = exclude_from_pinningterm._segment_handle
    atoms_deleted = bitarray()
    atoms_deleted_ptr = atoms_deleted._segment_handle

    for at in learner.unionModel:
        if at.unionUpdateEntrance == -1:
            at.unionUpdateEntrance = learner.vars.unionUpdates

    # trace is not used, we just need an empty bitarray
    unionModel_trace = [bitarray() for at in learner.unionModel]
    unionModel_trace_ptr = [b._segment_handle for b in unionModel_trace]

    if USE_FAST_UCSEGMENT:
        unionModel_at_ucs_ptr = [at.ucs._pointer for at in learner.unionModel]  # fmt:skip
        unionModel_ptr = caml.linkAtomization_ucs(
            len(learner.unionModel),
            unionModel_at_ucs_ptr,
            unionModel_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            unionModel_at_ucs_constants,
            unionModel_at_ucs_constants_ptr,
            unionModel_at_ucs_chains_len,
            unionModel_at_ucs_chains_chain,
            unionModel_at_ucs_chains_value,
            unionModel_at_ucs_chains_constant,
        ) = get_atomization_ucs(learner.unionModel)
        unionModel_ptr = caml.linkAtomization(
            len(learner.unionModel),
            unionModel_at_ucs_constants_ptr,
            unionModel_at_ucs_chains_len,
            unionModel_at_ucs_chains_chain,
            unionModel_at_ucs_chains_value,
            unionModel_at_ucs_chains_constant,
            unionModel_trace_ptr,
        )

    # pduples = pDuples
    pDuplesSorted = pDuples.copy()
    pDuplesSorted.sort(key=lambda duple: duple.lastUnionUpdate)
    (
        rels_L_lcs_constants,
        rels_L_lcs_constants_ptr,
        rels_R_lcs_constants,
        rels_R_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    ) = get_duples_normal(pDuplesSorted)
    duples_hyp = [duple.hypothesis for duple in pDuplesSorted]

    rel_ptr = caml.linkDuple(
        len(pDuplesSorted),
        rels_L_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_constants_ptr,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
        duples_hyp,
    )

    unionUpdateEntrance = [at.unionUpdateEntrance for at in learner.unionModel]
    lastUnionUpdate = [duple.lastUnionUpdate for duple in pDuplesSorted]

    caml.updateUnionModelWithSetOfPduples(
        atoms_to_keep_ptr,
        atoms_deleted_ptr,
        exclude_from_pinningterm_ptr,
        unionModel_ptr,
        rel_ptr,
        unionUpdateEntrance,
        lastUnionUpdate,
        bitarray.gsm,
    )

    caml.unlinkDuple(rel_ptr)
    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(unionModel_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(unionModel_ptr)

    survivingAtoms = []
    for idx in atoms_to_keep:
        survivingAtoms.append(learner.unionModel[idx])

    pinningCandidates = []
    for idx in atoms_to_keep - exclude_from_pinningterm:
        pinningCandidates.append(learner.unionModel[idx])

    for duple in pDuples:
        if not duple.hypothesis:
            duple.lastUnionUpdate = learner.vars.unionUpdates

    if len(survivingAtoms) + len(atoms_deleted) != len(learner.unionModel):
        raise ValueError("updateUnionModelWithSetOfPduples count failed")

    logInfo("final unionModel size:", len(survivingAtoms))

    return survivingAtoms, pinningCandidates


def calculateLowerAtomicSegments(space, atomization, lasOfConstants=None):
    logInfo("Calculating lower atomic segments of terms")
    element_las = [bitarray() for el in space.elements]
    element_las_ptr = [b._segment_handle for b in element_las]

    las_idx = []
    las_value = []
    las_value_ptr = []
    if lasOfConstants:
        las_len = len(lasOfConstants)
        for k in sorted(lasOfConstants.keys()):
            las_idx.append(k)
            las_value.append(bitarray(lasOfConstants[k]))
            las_value_ptr.append(las_value[-1]._segment_handle[0])
    else:
        las_len = 0

    sp_ftrace = [bitarray() for wt in space.elements]
    sp_ftrace_ptr = [b._segment_handle for b in sp_ftrace]
    sp_trace = [bitarray() for wt in space.elements]
    sp_trace_ptr = [b._segment_handle for b in sp_trace]

    if USE_FAST_LCSEGMENT:
        sp_cset_lcs_ptr = [wt.term._pointer for wt in space.elements]
        space_ptr = caml.linkSpace_lcs(
            len(space.elements),
            sp_cset_lcs_ptr,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )
    elif not USE_FAST_LCSEGMENT:
        (
            sp_cset_constants,
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
        ) = get_space_elements(space)
        space_ptr = caml.linkSpace(
            len(space.elements),
            sp_cset_constants_ptr,
            sp_cset_chains_len,
            sp_cset_chains_chain,
            sp_cset_chains_value,
            sp_cset_chains_constant,
            sp_ftrace_ptr,
            sp_trace_ptr,
        )

    atomization_trace = [bitarray() for at in atomization]
    atomization_trace_ptr = [b._segment_handle for b in atomization_trace]

    if USE_FAST_UCSEGMENT:
        atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
        atomization_ptr = caml.linkAtomization_ucs(
            len(atomization),
            atomization_at_ucs_ptr,
            atomization_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(atomization)
        atomization_ptr = caml.linkAtomization(
            len(atomization),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_trace_ptr,
        )

    caml.calculateLowerAtomicSegments(
        element_las_ptr,
        space_ptr,
        las_value_ptr,
        las_idx,
        las_len,
        atomization_ptr,
        bitarray.gsm,
    )

    if not USE_BITARRAYS:
        for idx, el in enumerate(space.elements):
            el.las = set(element_las[idx])
    elif USE_BITARRAYS:
        for idx, el in enumerate(space.elements):
            el.las = element_las[idx]

    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(atomization_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(atomization_ptr)
    if USE_FAST_LCSEGMENT:
        caml.unlinkSpace_lcs(space_ptr)
    elif not USE_FAST_LCSEGMENT:
        caml.unlinkSpace(space_ptr)


def calculateLowerAtomicSegment(atomization, constantSet, asPositionTrueAsObjectFalse):
    if not bool(atomization):
        return {}

    atomization_trace = [bitarray() for at in atomization]
    atomization_trace_ptr = [b._segment_handle for b in atomization_trace]

    if USE_FAST_UCSEGMENT:
        atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]
        atomization_ptr = caml.linkAtomization_ucs(
            len(atomization),
            atomization_at_ucs_ptr,
            atomization_trace_ptr,
        )
    elif not USE_FAST_UCSEGMENT:
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(atomization)
        atomization_ptr = caml.linkAtomization(
            len(atomization),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_trace_ptr,
        )

    ret_las = [bitarray() for _ in range(len(constantSet))]
    ret_las_ptr = [b._segment_handle for b in ret_las]

    # constantsSet
    cs_constants = bitarray(list(constantSet))
    cs_constants_ptr = cs_constants._segment_handle[0]
    if not USE_CHAINS:
        cs_chains = {}
        cs_chains_len = 0
    elif atomization[0].ucs.cmanager is None:
        cs_chains = {}
        cs_chains_len = 0
    elif USE_CHAINS:
        cmanager = atomization[0].ucs.cmanager
        cs_chains = {}
        for c in constantSet.constants:
            if cmanager.isInChain(c):
                chain, value = cmanager.valuesOfConstInChains[c]
                if chain not in cs_chains:
                    cs_chains[chain] = []
                cs_chains[chain].append([value, c])
        cs_chains_len = sum([len(cs_chains[c]) for c in cs_chains])
    else:
        raise TypeError("Terms must be of type 'set' or 'LCSegment'")
    cs_chains_as_dict_chain = []
    cs_chains_as_dict_value = []
    cs_chains_as_dict_constant = []
    for ch_idx, ch in cs_chains.items():
        for e in ch:
            cs_chains_as_dict_chain.append(ch_idx)
            cs_chains_as_dict_value.append(e[0])
            cs_chains_as_dict_constant.append(e[1])

    constantSet_ptr = caml.linkCS_constants(
        cs_constants_ptr,
        cs_chains_len,
        cs_chains_as_dict_chain,
        cs_chains_as_dict_value,
        cs_chains_as_dict_constant,
    )

    caml.calculateLowerAtomicSegment(
        ret_las_ptr,
        atomization_ptr,
        constantSet_ptr,
        bitarray.gsm,
    )

    if USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_ucs(atomization_ptr)
    elif not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization(atomization_ptr)
    caml.unlinkCS_constants(constantSet_ptr)

    # Format return
    las = {}
    constantSet_as_array = list(constantSet)
    constantSet_as_array.sort()
    if asPositionTrueAsObjectFalse:
        for idx, c in enumerate(constantSet_as_array):
            if ret_las[idx]:
                las[c] = ret_las[idx]
    else:
        for idx, c in enumerate(constantSet_as_array):
            if ret_las[idx]:
                las[c] = {atomization[at_idx] for at_idx in ret_las[idx]}

    return las



def crossPositiveDuples(learner, positiveDuples):
    # The C crossing always simplifies from the traces of the constants
    params = learner.params
    if not params.reductionByTraces or params.useSimplifyFromTerms:
        raise NotImplementedError(
            "the C crossPositiveDuples always simplifies from constants (reductionByTraces=True, "
            "useSimplifyFromTerms=False). Got "
            f"reductionByTraces={params.reductionByTraces}, "
            f"useSimplifyFromTerms={params.useSimplifyFromTerms}. "
            "Set config.compiledFunc.crossPositiveDuples = False to use the Python crossing"
        )
    logInfo("crossing")
    COMPUTE_CHAIN_DICTIONARY = False

    # ret_crossed_ptr
    ret_crossed = bitarray()
    ret_crossed_ptr = ret_crossed._segment_handle

    # ret_not_crossed_ptr
    ret_not_crossed = bitarray()
    ret_not_crossed_ptr = ret_not_crossed._segment_handle

    # ret_lastj
    ret_lastj = ffi.new("int[]", 1)

    # epoch
    ret_epoch = ffi.new("uint32_t[]", 1)
    ret_epoch[0] = learner.model.epoch
    assert all(
        [
            at.epoch <= learner.model.epoch
            for at in learner.model.atomization
        ]
    ), "Model's epoch must not be smaller than any atoms's epoch"

    # total_indicators_len,
    total_indicators_len = learner.tracer.numIndicators()

    # atomization
    atomization = learner.model.atomization
    maxTrace = amlset([i for i in range(total_indicators_len)])
    if not USE_FAST_UCSEGMENT:
        (
            atomization_at_ucs_constants,
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
        ) = get_atomization_ucs(atomization)

        tracer_get_cotrace = learner.tracer.getCotraceOfAtom
        atomization_cotrace = [bitarray(tracer_get_cotrace(at, maxTrace)) for at in atomization]  # fmt:skip
        atomization_cotrace_ptr = [b._segment_handle[0] for b in atomization_cotrace]

        atomization_epoch = [at.epoch for at in atomization]
        atomization_G = [at.G for at in atomization]
        atomization_gen = [at.gen for at in atomization]

        atomization_ptr = caml.linkAtomization_s(
            len(atomization),
            atomization_at_ucs_constants_ptr,
            atomization_at_ucs_chains_len,
            atomization_at_ucs_chains_chain,
            atomization_at_ucs_chains_value,
            atomization_at_ucs_chains_constant,
            atomization_cotrace_ptr,
            atomization_epoch,
            atomization_G,
            atomization_gen,
            bitarray.gsm,
        )
    elif USE_FAST_UCSEGMENT:
        atomization_at_ucs_ptr = [at.ucs._pointer for at in atomization]

        tracer_get_cotrace = learner.tracer.getCotraceOfAtom
        atomization_cotrace = [bitarray(tracer_get_cotrace(at, maxTrace)) for at in atomization]  # fmt:skip
        atomization_cotrace_ptr = [b._segment_handle[0] for b in atomization_cotrace]

        atomization_epoch = [at.epoch for at in atomization]
        atomization_G = [at.G for at in atomization]
        atomization_gen = [at.gen for at in atomization]

        atomization_ptr = caml.linkAtomization_s_ucs(
            len(atomization),
            atomization_at_ucs_ptr,
            atomization_cotrace_ptr,
            atomization_epoch,
            atomization_G,
            atomization_gen,
            bitarray.gsm,
        )
    else:
        raise ValueError("Unreachable")

    # constants
    constants_in_trainingset = learner.internals.constantsInTrainingSet
    cs_constants = bitarray(list(constants_in_trainingset))
    cs_constants_ptr = cs_constants._segment_handle[0]
    if not constants_in_trainingset:
        raise TypeError("sparseCrossingLearner.internals.constantsInTrainingSet seems to be empty.")  # fmt:skip
    elif not USE_CHAINS:
        cs_chains = {}
        cs_chains_len = 0
    elif USE_CHAINS:
        cs_chains = {}
        for c in constants_in_trainingset.constants:
            if learner.model.cmanager.isInChain(c):
                chain, value = learner.model.cmanager.valuesOfConstInChains[c]
                if chain not in cs_chains:
                    cs_chains[chain] = []
                cs_chains[chain].append([value, c])
        cs_chains_len = sum([len(cs_chains[c]) for c in cs_chains])
    else:
        raise TypeError("Terms must be of type 'set' or 'LCSegment'")
    cs_chains_as_dict_chain = []
    cs_chains_as_dict_value = []
    cs_chains_as_dict_constant = []
    for ch_idx, ch in cs_chains.items():
        for e in ch:
            cs_chains_as_dict_chain.append(ch_idx)
            cs_chains_as_dict_value.append(e[0])
            cs_chains_as_dict_constant.append(e[1])

    constants_ptr = caml.linkCS_constants(
        cs_constants_ptr,
        cs_chains_len,
        cs_chains_as_dict_chain,
        cs_chains_as_dict_value,
        cs_chains_as_dict_constant,
    )

    # rel_ptr,
    pduples = positiveDuples
    (
        rels_L_lcs_constants,
        rels_L_lcs_constants_ptr,
        rels_R_lcs_constants,
        rels_R_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
    ) = get_duples_normal(pduples)
    duples_hyp = [duple.hypothesis for duple in pduples]
    rel_ptr = caml.linkDuple(
        len(pduples),
        rels_L_lcs_constants_ptr,
        rels_L_lcs_chains_len,
        rels_L_lcs_chains_chain,
        rels_L_lcs_chains_value,
        rels_L_lcs_chains_constant,
        rels_R_lcs_constants_ptr,
        rels_R_lcs_chains_len,
        rels_R_lcs_chains_chain,
        rels_R_lcs_chains_value,
        rels_R_lcs_chains_constant,
        duples_hyp,
    )

    # stored_dif_trace_of_constant_ptr,
    constantsList = sorted(list(learner.internals.constantsInTrainingSet))
    if not USE_BITARRAYS:
        stored_dif_trace_of_constant = [
            bitarray(learner.tracer.getStoredComplementedDifTraceOfConstant(c))
            for c in constantsList
        ]
    elif USE_BITARRAYS:
        stored_dif_trace_of_constant = [
            learner.tracer.getStoredComplementedDifTraceOfConstant(c)
            for c in constantsList
        ]
    stored_dif_trace_of_constant_ptr = [b._segment_handle[0] for b in stored_dif_trace_of_constant]  # fmt:skip

    # constToSurrogate
    if USE_CHAINS:
        constToSurrogate_len = len(learner.tracer.constToSurrogate)
        constToSurrogate_keys = list(learner.tracer.constToSurrogate.keys())
        constToSurrogate_values = list(learner.tracer.constToSurrogate.values())
    else:
        constToSurrogate_len = 0
        constToSurrogate_keys = []
        constToSurrogate_values = []

    # ignore_crossing,
    ignore_crossing = [pDuple.region == 0 for pDuple in positiveDuples]

    atomization_len = caml.crossPositiveDuples(
        ret_crossed_ptr,
        ret_not_crossed_ptr,
        ret_lastj,
        ret_epoch,
        atomization_ptr,
        constants_ptr,
        rel_ptr,
        stored_dif_trace_of_constant_ptr,
        constToSurrogate_len,
        constToSurrogate_keys,
        constToSurrogate_values,
        total_indicators_len,
        ignore_crossing,
        {
            # "calculate_redundancy": learner.params.calculateRedundancy,
            "calculate_redundancy": False,
            "remove_repetitions": learner.params.removeRepetitions,
            "verbose": bool(config.Verbosity.Info >= config.verbosityLevel),
            "use_tracehelper": USE_TRACEHELPER,
            "simplify_threshold": learner.params.simplify_threshold,
            "ignore_single_const_ucs": learner.params.ignore_single_const_ucs,
            "enforce_sixth_axiom": learner.params.enforceSixthAxiom,
        },
        random.randint(0, 4_294_967_295),
        bitarray.gsm,
    )

    # return
    at_ucs_constants = [bitarray() for _ in range(atomization_len)]
    at_ucs_constants_ptr = [b._segment_handle for b in at_ucs_constants]
    at_trace = [bitarray() for _ in range(atomization_len)]
    at_trace_ptr = [b._segment_handle for b in at_trace]

    at_chains_len = ffi.new("uint32_t[]", atomization_len)
    at_epoch = ffi.new("uint32_t[]", atomization_len)
    at_G = ffi.new("uint32_t[]", atomization_len)
    at_gen = ffi.new("uint32_t[]", atomization_len)

    caml.extractAtomization_s(
        atomization_ptr,
        at_ucs_constants_ptr,
        at_trace_ptr,
        at_chains_len,
        at_epoch,
        at_G,
        at_gen,
    )

    Atom = learner.Atom
    cmanager = learner.model.cmanager
    tracer_period = learner.tracer.period
    atomization = [Atom(0, 0, set()) for _ in range(atomization_len)]
    # TODO many if's inside this loop
    for idx in range(atomization_len):
        if USE_FAST_UCSEGMENT:
            atomization[idx].ucs.isolatedConstants = at_ucs_constants[idx]
        elif not USE_FAST_UCSEGMENT:
            if not USE_CHAINS:
                if not USE_BITARRAYS:
                    atomization[idx].ucs = set(at_ucs_constants[idx])
                elif USE_BITARRAYS:
                    atomization[idx].ucs = at_ucs_constants[idx]
            elif USE_CHAINS:
                if not USE_BITARRAYS:
                    atomization[idx].ucs.chains = []
                    atomization[idx].ucs.isolatedConstants = set(at_ucs_constants[idx])
                elif USE_BITARRAYS:
                    atomization[idx].ucs.chains = []
                    atomization[idx].ucs.isolatedConstants = at_ucs_constants[idx]
        if not USE_BITARRAYS:
            atomization[idx].trace = [set(at_trace[idx]), tracer_period, True]
        elif USE_BITARRAYS:
            atomization[idx].trace = [at_trace[idx], tracer_period, True]
        atomization[idx].epoch = at_epoch[idx]
        atomization[idx].gen = at_gen[idx]
        atomization[idx].G = at_G[idx]

        if at_chains_len[idx] > 0:
            at_chains_chain = ffi.new("uint32_t[]", at_chains_len[idx])     # ChainId_t
            at_chains_constant = ffi.new("int64_t[]", at_chains_len[idx])   # ChainCon_t
            at_chains_value = ffi.new("double[]", at_chains_len[idx])       # ChainVal_t
            caml.extractChain_s(
                atomization_ptr,
                idx,
                at_chains_len[idx],
                at_chains_chain,
                at_chains_constant,
                at_chains_value,
            )

            chains_new = [
                [ch, learner.model.cmanager.valuesOfConstInChains[c][1], c]
                for (ch, v, c) in zip(at_chains_chain, at_chains_value, at_chains_constant)  # fmt:skip
            ]
            chains_new.sort(key=lambda pair: pair[0])
            atomization[idx].ucs.cmanager = cmanager
            if USE_FAST_UCSEGMENT:
                atomization[idx].ucs._setChains(chains_new)
            else:
                atomization[idx].ucs.chains = chains_new

    learner.model.atomization = atomization

    learner.model.epoch = ret_epoch[0]

    # clean-up
    if not USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_s(atomization_ptr, bitarray.gsm)
    elif USE_FAST_UCSEGMENT:
        caml.unlinkAtomization_s_ucs(atomization_ptr, bitarray.gsm)
    caml.unlinkCS_constants(constants_ptr)
    caml.unlinkDuple(rel_ptr)

    crossed = [positiveDuples[idx] for idx in ret_crossed]
    notCrossed = [positiveDuples[idx] for idx in ret_not_crossed]

    return crossed, notCrossed, ret_lastj[0]


def selectAllUsefulIndicators(self, nduplesIn, reversedNameDictionary, verbose=True):
    if bool(self.discardedIndicators):
        raise ValueError("selectAllUsefulIndicators error discardedIndicators")

    nrels = []

    ret_take = bitarray()
    ret_take_ptr = ret_take._segment_handle

    ret_duples_keep = bitarray()
    ret_duples_keep_ptr = ret_duples_keep._segment_handle

    if not USE_BITARRAYS:
        tr_discardedIndicators = bitarray(self.discardedIndicators)
        tr_discardedIndicators_ptr = tr_discardedIndicators._segment_handle[0]
    elif USE_BITARRAYS:
        tr_discardedIndicators_ptr = self.discardedIndicators._segment_handle[0]

    if not USE_BITARRAYS:
        rel_L_freeTrace_ptr = [nDuple.wL.freeTrace_ba._segment_handle[0] for nDuple in nduplesIn]
        rel_R_freeTrace_ptr = [nDuple.wR.freeTrace_ba._segment_handle[0] for nDuple in nduplesIn]
    elif USE_BITARRAYS:
        rel_L_freeTrace_ptr = [nDuple.wL.freeTrace._segment_handle[0] for nDuple in nduplesIn]
        rel_R_freeTrace_ptr = [nDuple.wR.freeTrace._segment_handle[0] for nDuple in nduplesIn]

    duples_hyp = [nDuple.hypothesis for nDuple in nduplesIn]

    caml.selectAllUsefulIndicators(
        ret_take_ptr,
        ret_duples_keep_ptr,
        len(nduplesIn),
        tr_discardedIndicators_ptr,
        rel_L_freeTrace_ptr,
        rel_R_freeTrace_ptr,
        duples_hyp,
        bool(config.Verbosity.Info >= config.verbosityLevel),  # verbose
        bitarray.gsm,
    )

    nrels = [nduplesIn[nr_idx] for nr_idx in ret_duples_keep]

    self.discardedIndicators = amlset(
        [i for i in range(self.numIndicators()) if i not in ret_take]
    )

    logInfo(f"Number of indicators after selecting useful {len(ret_take)}")

    return nrels


def reduceIndicators(self, nduplesIn, reversedNameDictionary, singles, verbose=True):
    if not USE_BITARRAYS:
        tr_discardedIndicators = bitarray(self.discardedIndicators)
        tr_discardedIndicators_ptr = tr_discardedIndicators._segment_handle
    elif USE_BITARRAYS:
        tr_discardedIndicators_ptr = self.discardedIndicators._segment_handle

    if not USE_BITARRAYS:
        rel_L_freeTrace_ptr = [nDuple.wL.freeTrace_ba._segment_handle[0] for nDuple in nduplesIn]
        rel_R_freeTrace_ptr = [nDuple.wR.freeTrace_ba._segment_handle[0] for nDuple in nduplesIn]
    elif USE_BITARRAYS:
        rel_L_freeTrace_ptr = [nDuple.wL.freeTrace._segment_handle[0] for nDuple in nduplesIn]
        rel_R_freeTrace_ptr = [nDuple.wR.freeTrace._segment_handle[0] for nDuple in nduplesIn]

    if not USE_BITARRAYS:
        singles_b = bitarray(singles)
        singles_ptr = singles_b._segment_handle
    elif USE_BITARRAYS:
        singles_ptr = singles._segment_handle

    caml.reduceIndicators(
        len(nduplesIn),
        self.numIndicators(),
        tr_discardedIndicators_ptr,
        rel_L_freeTrace_ptr,
        rel_R_freeTrace_ptr,
        singles_ptr,
        bool(config.Verbosity.Info >= config.verbosityLevel),  # verbose
        random.randint(0, 4_294_967_295),
        bitarray.gsm,
    )

    if not USE_BITARRAYS:
        self.discardedIndicators = amlset(tr_discardedIndicators)


def _constantsSegment(term):
    """(segment pointer, owner) for the constants of a term: the owner must stay
    alive while the pointer is used."""
    if USE_FAST_LCSEGMENT and hasattr(term, "_pointer"):
        return caml.LCSegment_getConstants_ptr(term._pointer), term
    constants = getattr(term, "constants", term)  # without chains a term is a set
    if not isinstance(constants, bitarray):
        constants = bitarray(constants)
    return constants._segment_handle[0], constants


def SetFinder_find(setFinder, termOrWt):
    """C version of SetFinder.find: same tree, built in C (setfinder.c)."""
    from ..core import WrappedTerm

    setFinder.useVersion("C")
    if setFinder.cfinder is None:
        setFinder.cfinder = caml.SetFinder_new()
    if isinstance(termOrWt, WrappedTerm):
        wt, term = termOrWt, termOrWt.term
    else:
        wt, term = None, termOrWt
    constants, owner = _constantsSegment(term)
    found = ffi.new("_Bool *")
    index = caml.SetFinder_find(setFinder.cfinder, constants, len(setFinder.wrappedTerms), found, bitarray.gsm)  # fmt:skip
    del owner
    if found[0]:
        return setFinder.wrappedTerms[index], True
    if wt is None:
        wt = WrappedTerm(term)
    setFinder.wrappedTerms.append(wt)
    return wt, False


def SetFinder_delete(setFinder):
    """Free the C tree of a SetFinder."""
    caml.SetFinder_delete(setFinder.cfinder, bitarray.gsm)
    setFinder.cfinder = None


__func_dict = {
    "SetFinder_find": SetFinder_find,
    "freeTraceAll": freeTraceAll,
    "freeTraceAll_B": freeTraceAll_B,
    "traceAll": traceAll,
    "updateTraces": updateTraces,
    "storeTracesOfConstants": storeTracesOfConstants,
    "considerPositiveDuples": considerPositiveDuples,
    "simplifyFromConstants": simplifyFromConstants,
    "updateUnionModelWithSetOfPduples": updateUnionModelWithSetOfPduples,
    "calculateLowerAtomicSegments": calculateLowerAtomicSegments,
    "calculateLowerAtomicSegment": calculateLowerAtomicSegment,
    "crossPositiveDuples": crossPositiveDuples,
    "selectAllUsefulIndicators": selectAllUsefulIndicators,
    "reduceIndicators": reduceIndicators,
}
