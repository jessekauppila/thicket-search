"""Check a contribution file by measuring its designs again.

    python ml/scripts/check_contribution.py contributions/<file>.json

Every design must be well formed for its layout: the right number of choices,
each cell given to a stick that passes through it or left empty, every stick
in one piece. Then designs are measured again from nothing (all of them, or a
random `--sample` if there are more) and must come out captive with the
positions, door outcome, number of keys and route length the file claims.
Nothing in the file is taken on trust. Exits with an error if any check fails.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml"))

from thicket import search  # noqa: E402
from thicket.layouts import EMPTY, LAYOUTS  # noqa: E402

FORMAT = "thicket-contribution/1"


def _measure(args):
    layout_name, genome, budget, doors, kit = args
    return search.evaluate(LAYOUTS[layout_name](), tuple(genome), budget, doors, kit)


def check(path: Path, sample: int, workers: int) -> list[str]:
    """Problems found in one file; an empty list means it holds up."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"cannot be read as JSON: {error}"]
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return [f"format is not {FORMAT}"]
    if not str(data.get("found_by", "")).strip():
        return ["found_by is empty"]
    if data.get("layout") not in LAYOUTS:
        return [f"unknown layout {data.get('layout')!r}"]
    doors, budget = data.get("doors", False), data.get("budget", 1500)
    if doors not in (False, True, search.FIT, search.FIT_KEYS):
        return [f"unknown doors setting {doors!r}"]
    if not isinstance(budget, int) or not 1 <= budget <= 4000:
        return ["budget must be a whole number from 1 to 4000"]
    kit = None
    if data.get("kit"):
        kit_path = (REPO / str(data["kit"])).resolve()
        if REPO / "ml" / "configs" not in kit_path.parents or not kit_path.exists():
            return ["kit must name a file in ml/configs"]
        kit = json.loads(kit_path.read_text(encoding="utf-8"))
    designs = data.get("designs")
    if not isinstance(designs, list) or not designs:
        return ["no designs"]
    if len(designs) > 2000:
        return ["more than 2000 designs: send the best ones"]

    layout = LAYOUTS[data["layout"]]()
    problems = []
    seen = set()
    for n, entry in enumerate(designs):
        genome = entry.get("genome") if isinstance(entry, dict) else None
        if (not isinstance(genome, list) or len(genome) != len(layout.variable)
                or any(not isinstance(g, int) or isinstance(g, bool) for g in genome)):
            problems.append(f"design {n}: not a list of {len(layout.variable)} whole numbers")
        elif any(g != EMPTY and g not in owners for g, (_cell, owners) in zip(genome, layout.variable)):
            problems.append(f"design {n}: gives a cell to a stick that does not pass through it")
        elif not layout.valid(layout.build(genome)):
            problems.append(f"design {n}: a stick is in pieces or too thin")
        elif tuple(genome) in seen:
            problems.append(f"design {n}: the same design twice")
        else:
            seen.add(tuple(genome))
    if problems:
        return problems[:20]

    picked = list(range(len(designs)))
    if len(picked) > sample:
        picked = sorted(random.Random(len(designs)).sample(picked, sample))
    jobs = [(data["layout"], designs[n]["genome"], budget, doors, kit) for n in picked]
    with Pool(workers) as pool:
        measured = pool.map(_measure, jobs, chunksize=2)
    for n, m in zip(picked, measured):
        if m is None:
            problems.append(f"design {n}: not captive within {budget} positions")
            continue
        for key, claimed in (designs[n].get("claims") or {}).items():
            if claimed is not None and m.get(key) != claimed:
                problems.append(f"design {n}: {key} is {m.get(key)!r}, the file says {claimed!r}")

    known = set()
    for saved in sorted((REPO / "ml" / "results" / "search").glob("*.json")):
        held = json.loads(saved.read_text(encoding="utf-8"))
        if held.get("layout") == data["layout"]:
            known.update(tuple(g) for g in held["genomes"])
    new = sum(1 for g in seen if g not in known)
    print(f"{path.name}: {len(designs)} designs by {data['found_by']}, {len(picked)} measured again, "
          f"{new} not among the saved results (turned or mirrored copies are not recognised)")
    return problems[:20]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--sample", type=int, default=200, help="most designs to measure again per file")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    failed = False
    for name in args.files:
        problems = check(Path(name), args.sample, args.workers)
        for line in problems:
            print(f"{name}: {line}")
        failed = failed or bool(problems)
    if failed:
        raise SystemExit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
