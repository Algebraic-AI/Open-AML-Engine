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

from .. import amlset
from ..core import CSegment
from ..core import UCSegment  # core sets UCSegment before importing this module
from .amlFastBitarrays import bitarray
from .amlFastCmanager import ConstantManager_impl_wChains_fast
from .amlCompiledLibrary import ffi
from .amlCompiledLibrary import lib as caml

if amlset != bitarray:
    raise TypeError("if USE_FAST_LCSEGMENT is True, then USE_BITARRAYS must be True")


class LCSegment_impl_wChains_fast:
    """
    Representation of a lower constant segment, where some can be chains.
    Mainly used to describe terms.
    It needs a constant manager.

    Vars:
    constants (amlset)          : indices of all constants, including
                                  constants for particular values in chains
    chain (List[Tuple(int, float, int)]) : list of tuples with (chain index, value in chain, constant index)
    cmanager  (ConstantManager) : establish connection between indices and embedding
    """

    __slots__ = ["_gsm", "cmanager", "_pointer"]

    def __init__(self, param=None, cmanager=None):
        self.cmanager = cmanager
        self._gsm = bitarray.gsm
        self._pointer = caml.LCSegment_init()

        if (
            isinstance(param, (set, amlset))
            or isinstance(param, list)
            or isinstance(param, tuple)
        ):
            if isinstance(self.cmanager, ConstantManager_impl_wChains_fast):
                # Constants only: one C call does the chain lookups and fills the segment.
                # A (chain, value) pair makes ffi.new raise TypeError: use the loop below.
                items = param if isinstance(param, (list, tuple)) else list(param)
                try:
                    items = ffi.new("int64_t[]", items)
                except TypeError:
                    items = None
                if items is not None:
                    caml.Cmanagerchains_setLCSegmentFromConstants(
                        self.cmanager._pointer,
                        self._pointer,
                        items,
                        len(items),
                        self._gsm,
                    )
                    return

            constants = []
            chains = []
            for p in param:
                if isinstance(p, int):
                    if self.cmanager is None:
                        raise NotImplementedError("cmanager property cannot be None")
                    if self.cmanager.isInChain(p):
                        chain, value = self.cmanager.valuesOfConstInChains[p]
                        chains.append([chain, value, p])
                    constants.append(p)
                else:
                    # we assume here tuple or list
                    if len(p) != 2:
                        raise NotImplementedError("Elements of a chain need to be defined as 2-tuples (chain index, value in chain)")  # fmt:skip

                    c = self.cmanager.getOrSetConstantIndexFromChainAndValue(p[0], p[1])
                    chains.append([p[0], p[1], c])
                    constants.append(c)

            constants.sort()
            constants = amlset(constants)
            chains.sort(key=lambda pair: pair[0])
            chains_len = len(chains)
            chains_id = [c[0] for c in chains]
            chains_value = [c[1] for c in chains]
            chains_constant = [c[2] for c in chains]

            caml.LCSegment_setConstants(
                self._pointer,
                constants._segment_handle[0],
                self._gsm,
            )
            caml.LCSegment_setChains(
                self._pointer,
                chains_len,
                chains_id,
                chains_value,
                chains_constant,
            )

        elif isinstance(param, LCSegment_impl_wChains_fast):
            self.cmanager = param.cmanager
            if param.cmanager.static:
                caml.LCSegment_copy_to(
                    self._pointer,
                    param._pointer,
                    self._gsm,
                )
            else:
                constants = param.constants.copy()
                chains = []
                for chain in param.chains:
                    c = self.cmanager.getOrSetConstantIndexFromChainAndValue(chain[0], chain[1])  # fmt:skip
                    if c != chain[2]:
                        constants.remove(chain[2])
                        constants.add(c)
                    chains.append([chain[0], chain[1], c])
                chains.sort(key=lambda pair: pair[0])
                chains_len = len(chains)
                chains_id = [c[0] for c in chains]
                chains_value = [c[1] for c in chains]
                chains_constant = [c[2] for c in chains]
                caml.LCSegment_setConstants(
                    self._pointer,
                    constants._segment_handle[0],
                    self._gsm,
                )
                caml.LCSegment_setChains(
                    self._pointer,
                    chains_len,
                    chains_id,
                    chains_value,
                    chains_constant,
                )

        elif param is None:
            pass

    def __del__(self):
        caml.LCSegment_deinit(self._pointer, self._gsm)

    def __getattr__(self, attr):
        if attr in LCSegment_impl_wChains_fast.__slots__:
            return object.__getattribute__(self, attr)
        elif attr == "constants":
            ret = bitarray()
            caml.LCSegment_getConstants(
                self._pointer,
                ret._segment_handle,
                self._gsm,
            )
            return ret
        elif attr == "chains":
            return self._getChains()
        raise AttributeError

    def __setattr__(self, attr, value):
        if attr in LCSegment_impl_wChains_fast.__slots__:
            object.__setattr__(self, attr, value)
        elif attr == "chains":
            chains = value.copy()
            chains.sort(key=lambda pair: pair[0])
            chains_len = len(chains)
            chains_id = [c[0] for c in chains]
            chains_value = [c[1] for c in chains]
            chains_constant = [c[2] for c in chains]
            caml.LCSegment_setChains(
                self._pointer,
                chains_len,
                chains_id,
                chains_value,
                chains_constant,
            )
        else:
            raise AttributeError

    def __getstate__(self):
        return {
            "cmanager": self.cmanager,
            "constants": self.constants,
            "chains": self._getChains(),
        }

    def __setstate__(self, state):
        self._gsm = bitarray.gsm
        self.cmanager = state["cmanager"]
        self._pointer = caml.LCSegment_init()
        self._setConstants(state["constants"])
        self.chains = state["chains"]

    def __repr__(self):
        return f"{self.constants} ({self.chains})"

    def _getChainsLen(self):
        return caml.LCSegment_getChains_len(self._pointer)

    def _getChains(self):
        chains_len = self._getChainsLen()
        chain_id = ffi.new("uint32_t[]", chains_len)
        chain_value = ffi.new("double[]", chains_len)
        chain_constant = ffi.new("int64_t[]", chains_len)
        caml.LCSegment_getChains(
            self._pointer,
            chain_id,
            chain_value,
            chain_constant,
        )
        return [[chain_id[k], chain_value[k], chain_constant[k]] for k in range(chains_len)]  # fmt:skip

    def _setConstants(self, constants):
        caml.LCSegment_setConstants(
            self._pointer,
            constants._segment_handle[0],
            self._gsm,
        )

    def copy(self):
        return LCSegment_impl_wChains_fast(self)

    def issubset(self, other):
        assert isinstance(other, LCSegment_impl_wChains_fast)

        if other._getChainsLen() == 0:
            return caml.LCSegment_isSubsetLCSLCS(self._pointer, other._pointer)

        if self._getChainsLen() == 0:
            return caml.LCSegment_isSubsetLCSLCS(self._pointer, other._pointer)

        ret = caml.LCSegment_isSubset(
            self._pointer,
            other._pointer,
            self._gsm,
        )

        return ret

    def __iter__(self):
        return iter(self.constants)

    def __contains__(self, c):
        return caml.LCSegment_contains(self._pointer, c)

    def __sub__(self, other):
        if isinstance(other, LCSegment_impl_wChains_fast):
            ret = CSegment()
            caml.LCSegment_subConstants(
                ret.constants._segment_handle,
                self._pointer,
                other._pointer,
                self._gsm,
            )
            return ret
        elif isinstance(other, CSegment):
            return CSegment(self.constants - other.constants)
        elif isinstance(other, UCSegment):
            return CSegment(self.constants - other.getConstantSet())
        else:
            raise NotImplementedError()

    def __or__(self, other):
        assert isinstance(other, LCSegment_impl_wChains_fast)
        aux = LCSegment_impl_wChains_fast(self)
        aux |= other
        return aux

    def __ior__(self, other):
        assert isinstance(other, LCSegment_impl_wChains_fast)
        caml.LCSegment_ior(
            self._pointer,
            other._pointer,
            self._gsm,
        )
        return self

    def __isub__(self, other):
        raise NotImplementedError()

    def __len__(self):
        ret = caml.LCSegment_getConstants_len(self._pointer)
        return ret

    def __eq__(self, other):
        return self.constants == other.constants

    def __hash__(self):
        return hash(self.constants)
