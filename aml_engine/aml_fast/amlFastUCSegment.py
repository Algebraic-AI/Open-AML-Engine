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
from ..core import USE_FAST_LCSEGMENT
from .amlFastBitarrays import bitarray

from .amlCompiledLibrary import ffi
from .amlCompiledLibrary import lib as caml

if amlset != bitarray:
    raise TypeError("if USE_FAST_UCSEGMENT is True, then USE_BITARRAYS must be True")


class UCSegment_impl_wChains_fast:

    __slots__ = ["_gsm", "cmanager", "_pointer"]

    def __init__(self, param):
        self._gsm = bitarray.gsm
        self.cmanager = None

        if isinstance(param, (set, list)):
            isolatedConstants = bitarray(param)
            self._pointer = caml.UCSegment_init_from_constants(
                isolatedConstants._segment_handle[0],
                self._gsm,
            )
        elif isinstance(param, bitarray):
            self._pointer = caml.UCSegment_init_from_constants(
                param._segment_handle[0],
                self._gsm,
            )
        elif isinstance(param, tuple):
            if len(param) != 4:
                raise NotImplementedError()
            (cmanager, ch, value, constant) = param
            self.cmanager = cmanager
            self._pointer = caml.UCSegment_init_from_chain(
                ch,
                value,
                constant,
            )
        elif isinstance(param, UCSegment_impl_wChains_fast):
            self.cmanager = param.cmanager
            self._pointer = caml.UCSegment_copy(
                param._pointer,
                self._gsm,
            )
        else:
            raise NotImplementedError()

    def __del__(self):
        caml.UCSegment_deinit(self._pointer, self._gsm)

    def __repr__(self):
        return f"{self.isolatedConstants} - {self._getChains()}"

    def __getattr__(self, attr):
        if attr == "isolatedConstants":
            ret = bitarray()
            caml.UCSegment_getIsolatedConstants(
                self._pointer,
                ret._segment_handle,
                self._gsm,
            )
            return ret
        elif attr == "chains":
            return self._getChains()

        raise AttributeError

    def __setattr__(self, attr, value):
        if attr in UCSegment_impl_wChains_fast.__slots__:
            object.__setattr__(self, attr, value)
        elif attr == "isolatedConstants":
            assert isinstance(value, bitarray)
            caml.UCSegment_setIsolatedConstants(
                self._pointer,
                value._segment_handle[0],
                self._gsm,
            )
        elif attr == "chains":
            self._setChains(value)
        else:
            raise AttributeError

    def __getstate__(self):
        return {
            "cmanager": self.cmanager,
            "isolatedConstants": self.isolatedConstants,
            "chains": self._getChains(),
        }

    def __setstate__(self, state):
        self._gsm = bitarray.gsm
        self.cmanager = state["cmanager"]
        self._pointer = caml.UCSegment_init_from_constants(
            state["isolatedConstants"]._segment_handle[0],
            self._gsm,
        )
        self._setChains(state["chains"])

    def _getIsolatedConstantsPtr(self):
        return caml.UCSegment_getIsolatedConstants_ptr(self._pointer);

    def _getChainsLen(self):
        return caml.UCSegment_getChains_len(self._pointer)

    def _getChains(self):
        chains_len = self._getChainsLen()
        chain_id = ffi.new("uint32_t[]", chains_len)
        chain_value = ffi.new("double[]", chains_len)
        chain_constant = ffi.new("int64_t[]", chains_len)
        caml.UCSegment_getChains(
            self._pointer,
            chain_id,
            chain_value,
            chain_constant,
        )
        return [
            [chain_id[k], chain_value[k], chain_constant[k]] for k in range(chains_len)
        ]

    def _setChains(self, chains_new):
        chain_id = [ch for ch, _, _ in chains_new]
        chain_value = [v for _, v, _ in chains_new]
        chain_constant = [c for _, _, c in chains_new]
        caml.UCSegment_setChains(
            self._pointer,
            len(chains_new),
            chain_id,
            chain_value,
            chain_constant,
        )

    def getGeneratingConstantSet(self, cmanager):
        if cmanager is not None:
            for c in self.isolatedConstants:
                if cmanager.isInChain(c):
                    raise ValueError()
        constantsInChains = bitarray()
        caml.UCSegment_getConstantsInChains(
            self._pointer,
            constantsInChains._segment_handle,
            self._gsm,
        )
        return self.isolatedConstants | constantsInChains

    def getConstantSet(self):
        if self.cmanager is None:
            if self._getChainsLen() > 0:
                raise ValueError()
            return self.isolatedConstants

        constantSet = bitarray()
        caml.UCSegment_getConstantSet(
            self._pointer,
            self.cmanager._pointer,
            constantSet._segment_handle,
            self._gsm,
        )
        return constantSet

    def isSizeOne(self):
        return self.isolatedConstants.len_upto2() + self._getChainsLen() == 1

    def copy(self):
        return UCSegment_impl_wChains_fast(self)

    def issubset(self, other):
        assert isinstance(other, UCSegment_impl_wChains_fast)

        if other.cmanager is None and not self.cmanager is None:
            other.cmanager = self.cmanager

        if not self.isolatedConstants.issubset(other.isolatedConstants):
            return False

        return caml.UCSegment_isSubset(self._pointer, other._pointer)

    # NOTE checking for CSegment and LCSegment is raising issues
    def isdisjoint(self, other):
        # assert isinstance(other, LCSegment)
        if not USE_FAST_LCSEGMENT:
            if other.cmanager is None and not self.cmanager is None:
                other.cmanager = self.cmanager

            if not self.isolatedConstants.isdisjoint(other.constants):
                return False

            loc = len(other.chains)
            if loc > 0:
                i = 0
                for chain, value, c in self._getChains():
                    if chain < loc and other.chains[chain][0] == chain:
                        i = chain

                    ochain, ovalue, oc = other.chains[i]
                    while ochain < chain:
                        i += 1
                        if i == loc:
                            return True
                        ochain, ovalue, oc = other.chains[i]
                    if chain == ochain:
                        if value <= ovalue:
                            return False

            return True

        elif USE_FAST_LCSEGMENT:
            if other.cmanager is None and not self.cmanager is None:
                other.cmanager = self.cmanager

            return caml.LCSegment_isDisjointUCSLCS(self._pointer, other._pointer);

    def __or__(self, other):
        assert isinstance(other, UCSegment_impl_wChains_fast)
        aux = UCSegment_impl_wChains_fast(self)
        aux |= other
        return aux

    def __ior__(self, other):
        assert isinstance(other, UCSegment_impl_wChains_fast)

        self.isolatedConstants |= other.isolatedConstants

        if self.cmanager is None:
            self.cmanager = other.cmanager

        if other._getChainsLen() > 0:
            caml.UCSegment_or(
                self._pointer,
                other._pointer,
            )

        return self

    # NOTE This could all be done in C when CSegment are moved to C
    # NOTE checking for CSegment and LCSegment is raising issues
    def __and__(self, other):
        assert isinstance(other, CSegment)

        aux = self.isolatedConstants & other.constants
        if self._getChainsLen() > 0:
            otherAsDict = other.getChainDictionary(self.cmanager)
            for chain, value, c in self._getChains():
                if chain in otherAsDict:
                    ucsdict, pairs = otherAsDict[chain]
                    if value in ucsdict:
                        aux |= ucsdict[value]
                    else:
                        auxucs = None
                        for ovalue, ucs in pairs:
                            if value <= ovalue:
                                auxucs = ucs
                            else:
                                break
                        if auxucs is not None:
                            aux |= auxucs

        return aux

    # NOTE checking for CSegment and LCSegment is raising issues
    def __iand__(self, other):
        assert isinstance(other, CSegment)

        self.isolatedConstants &= other.constants
        if self._getChainsLen() > 0:
            raise NotImplementedError()
        return self

    # NOTE checking for CSegment and LCSegment is raising issues
    def __sub__(self, other):
        # assert isinstance(other, LCSegment)

        aux = UCSegment_impl_wChains_fast(self)
        aux -= other
        return aux

    # NOTE This could all be done in C when LCSegment are moved to C
    # NOTE checking for CSegment and LCSegment is raising issues
    def __isub__(self, other):
        # assert isinstance(other, LCSegment)

        self.isolatedConstants -= other.constants

        if len(other.chains) > 0:
            # this code runs only in the ucs substraction of by quotient
            aux = []
            i = 0
            for chain, value, c in self._getChains():
                if i == len(other.chains):
                    aux.append([chain, value, c])
                else:
                    ochain, ovalue, oc = other.chains[i]
                    while ochain < chain:
                        i += 1
                        if i == len(other.chains):
                            aux.append([chain, value, c])
                            break
                        ochain, ovalue, oc = other.chains[i]
                    if chain == ochain:
                        if value > ovalue:
                            aux.append([chain, value, c])
                    elif ochain > chain:
                        aux.append([chain, value, c])

            self._setChains(aux)

        return self

    def __iter__(self):
        constants = self.getConstantSet()
        return iter(constants)

    # NOTE Can this be improved by calling directly to C
    def __contains__(self, c):
        constants = self.getConstantSet()
        return c in constants

    # NOTE Can this be improved by calling directly to C
    def __len__(self):
        constants = self.getConstantSet()
        return len(constants)

    def __hash__(self):
        return hash((self.isolatedConstants, str(self._getChains())))

    def __bool__(self):
        return bool(self._getChainsLen()) or bool(self.isolatedConstants)

    def __eq__(self, other):
        assert isinstance(other, UCSegment_impl_wChains_fast)
        self_constantsInChains = bitarray()
        caml.UCSegment_getConstantsInChains(
            self._pointer,
            self_constantsInChains._segment_handle,
            self._gsm,
        )
        other_constantsInChains = bitarray()
        caml.UCSegment_getConstantsInChains(
            other._pointer,
            other_constantsInChains._segment_handle,
            other._gsm,
            )
        return (self.isolatedConstants == other.isolatedConstants) and (self_constantsInChains == other_constantsInChains)  # fmt:skip
