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
from ..io import logInfo
from ..core import CSegment, UCSegment
from .amlFastBitarrays import bitarray
from .. import config

from .amlCompiledLibrary import ffi
from .amlCompiledLibrary import lib as caml


class ConstantManager_impl_fast:
    """
    Hold information about the model's constants.
    Establish mapping between indices and embedding constants

    Vars:
    definedWithName (Dict[str:int]) : map from names to internal indices
                                      used by the engine {name -> index}
    embeddingConstants (amlset)     : set with indices created/used
    """

    __slots__ = ("_pointer", "_gsm")

    def __init__(self):
        self._pointer = caml.Cmanager_init()
        self._gsm = bitarray.gsm
        assert self._gsm is not None

    def __del__(self):
        caml.Cmanager_deinit(self._pointer, self._gsm)

    def __getattr__(self, attr):
        if attr == "lastDefConstantOrChain":
            return caml.Cmanager_getLastDefConstantOrChain(self._pointer)
        elif attr == "embeddingConstants":
            return self.getConstantSet()
        elif attr == "definedWithName":
            return {name: c for c, name in self.getReversedNameDictionary().items()}
        raise AttributeError(f"{type(self).__name__} has no attribute {attr!r}")

    def __getstate__(self):
        # Read names
        names_dict_len = caml.Cmanager_getReversedNameDictionaryLength(self._pointer)
        names_dict_keys = ffi.new("int64_t[]", names_dict_len)
        caml.Cmanager_getReversedNameDictionaryKeys(
            names_dict_keys, names_dict_len, self._pointer
        )
        names_dict_values = [
            ffi.string(
                caml.Cmanager_getReversedNameDictionaryValue(self._pointer, key)
            ).decode("utf-8")
            for key in names_dict_keys
        ]

        return {
            "lastDefConstantOrChain": self.lastDefConstantOrChain,
            "embeddingConstants": self.getConstantSet(),
            "name_constants": list(names_dict_keys),
            "name_values": names_dict_values,
        }

    def __setstate__(self, state):
        self._gsm = bitarray.gsm
        assert self._gsm is not None
        self._pointer = caml.Cmanager_init_from(
            state["lastDefConstantOrChain"],
            len(state["name_constants"]),
            state["name_constants"],
            [ffi.new("char[]", bytes(name, "utf-8")) for name in state["name_values"]],
            state["embeddingConstants"]._segment_handle[0],
            self._gsm,
        )

    # TODO
    def __eq__(self, other):
        raise NotImplementedError

    # TODO
    def setNewConstantIndex(self):
        """
        Create a new constant.
        Return the index of the new constant.
        """

        return caml.Cmanager_setNewConstantIndex(self._pointer, self._gsm)

    def setNewConstantIndexWithName(self, name):
        """
        Create a new constant and store its name in 'definedWithName".
        Return the index of the new constant.
        """

        return caml.Cmanager_setNewConstantIndexWithName(
            self._pointer,
            bytes(name, "utf-8"),
            self._gsm,
        )

    def isInChain(self, cindx):
        return False

    def getConstantSet(self):
        """
        Return the indices of all created constants as a CSegment.
        """
        assert CSegment == amlset, "Cmanager not implemented for chains yet"
        ret = CSegment()
        caml.Cmanager_getConstantSet(self._pointer, ret._segment_handle, self._gsm)
        return ret

    def indexOfName(self, name):
        """
        Return the index of the constant or chain named 'name', or None if no
        constant or chain has that name. Looks the name up in C,
        without building definedWithName.
        """
        index = caml.Cmanager_getIndexOfName(self._pointer, bytes(name, "utf-8"))
        return None if index < 0 else index

    def getReversedNameDictionary(self):
        """
        Return a map from constants' indices to constants' names.
        """

        dict_len = caml.Cmanager_getReversedNameDictionaryLength(self._pointer)
        dict_keys = ffi.new("int64_t[]", dict_len)
        caml.Cmanager_getReversedNameDictionaryKeys(dict_keys, dict_len, self._pointer)
        return {
            key: ffi.string(
                caml.Cmanager_getReversedNameDictionaryValue(self._pointer, key)
            ).decode("utf-8")
            for key in dict_keys
        }

    def updateConstantsTo(self, atomization, unionModel, storedPositives, verbose=True):
        """
        Remove unused constants from the ConstantManager.
        Removes constants not present in 'atomization',
        'unionModel', or in 'storedPositives'.
        """

        if CSegment != amlset:
            raise NotImplementedError

        if isinstance(atomization[0].ucs, set):
            atomization_at_ucs = [bitarray(at.ucs) for at in atomization]
            atomization_at_ucs_ptr = [b._segment_handle[0] for b in atomization_at_ucs]  # fmt:skip
            union_model_at_ucs = [bitarray(at.ucs) for at in unionModel]
            union_model_at_ucs_ptr = [b._segment_handle[0] for b in union_model_at_ucs]  # fmt:skip

            stored_positives_lcs = [bitarray(duple.L) for duple in storedPositives] + [bitarray(duple.R) for duple in storedPositives]  # fmt:skip
            stored_positives_lcs_ptr = [b._segment_handle[0] for b in stored_positives_lcs]  # fmt:skip
        elif isinstance(atomization[0].ucs, bitarray):
            atomization_at_ucs_ptr = [at.ucs._segment_handle[0] for at in atomization]  # fmt:skip
            union_model_at_ucs_ptr = [at.ucs._segment_handle[0] for at in unionModel]  # fmt:skip
            stored_positives_lcs = [duple.L for duple in storedPositives] + [duple.R for duple in storedPositives]  # fmt:skip
            stored_positives_lcs_ptr = [b._segment_handle[0] for b in stored_positives_lcs]  # fmt:skip
        else:
            raise NotImplementedError

        assert len(atomization_at_ucs_ptr) == len(atomization)
        assert len(union_model_at_ucs_ptr) == len(unionModel)
        assert len(stored_positives_lcs_ptr) == 2 * len(storedPositives)

        logInfo("Removing unused constants in ConstantManager")
        caml.Cmanager_updateConstantsTo(
            self._pointer,
            atomization_at_ucs_ptr,
            len(atomization_at_ucs_ptr),
            union_model_at_ucs_ptr,
            len(union_model_at_ucs_ptr),
            stored_positives_lcs_ptr,
            len(stored_positives_lcs_ptr),
            verbose,
            self._gsm,
        )


