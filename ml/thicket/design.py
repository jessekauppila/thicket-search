"""The design format: a layout-agnostic set of pieces on the cubic grid.

On disk a design is JSON:

    {
      "format": "thicket-design/1",
      "layout": "C6",
      "pieces": [{"label": "Z1", "cells": [[1, 2, 0], ...]}, ...],
      "meta": {"anything": "not part of identity"}
    }

Only the cells matter for identity. `layout`, piece labels and `meta` are
labels: changing them never changes an ID.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import identity
from .geometry import Cell, is_connected

FORMAT = "thicket-design/1"


class DesignError(ValueError):
    """The pieces do not form a valid design."""


@dataclass(frozen=True)
class Design:
    pieces: tuple[frozenset, ...]
    labels: tuple[str, ...] = ()
    layout: str = ""
    meta: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    def __post_init__(self) -> None:
        pieces = tuple(frozenset(tuple(int(v) for v in c) for c in p) for p in self.pieces)
        object.__setattr__(self, "pieces", pieces)
        labels = tuple(self.labels) or tuple(f"P{i + 1}" for i in range(len(pieces)))
        object.__setattr__(self, "labels", labels)
        self._validate()

    def _validate(self) -> None:
        if not self.pieces:
            raise DesignError("a design needs at least one piece")
        if len(self.labels) != len(self.pieces):
            raise DesignError("one label per piece is required")
        if len(set(self.labels)) != len(self.labels):
            raise DesignError("piece labels must be unique")
        seen: dict[Cell, str] = {}
        for label, piece in zip(self.labels, self.pieces):
            if not piece:
                raise DesignError(f"piece {label} is empty")
            if any(len(c) != 3 for c in piece):
                raise DesignError(f"piece {label} has a cell that is not (x, y, z)")
            if not is_connected(piece):
                raise DesignError(f"piece {label} is not one connected solid")
            for c in piece:
                if c in seen:
                    raise DesignError(f"pieces {seen[c]} and {label} overlap at {c}")
                seen[c] = label

    # identity -------------------------------------------------------------
    @property
    def id(self) -> str:
        return identity.design_id(self.pieces)

    @property
    def handed_id(self) -> str:
        return identity.design_handed_id(self.pieces)

    @property
    def handedness(self) -> str:
        return identity.handedness(self.pieces)

    def stick_ids(self) -> dict[str, str]:
        """Stick ID for each piece, keyed by piece label."""
        return {label: identity.stick_id(p) for label, p in zip(self.labels, self.pieces)}

    def stick_handed_ids(self) -> dict[str, str]:
        return {label: identity.stick_handed_id(p) for label, p in zip(self.labels, self.pieces)}

    # input and output -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "layout": self.layout,
            "pieces": [
                {"label": label, "cells": [list(c) for c in sorted(piece)]}
                for label, piece in zip(self.labels, self.pieces)
            ],
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Design":
        if data.get("format") != FORMAT:
            raise DesignError(f"expected format {FORMAT!r}, got {data.get('format')!r}")
        entries = data.get("pieces") or []
        return cls(
            pieces=tuple(frozenset(tuple(c) for c in e["cells"]) for e in entries),
            labels=tuple(e["label"] for e in entries),
            layout=data.get("layout", ""),
            meta=dict(data.get("meta") or {}),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Design":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def from_prototype(entry: dict[str, Any], layout: str = "C6") -> Design:
    """Convert one entry of the research prototype's JSON (shortlists, archives).

    Those entries hold `pieces` keyed by slot name; everything else is kept in
    `meta`, including the prototype's old `id` as `legacy_id`.
    """
    slots = entry["pieces"]
    meta = {k: v for k, v in entry.items() if k not in ("pieces", "id")}
    if "id" in entry:
        meta["legacy_id"] = entry["id"]
    return Design(
        pieces=tuple(frozenset(tuple(c) for c in cells) for cells in slots.values()),
        labels=tuple(slots.keys()),
        layout=layout,
        meta=meta,
    )


def load_prototype_file(path: str | Path, layout: str = "C6") -> list[Design]:
    entries: Iterable[dict[str, Any]] = json.loads(Path(path).read_text(encoding="utf-8"))
    return [from_prototype(e, layout) for e in entries]
