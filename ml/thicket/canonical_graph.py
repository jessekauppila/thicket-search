"""A canonical form for small vertex-coloured graphs.

Two graphs get the same canonical form exactly when there is a way of matching
their vertices that preserves both the edges and the colours (they are
isomorphic). This is an exact test, unlike a Weisfeiler-Lehman hash, which can
give two different graphs the same value.

Method: refine the colouring until it is stable; if some vertices still share a
colour, pick one of them, give it a colour of its own, and refine again, trying
each choice in turn. Every complete choice gives a numbering of the vertices;
the smallest resulting description is the canonical form. Written from the
standard description of the technique; no code is taken from other software.
"""
from __future__ import annotations

from typing import Hashable, Sequence


class TooSymmetric(RuntimeError):
    """The search for a canonical form exceeded its budget."""


def _rank(values: Sequence) -> list[int]:
    order = {v: i for i, v in enumerate(sorted(set(values)))}
    return [order[v] for v in values]


def _refine(adj: list[list[int]], colour: list[int]) -> list[int]:
    """Split colour classes by the colours of each vertex's neighbours until stable."""
    n_classes = len(set(colour))
    while True:
        signature = [(colour[v], tuple(sorted(colour[u] for u in adj[v]))) for v in range(len(adj))]
        colour = _rank(signature)
        now = len(set(colour))
        if now == n_classes:
            return colour
        n_classes = now


def canonical_form(n: int, edges: Sequence[tuple[int, int]], colours: Sequence[Hashable],
                   max_leaves: int = 20000) -> tuple:
    """Canonical description of a graph with `n` vertices.

    `colours[v]` is any sortable value; vertices may only be matched to vertices
    of the same colour. Returns a tuple that is identical for isomorphic graphs.
    """
    if len(colours) != n:
        raise ValueError("one colour per vertex is required")
    adj: list[list[int]] = [[] for _ in range(n)]
    edge_set = set()
    for a, b in edges:
        if a == b or (min(a, b), max(a, b)) in edge_set:
            continue
        edge_set.add((min(a, b), max(a, b)))
        adj[a].append(b)
        adj[b].append(a)
    palette = sorted(set(colours))
    start = _refine(adj, [palette.index(c) for c in colours])
    leaves = 0
    best: list = [None]

    def search(colour: list[int]) -> None:
        nonlocal leaves
        classes: dict[int, list[int]] = {}
        for v, c in enumerate(colour):
            classes.setdefault(c, []).append(v)
        shared = [(len(vs), c) for c, vs in classes.items() if len(vs) > 1]
        if not shared:
            leaves += 1
            if leaves > max_leaves:
                raise TooSymmetric(f"more than {max_leaves} candidate numberings")
            description = (
                tuple(sorted((min(colour[a], colour[b]), max(colour[a], colour[b])) for a, b in edge_set)),
                tuple(c for _pos, c in sorted((colour[v], palette.index(colours[v])) for v in range(n))),
            )
            if best[0] is None or description < best[0]:
                best[0] = description
            return
        _size, target = min(shared)        # smallest shared class, lowest colour first
        for v in classes[target]:
            # give v a colour of its own, just below its old class
            trial = [2 * c + 1 for c in colour]
            trial[v] -= 1
            search(_refine(adj, _rank(trial)))

    search(start)
    return (n, tuple(palette), best[0])
