"""Write designs as BurrTools puzzle files (.xmpuzzle).

BurrTools is used only as an outside program to check our evaluator against.
This module writes its documented XML file format; it contains no BurrTools
code. A file holds the target shape (all pieces together at home) and each
piece, and asks BurrTools to assemble the pieces into the target.
"""
from __future__ import annotations

from typing import Iterable, Sequence
from xml.sax.saxutils import escape, quoteattr

from .geometry import Cell


def _voxel(cells: Iterable[Cell], name: str) -> str:
    cells = set(cells)
    lo = [min(c[a] for c in cells) for a in range(3)]
    size = [max(c[a] for c in cells) - lo[a] + 1 for a in range(3)]
    text = "".join(
        "#" if (x + lo[0], y + lo[1], z + lo[2]) in cells else "_"
        for z in range(size[2]) for y in range(size[1]) for x in range(size[0])
    )
    return (f'<voxel x="{size[0]}" y="{size[1]}" z="{size[2]}" name={quoteattr(name)} type="0">'
            f'{escape(text)}</voxel>')


def to_xmpuzzle(pieces: Sequence[Iterable[Cell]], labels: Sequence[str] = ()) -> str:
    pieces = [frozenset(tuple(c) for c in p) for p in pieces]
    labels = list(labels) or [f"P{i + 1}" for i in range(len(pieces))]
    result = frozenset().union(*pieces)
    shapes = [_voxel(result, "Result")] + [_voxel(p, n) for p, n in zip(pieces, labels)]
    uses = "".join(f'<shape id="{i + 1}" count="1"/>' for i in range(len(pieces)))
    return (
        '<?xml version="1.0"?>\n<puzzle version="2"><gridType type="0"/><colors/>'
        f'<shapes>{"".join(shapes)}</shapes>'
        f'<problems><problem name="thicket" state="0"><shapes>{uses}</shapes>'
        '<result id="0"/><bitmap/></problem></problems><comment/></puzzle>\n'
    )
