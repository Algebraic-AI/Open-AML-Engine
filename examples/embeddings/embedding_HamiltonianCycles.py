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


from aml_engine.amldl import (
    ADD,
    C,
    CV,
    Descriptor,
    EXC,
    F,
    HEADER,
    INC,
    M,
    R,
    T,
    S,
)

_i = 1


def embedding(adjacency):

    useZ = True
    useLoopId = True
    nodeImpliesId = True
    # nodeImpliesId adds idi <= Vi for each node i. With T the right-hand side of
    #   the negative duple of node i, idi !<= T then implies Vi !<= T (if Vi <= T,
    #   then idi <= Vi <= T), so the negative duples for the Vi are not needed.
    #   This reduces the negative duples to about 1/2: v + 1 instead of the
    #   2v + 1 of the paper (v = number of nodes).
    #   To run the embedding as in the paper, set nodeImpliesId = False.

    if nodeImpliesId and not useLoopId:
        raise ValueError("nodeImpliesId=True requires useLoopId=True")

    nVertices = len(adjacency)
    VToEdges = [None]*nVertices
    for v in range(0, nVertices):
        VToEdges[v] = []

    ex = 0
    for v in range(0, nVertices):
        for vv in range(0, v):
            if adjacency[v][vv] ==  1:
                VToEdges[v].append(ex)
                VToEdges[vv].append(ex)
                ex += 1
    nEdges = ex

    DESC = Descriptor()
    with DESC as theEmbedding:
        if HEADER("graph embedding"):
            CV("V", nVertices)
            if useLoopId:
                CV("id", nVertices)
            CV("E", nEdges)
            CV("nE", nEdges)
            if useZ:
                CV("Z", nEdges)
            CV("g", nEdges)
            CV("h", nEdges)
            C("P")
            C("WRONGPATH")

        Qvars = M("V", "E", "P")
        CX = M("g", "h")


        theEmbedding.REGION = 1

        # Graph topology
        ex = 0
        for v in range(0, nVertices):
            for vv in range(0, v):
                if adjacency[v][vv] ==  1:
                    ADD(INC(
                            M(F("V", v), F("V", vv)),
                            F("E", ex)
                    ))
                    ex += 1

        # Negative duples (required): node i, and its path id, can only come from the
        #   edges incident to i, not from anything else: Vi !<= T and idi !<= T, with
        #   T = the other nodes + every nE + the edges not incident to i.
        #   Without nodeImpliesId, T also has the other ids and both duples are added
        #   (paper, Appendix F). With nodeImpliesId only idi !<= T is added: it implies
        #   Vi !<= T, and the other ids are not needed in T since idj <= Vj.
        for v in range(0, nVertices):
            edges = VToEdges[v]
            term = R("V", F("V", v))
            term = M(term, "nE")
            if useLoopId and not nodeImpliesId:
                term = M(term, R("id", F("id", v)))
            for e in range(0, nEdges):
                if not e in set(edges):
                    term = M(term, F("E", e))

            if useLoopId:
                ADD(EXC(F("id", v), term))

            if not (useLoopId and nodeImpliesId):
                ADD(EXC(F("V", v), term))

        # Transfer the same ID along the vertexes of a connected path
        if useLoopId:
            ex = 0
            for v in range(0, nVertices):
                if nodeImpliesId:
                    ADD(INC(F("id", v), F("V", v)))
                for vv in range(0, v):
                    if adjacency[v][vv] ==  1:
                        ADD(INC(F("id", v), M(F("id", vv), F("E", ex))))
                        ADD(INC(F("id", vv), M(F("id", v), F("E", ex))))
                        ex += 1
            # P + idi = idj + P for every two nodes i, j. Written as a cycle,
            #   id0 <= id1 + P, id1 <= id2 + P, ..., id(v-1) <= id0 + P: v duples
            #   instead of v(v - 1). Any pair follows along the cycle, since P + P = P.
            for v in range(0, nVertices):
                ADD(INC(F("id", v), M(F("id", (v + 1) % nVertices), "P")))

        ADD(INC("V", "P"))

        if useZ:
            ADD(INC(T("Z", _i), M(T("E", _i), T("nE", _i))))
            ADD(INC("Z", "P"))
            ADD(INC("P", "Z"))
        else:
            ADD(INC("P", M("E", "nE")))

        ADD(EXC("WRONGPATH", "P"))


        # Each node has exactly two edges in the cycle
        for v in range(0, nVertices):
            edges = VToEdges[v]
            # Degree 2: both edges are in the cycle (Ek = Zk)
            if len(edges) == 2:
                ledges = list(edges)
                if useZ:
                    ADD(INC(F("E", ledges[0]), F("Z", ledges[0])))
                    ADD(INC(F("Z", ledges[0]), F("E", ledges[0])))
                    ADD(INC(F("E", ledges[1]), F("Z", ledges[1])))
                    ADD(INC(F("Z", ledges[1]), F("E", ledges[1])))
                else:
                    ADD(INC(F("E", ledges[0]), "P"))
                    ADD(INC(F("E", ledges[1]), "P"))
            elif len(edges) == 1:
                raise ValueError("This node with one edge cannot be part of a cycle")
            # Two edges of the node are in the cycle iff its other edges are out:
            #   (other nEk) + P = Ey + Ez + P   (skipped for degree 2, handled above)
            for e1 in edges:
                for e2 in edges:
                    if e2 > e1:
                        term = None
                        for e3 in edges:
                            if e3 != e1 and e3 != e2:
                                if term is None:
                                    term = F("nE", e3)
                                else:
                                    term = M(term, F("nE", e3))

                        if term is None:
                            continue

                        ADD(INC(
                            term,
                            M(F("E", e1), F("E", e2), "P")
                        ))

                        ADD(INC(
                            M(F("E", e1), F("E", e2)),
                            M(term, "P")
                        ))

        # do not take edge and empty at the same time
        for e in range(0, nEdges):
            ADD(INC(
                    "WRONGPATH",
                    M(F("E", e), F("nE", e), "P")
            ))

        # Make the embedding explicit
        if True:
            for e in range(0, nEdges):
                if useZ:
                    ADD(INC(F("E", e), M(F("Z", e), F("g", e))))
                    ADD(INC(F("Z", e), M(F("E", e), F("g", e))))

                    ADD(INC(F("nE", e), M(F("Z", e), F("h", e))))
                    ADD(INC(F("Z", e), M(F("nE", e), F("h", e))))
                else:
                    ADD(INC(F("E", e), M("P", F("g", e))))
                    ADD(INC(F("nE", e), M("P", F("h", e))))

        # return DESC, CX, Qvars
        return {
            "descriptor": DESC,
            "constants": [el.const for el in F("constants pending transfer to algebra").r],  # fmt:skip
            "constantsNames": [el.key for el in F("constants pending transfer to algebra").r],  # fmt:skip
            "positiveDuples": [(el.rl_L.s, el.rl_R.s, el.region, el.treatAsHypothesis) for el in F("inclusions").r],  # fmt:skip
            "negativeDuples": [(el.rl_L.s, el.rl_R.s, el.region, el.treatAsHypothesis) for el in F("exclusions").r],  # fmt:skip
            "contextConstants": S(CX).s,
            "PConstants": S(F("P")).s,
            "WrongConstants": S(F("WRONGPATH")).s,
            "EConstants": [el.const for el in F("E").v],
            "nEConstants": [el.const for el in F("nE").v],
            }
