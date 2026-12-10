"""Turning designs into catalog records, and writing them to the database.

`make_record` is pure: it evaluates a design and returns everything the
catalog stores about it. `counts` summarises a batch. `write` puts records in
Postgres; it is the only part that needs a database.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Optional

from . import identity, mechanism
from .design import Design
from .evaluator import CAPTIVE, explore
from .geometry import SYMMETRIES, canonical_form
from .layouts import neck

EVALUATOR_VERSION = "thicket-evaluator-1"

TYPE_CODES = {
    mechanism.LOCKED: "LOC", mechanism.SLIDER: "SLI", mechanism.INDEPENDENT_SLIDERS: "IND",
    mechanism.SEQUENCE: "SEQ", mechanism.INTERLOCKED: "INT", mechanism.CIRCUIT: "CIR",
}

LAYOUT_NAMES = {
    "C6": ("Six-stick", "Classic six-stick burr: 2x2x6 sticks, two along each axis, on a 6x6x6 grid."),
    "C6F": ("Six-stick, fine grid", "The classic layout at double resolution: 4x4x12 sticks on a 12x12x12 grid."),
    "FW6": ("Frame weave", "Six sticks sliding in tunnels through a frame, crossing with one-layer overlaps."),
}


def _long_axis(cells: Iterable) -> int:
    cells = list(cells)
    extent = [max(c[a] for c in cells) - min(c[a] for c in cells) for a in range(3)]
    return extent.index(max(extent))


def variant_letters(n: int) -> str:
    """0 -> a, 25 -> z, 26 -> aa, ..."""
    out = ""
    n += 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(ord("a") + r) + out
    return out


def make_record(design: Design, layout_id: str, budget: int = 4000, stick_slots: Optional[Iterable[str]] = None) -> dict:
    """Evaluate one design and gather its catalog rows."""
    result = explore(design.pieces, budget=budget)
    slots = set(stick_slots) if stick_slots is not None else set(design.labels)
    sticks = []
    for label, piece in zip(design.labels, design.pieces):
        if label not in slots:
            continue
        (form,) = canonical_form([piece], SYMMETRIES)
        sticks.append({
            "slot": label,
            "stick_id": identity.stick_id(piece),
            "stick_handed_id": identity.stick_handed_id(piece),
            "handedness": identity.handedness([piece]),
            "cells": [list(c) for c in form],
            "neck": neck(piece, _long_axis(piece)),
        })
    record: dict[str, Any] = {
        "design_id": design.id,
        "handed_id": design.handed_id,
        "handedness": design.handedness,
        "layout_id": layout_id,
        "status": result.status,
        "document": design.to_dict(),
        "legacy_id": design.meta.get("legacy_id"),
        "empty_cells": next((src["holes"] for src in (design.meta, design.meta.get("metrics") or {},
                                                      design.meta.get("result") or {}) if "holes" in src), None),
        "thinnest_neck": min(s["neck"] for s in sticks) if sticks else None,
        "sticks": sticks,
        "mechanism": None,
    }
    if result.status == CAPTIVE:
        summary = result.summary()
        loops = mechanism.circuits(result)
        record.update(freedom=summary["freedom"], pieces_moving=summary["pieces_moving"],
                      longest_slide=summary["longest_slide"])
        record["mechanism"] = {
            "id": mechanism.mechanism_id(result),
            "map_shape_id": mechanism.map_shape_id(result),
            "movement_type": mechanism.movement_type(result),
            "positions": summary["positions"],
            "step_edges": summary["step_edges"],
            "longest_route_steps": summary["longest_route_steps"],
            "longest_route_moves": summary["longest_route_moves"],
            "circuits": loops,
            "move_circuits": mechanism.move_circuits(result) if loops else 0,
            "summary": {k: summary[k] for k in ("depth_steps", "depth_moves", "dead_ends", "max_degree",
                                                "distinct_moves", "group_moves")},
        }
    return record


def counts(records: Iterable[dict]) -> dict:
    """How many distinct things a batch of records holds."""
    records = list(records)
    captive = [r for r in records if r["mechanism"]]
    by_type: dict[str, int] = {}
    for m in {r["mechanism"]["id"]: r["mechanism"] for r in captive}.values():
        by_type[m["movement_type"]] = by_type.get(m["movement_type"], 0) + 1
    return {
        "entries": len(records),
        "designs": len({r["design_id"] for r in records}),
        "captive_designs": len({r["design_id"] for r in captive}),
        "mechanisms": len({r["mechanism"]["id"] for r in captive}),
        "map_shapes": len({r["mechanism"]["map_shape_id"] for r in captive}),
        "stick_shapes": len({s["stick_id"] for r in records for s in r["sticks"]}),
        "printable_stick_parts": len({s["stick_handed_id"] for r in records for s in r["sticks"]}),
        "mechanisms_by_type": dict(sorted(by_type.items())),
    }


def write(conn, records: Iterable[dict], run_name: str, source: str = "", joints: Optional[dict] = None) -> dict:
    """Insert records, skipping anything already in the catalog. Returns counts of new rows."""
    joints = joints or {}
    new = {"designs": 0, "mechanisms": 0, "sticks": 0}
    with conn.cursor() as cur:
        layout_ids = sorted({r["layout_id"] for r in records})
        for layout_id in layout_ids:
            name, description = LAYOUT_NAMES.get(layout_id, (layout_id, ""))
            cur.execute("INSERT INTO layouts (id, name, description) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                        (layout_id, name, description))
        cur.execute(
            "INSERT INTO search_runs (name, layout_id, source, evaluator_version) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (name) DO UPDATE SET source = EXCLUDED.source RETURNING id",
            (run_name, layout_ids[0] if len(layout_ids) == 1 else None, source, EVALUATOR_VERSION))
        run_id = cur.fetchone()[0]
        for r in records:
            cur.execute("SELECT 1 FROM designs WHERE id = %s", (r["design_id"],))
            if cur.fetchone():
                continue
            code = variant = name = None
            m = r["mechanism"]
            if m:
                cur.execute(
                    "INSERT INTO mechanisms (id, map_shape_id, movement_type, positions, step_edges, "
                    "longest_route_steps, longest_route_moves, circuits, move_circuits, summary) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                    (m["id"], m["map_shape_id"], m["movement_type"], m["positions"], m["step_edges"],
                     m["longest_route_steps"], m["longest_route_moves"], m["circuits"], m["move_circuits"],
                     json.dumps(m["summary"])))
                new["mechanisms"] += cur.rowcount
                cur.execute("SELECT catalog_no FROM mechanism_codes WHERE layout_id = %s AND mechanism_id = %s",
                            (r["layout_id"], m["id"]))
                row = cur.fetchone()
                if row:
                    number = row[0]
                else:
                    cur.execute("SELECT coalesce(max(catalog_no), 0) + 1 FROM mechanism_codes "
                                "WHERE layout_id = %s AND movement_type = %s", (r["layout_id"], m["movement_type"]))
                    number = cur.fetchone()[0]
                    cur.execute("INSERT INTO mechanism_codes (layout_id, mechanism_id, movement_type, catalog_no) "
                                "VALUES (%s, %s, %s, %s)", (r["layout_id"], m["id"], m["movement_type"], number))
                cur.execute("SELECT count(*) FROM designs WHERE layout_id = %s AND mechanism_id = %s",
                            (r["layout_id"], m["id"]))
                variant = variant_letters(cur.fetchone()[0])
                code = f"{r['layout_id']}-{TYPE_CODES[m['movement_type']]}-{number:03d}-{variant}"
                layout_name = LAYOUT_NAMES.get(r["layout_id"], (r["layout_id"], ""))[0]
                plural = "position" if m["positions"] == 1 else "positions"
                name = f"{layout_name} {m['movement_type']}, {m['positions']} {plural}"
            cur.execute(
                "INSERT INTO designs (id, handed_id, handedness, layout_id, status, mechanism_id, code, variant, "
                "descriptive_name, empty_cells, freedom, pieces_moving, longest_slide, thinnest_neck, document, "
                "legacy_id, search_run_id, evaluator_version) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (r["design_id"], r["handed_id"], r["handedness"], r["layout_id"], r["status"],
                 m["id"] if m else None, code, variant, name, r.get("empty_cells"), r.get("freedom"),
                 r.get("pieces_moving"), r.get("longest_slide"), r.get("thinnest_neck"),
                 json.dumps(r["document"]), r.get("legacy_id"), run_id, EVALUATOR_VERSION))
            new["designs"] += 1
            for s in r["sticks"]:
                cur.execute("SELECT 1 FROM sticks WHERE id = %s", (s["stick_id"],))
                if not cur.fetchone():
                    cur.execute("SELECT coalesce(max(catalog_no), 0) + 1 FROM sticks")
                    cur.execute("INSERT INTO sticks (id, catalog_no, cells, cell_count, mirror_symmetric) "
                                "VALUES (%s, %s, %s, %s, %s)",
                                (s["stick_id"], cur.fetchone()[0], json.dumps(s["cells"]), len(s["cells"]),
                                 s["handedness"] == "none"))
                    new["sticks"] += 1
                cur.execute("INSERT INTO design_sticks (design_id, slot, stick_id, stick_handed_id, handedness) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (r["design_id"], s["slot"], s["stick_id"], s["stick_handed_id"], s["handedness"]))
            for j in joints.get(r["design_id"], []):
                cur.execute("INSERT INTO design_joints (design_id, cut_slot, cut_axis, cut_kind, joint_faces, source) "
                            "VALUES (%s, %s, %s, %s, %s, %s)",
                            (r["design_id"], j["cut_slot"], j.get("cut_axis"), j.get("cut_kind"),
                             j.get("joint_faces"), j.get("source", "")))
    return new