class ConstantManager_impl_wChains_fast:
    """
    Hold information about the model's constants, where some can be chains.
    Establish mapping between indices and embedding constants

    Vars:
    definedWithName (Dict[str:int]) : map from names to internal indices
                                      used by the engine {name -> index}
    embeddingConstants          (amlset)        : set with indices created/used
    constOfChains   (Dict[int:Dict[float:int]]): mapping
                                      {chain index -> {chain value -> constant index}}
    valuesOfConstInChains (Dict[int:Tuple(int, float)]) : mapping
                                     {constant index -> (chain index, chain value)}
    """

    __slots__ = ("_pointer", "_gsm")

    def __init__(self):
        self._pointer = caml.Cmanagerchains_init()
        self._gsm = bitarray.gsm
        assert self._gsm is not None

    def __del__(self):
        caml.Cmanagerchains_deinit(self._pointer, self._gsm)

    class Cmanager_return_valuesOfConstInChains:
        def __init__(self, cmanager):
            self.cmanager = cmanager

        def __getitem__(self, key):
            ret_chain = ffi.new("uint32_t*")
            ret_value = ffi.new("double*")
            ok = caml.Cmanagerchains_valuesOfConstInChains(
                self.cmanager._pointer,
                key,
                ret_chain,
                ret_value,
            )
            if not ok:
                raise ValueError("Unable to retrieve value")
            return [ret_chain[0], ret_value[0]]

        def __iter__(self):
            valuesOfConstInChains_len = caml.Cmanagerchains_valuesOfConstInChains_len(self.cmanager._pointer)  # fmt:skip
            ret_vocic_constant = ffi.new("int64_t[]", valuesOfConstInChains_len)
            caml.Cmanagerchains_valuesOfConstInChains_constants(
                self.cmanager._pointer,
                ret_vocic_constant,
            )
            self.constants = list(ret_vocic_constant)
            return iter(self.constants)

        def items(self):
            valuesOfConstInChains_len = caml.Cmanagerchains_valuesOfConstInChains_len(self.cmanager._pointer)  # fmt:skip
            ret_vocic_constant = ffi.new("int64_t[]", valuesOfConstInChains_len)
            ret_vocic_chain = ffi.new("uint32_t[]", valuesOfConstInChains_len)
            ret_vocic_value = ffi.new("double[]", valuesOfConstInChains_len)
            caml.Cmanagerchains_valuesOfConstInChains_items(
                self.cmanager._pointer,
                ret_vocic_constant,
                ret_vocic_chain,
                ret_vocic_value,
            )
            d = {c: [ch,v] for c,ch,v in zip(ret_vocic_constant,ret_vocic_chain, ret_vocic_value)}  # fmt:skip
            return d.items()


    def __getattr__(self, attr):
        if attr == "lastDefConstantOrChain":
            return caml.Cmanagerchains_getLastDefConstantOrChain(self._pointer)
        elif attr == "static":
            return caml.Cmanagerchains_getStatic(self._pointer)
        elif attr == "embeddingConstants":
            return self.getConstantSet()
        elif attr == "valuesOfConstInChains":
            return self.Cmanager_return_valuesOfConstInChains(self)
        elif attr == "definedWithName":
            return {name: c for c, name in self.getReversedNameDictionary().items()}

        raise AttributeError(f"{type(self).__name__} has no attribute {attr!r}")

    def __setattr__(self, attr, value):
        if attr in ConstantManager_impl_wChains_fast.__slots__:
            object.__setattr__(self, attr, value)
        elif attr == "lastDefConstantOrChain":
            caml.Cmanagerchains_setLastDefConstantOrChain(self._pointer, value)
        elif attr == "definedWithName":
            for name, index in value.items():
                caml.Cmanagerchains_setConstantWithNameAndIndex(
                    self._pointer,
                    bytes(name, "utf-8"),
                    index,
                )
        elif attr == "valuesOfConstInChains":
            if isinstance(value, self.Cmanager_return_valuesOfConstInChains):
                valuesOfConstInChains_len = caml.Cmanagerchains_valuesOfConstInChains_len(value.cmanager._pointer)  # fmt:skip
                ret_vocic_constant = ffi.new("int64_t[]", valuesOfConstInChains_len)
                ret_vocic_chain = ffi.new("uint32_t[]", valuesOfConstInChains_len)
                ret_vocic_value = ffi.new("double[]", valuesOfConstInChains_len)
                caml.Cmanagerchains_valuesOfConstInChains_items(
                    value.cmanager._pointer,
                    ret_vocic_constant,
                    ret_vocic_chain,
                    ret_vocic_value,
                )
                caml.Cmanagerchains_setValuesOfConstInChains_items(
                    self._pointer,
                    valuesOfConstInChains_len,
                    ret_vocic_constant,
                    ret_vocic_chain,
                    ret_vocic_value,
                )
        elif attr == "static":
            caml.Cmanagerchains_setStatic(self._pointer, value)
        elif attr == "embeddingConstants":
            caml.setConstants(self._pointer, value._segment_handle[0], self._gsm)
        else:
            raise AttributeError(attr)

    def __getstate__(self):
        # Read constOfChains
        constOfChains_len = caml.Cmanagerchains_constOfChains_len(self._pointer)
        ret_cof_chain = ffi.new("uint32_t[]", constOfChains_len)
        caml.Cmanagerchains_constOfChains_keys(
            self._pointer,
            ret_cof_chain,
        )

        # Read valuesOfConstInChains
        valuesOfConstInChains_len = caml.Cmanagerchains_valuesOfConstInChains_len(self._pointer)  # fmt:skip
        ret_vocic_constant = ffi.new("int64_t[]", valuesOfConstInChains_len)
        ret_vocic_chain = ffi.new("uint32_t[]", valuesOfConstInChains_len)
        ret_vocic_value = ffi.new("double[]", valuesOfConstInChains_len)
        caml.Cmanagerchains_valuesOfConstInChains_items(
            self._pointer,
            ret_vocic_constant,
            ret_vocic_chain,
            ret_vocic_value,
        )

        # Read names
        names_dict_len = caml.Cmanagerchains_getReversedNameDictionaryLength(
            self._pointer
        )
        names_dict_keys = ffi.new("int64_t[]", names_dict_len)
        caml.Cmanagerchains_getReversedNameDictionaryKeys(
            names_dict_keys, names_dict_len, self._pointer
        )
        names_dict_values = [
            ffi.string(
                caml.Cmanagerchains_getReversedNameDictionaryValue(self._pointer, key)
            ).decode("utf-8")
            for key in names_dict_keys
        ]

        return {
            "lastDefConstantOrChain": self.lastDefConstantOrChain,
            "embeddingConstants": self.getConstantSet().constants,
            "constOfChains_chains": list(ret_cof_chain),
            "valuesOfConstInChains_constant": list(ret_vocic_constant),
            "valuesOfConstInChains_chain": list(ret_vocic_chain),
            "valuesOfConstInChains_value": list(ret_vocic_value),
            "name_constants": list(names_dict_keys),
            "name_values": names_dict_values,
            "static": self.static,
        }

    def __setstate__(self, state):
        self._gsm = bitarray.gsm
        assert self._gsm is not None
        self._pointer = caml.Cmanagerchains_init_from(
            state["lastDefConstantOrChain"],
            len(state["name_constants"]),
            state["name_constants"],
            [ffi.new("char[]", bytes(name, "utf-8")) for name in state["name_values"]],
            len(state["constOfChains_chains"]),
            state["constOfChains_chains"],
            len(state["valuesOfConstInChains_constant"]),
            state["valuesOfConstInChains_constant"],
            state["valuesOfConstInChains_chain"],
            state["valuesOfConstInChains_value"],
            state["embeddingConstants"]._segment_handle[0],
            state["static"],
            self._gsm,
        )

    def __eq__(self, other):
        raise NotImplementedError

    def __repr__(self):
        # Read constOfChains
        constOfChains_len = caml.Cmanagerchains_constOfChains_len(self._pointer)
        ret_cof_chain = ffi.new("uint32_t[]", constOfChains_len)
        caml.Cmanagerchains_constOfChains_keys(
            self._pointer,
            ret_cof_chain,
        )

        # Read valuesOfConstInChains
        valuesOfConstInChains_len = caml.Cmanagerchains_valuesOfConstInChains_len(self._pointer)  # fmt:skip
        ret_vocic_constant = ffi.new("int64_t[]", valuesOfConstInChains_len)
        ret_vocic_chain = ffi.new("uint32_t[]", valuesOfConstInChains_len)
        ret_vocic_value = ffi.new("double[]", valuesOfConstInChains_len)
        caml.Cmanagerchains_valuesOfConstInChains_items(
            self._pointer,
            ret_vocic_constant,
            ret_vocic_chain,
            ret_vocic_value,
        )

        constOfChains = {ch: dict() for ch in ret_cof_chain}
        valuesOfConstInChains = {}
        for k in range(valuesOfConstInChains_len):
            constOfChains[ret_vocic_chain[k]][ret_vocic_value[k]] = ret_vocic_constant[
                k
            ]
            valuesOfConstInChains[ret_vocic_constant[k]] = [
                ret_vocic_chain[k],
                ret_vocic_value[k],
            ]

        # Reverse dictionary
        definedWithName = {
            name: c for c, name in self.getReversedNameDictionary().items()
        }

        return f"{self.lastDefConstantOrChain}, {definedWithName}, {self.embeddingConstants.constants}, {constOfChains}, {valuesOfConstInChains}, {self.static}"

    def setNewChainIndex(self):
        """
        Create a new chain".
        Return the index of the new chain.
        """
        return caml.Cmanagerchains_setNewChainIndex(self._pointer)

    def setNewConstantIndex(self):
        """
        Create a new constant".
        Return the index of the new constant.
        """
        return caml.Cmanagerchains_setNewConstantIndex(self._pointer, self._gsm)

    def setNewConstantIndexWithName(self, name):
        """
        Create a new constant and store its name in 'definedWithName".
        Return the index of the new constant.
        """
        return caml.Cmanagerchains_setNewConstantIndexWithName(
            self._pointer,
            bytes(name, "utf-8"),
            self._gsm,
        )

    def setNewChainIndexWithName(self, name):
        """
        Create a new chain and store its name in 'definedWithName".
        Return the index of the new chain.
        """
        return caml.Cmanagerchains_setNewChainIndexWithName(
            self._pointer,
            bytes(name, "utf-8"),
        )

    def setNewConstantInAChainIndex(self, chain, value):
        """
        Create a new constant in 'chain' with 'value'.
        Update constOfChains and valuesOfConstInChains.
        Return the index of the new constant.
        """
        return caml.Cmanagerchains_setNewConstantInAChainIndex(
            self._pointer,
            chain,
            value,
            self._gsm,
        )

    def isInChain(self, cindx):
        return caml.Cmanagerchains_isInChain(self._pointer, cindx)

    def getCSof(self, chain, value):
        """
        Given a 'chain' and a 'value' return the indices of all constants
        in the same chain whose value is greater or equal than 'value'.
        """
        # TODO Check that we're using bitarrays
        ret = amlset()
        caml.Cmanagerchains_getCSof(
            ret._segment_handle,
            self._pointer,
            chain,
            value,
            self._gsm,
        )
        return amlset(ret)

    def getUCSof(self, cindx):
        """
        Return a new UCSegment representing the constant with index 'cindx',
        with its associated chain and value.
        """
        ret_chain = ffi.new("uint32_t*")
        ret_value = ffi.new("double*")
        found = caml.Cmanagerchains_getUCSof(
            ret_chain,
            ret_value,
            self._pointer,
            cindx,
        )
        if not found:
            raise KeyError(cindx)
        return UCSegment((self, ret_chain[0], ret_value[0], cindx))

    def getConstantInChain(self, chain, value):
        """
        Return the index of the constant associated to 'chain' and 'value'.
        """
        ret = caml.Cmanagerchains_getConstantInChain(
            self._pointer,
            chain,
            value,
        )
        if ret == -1:
            raise KeyError((chain, value))
        return ret

    def getOrSetConstantIndexFromChainAndValue(self, chain, value):
        """
        Return the index of the constant associated to 'chain' and 'value'.
        If it does not exist, create a new constant and return its index.
        """
        return caml.Cmanagerchains_getOrSetConstantIndexFromChainAndValue(
            self._pointer,
            chain,
            value,
            self._gsm,
        )

    def getConstantSet(self):
        """
        Return the indices of all created constants as a CSegment.
        """
        assert CSegment != amlset, "Cmanager not implemented for chains yet"
        ret = CSegment()
        caml.Cmanagerchains_getConstantSet(
            self._pointer,
            ret.constants._segment_handle,
            self._gsm,
        )
        return ret

    def indexOfName(self, name):
        """
        Return the index of the constant or chain named 'name', or None if no
        constant or chain has that name. Looks the name up in C,
        without building definedWithName.
        """
        index = caml.Cmanagerchains_getIndexOfName(self._pointer, bytes(name, "utf-8"))
        return None if index < 0 else index

    def getReversedNameDictionary(self):
        dict_len = caml.Cmanagerchains_getReversedNameDictionaryLength(self._pointer)
        dict_keys = ffi.new("int64_t[]", dict_len)
        caml.Cmanagerchains_getReversedNameDictionaryKeys(
            dict_keys, dict_len, self._pointer
        )
        return {
            key: ffi.string(
                caml.Cmanagerchains_getReversedNameDictionaryValue(self._pointer, key)
            ).decode("utf-8")
            for key in dict_keys
        }

    def updateConstantsTo(self, atomization, unionModel, storedPositives, verbose=True):
        """
        Remove unused constants from the ConstantManager.
        Removes constants not present in 'atomization',
        'unionModel', or in 'storedPositives'.
        """
        if CSegment == amlset:
            raise TypeError

        if not atomization:
            atomization_at_ucs_ptr = []
        elif isinstance(atomization[0].ucs.isolatedConstants, set):
            atomization_at_ucs = [bitarray(at.ucs.getGeneratingConstantSet(self)) for at in atomization]  # fmt:skip
            atomization_at_ucs_ptr = [b._segment_handle[0] for b in atomization_at_ucs]  # fmt:skip
        elif isinstance(atomization[0].ucs.isolatedConstants, bitarray):
            atomization_at_ucs = [at.ucs.getGeneratingConstantSet(self) for at in atomization]  # fmt:skip
            atomization_at_ucs_ptr = [b._segment_handle[0] for b in atomization_at_ucs]  # fmt:skip
        else:
            raise NotImplementedError

        if not unionModel:
            union_model_at_ucs_ptr = []
        elif isinstance(unionModel[0].ucs.isolatedConstants, set):
            union_model_at_ucs = [bitarray(at.ucs.getGeneratingConstantSet(self)) for at in unionModel]  # fmt:skip
            union_model_at_ucs_ptr = [b._segment_handle[0] for b in union_model_at_ucs]  # fmt:skip
        elif isinstance(unionModel[0].ucs.isolatedConstants, bitarray):
            union_model_at_ucs = [at.ucs.getGeneratingConstantSet(self) for at in unionModel]  # fmt:skip
            union_model_at_ucs_ptr = [b._segment_handle[0] for b in union_model_at_ucs]  # fmt:skip
        else:
            raise NotImplementedError

        if not storedPositives:
            stored_positives_lcs_ptr = []
        elif isinstance(storedPositives[0].L.constants, set):
            stored_positives_lcs = [bitarray(duple.L.constants) for duple in storedPositives] + [bitarray(duple.R.constants) for duple in storedPositives]  # fmt:skip
            stored_positives_lcs_ptr = [b._segment_handle[0] for b in stored_positives_lcs]  # fmt:skip
        elif isinstance(storedPositives[0].L.constants, bitarray):
            stored_positives_lcs = [duple.L.constants for duple in storedPositives] + [duple.R.constants for duple in storedPositives]  # fmt:skip
            stored_positives_lcs_ptr = [b._segment_handle[0] for b in stored_positives_lcs]  # fmt:skip
        else:
            raise NotImplementedError

        assert len(atomization_at_ucs_ptr) == len(atomization)
        assert len(union_model_at_ucs_ptr) == len(unionModel)
        assert len(stored_positives_lcs_ptr) == 2 * len(storedPositives)

        logInfo("Removing unused constants in ConstantManager")
        caml.Cmanagerchains_updateConstantsTo(
            self._pointer,
            atomization_at_ucs_ptr,
            len(atomization_at_ucs_ptr),
            union_model_at_ucs_ptr,
            len(union_model_at_ucs_ptr),
            stored_positives_lcs_ptr,
            len(stored_positives_lcs_ptr),
            bool(config.Verbosity.Info >= config.verbosityLevel),
            self._gsm,
        )
