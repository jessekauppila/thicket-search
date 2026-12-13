"""Run a best-of-each-niche search from a YAML config. Safe to stop and restart.

    python ml/scripts/run_search.py ml/configs/search_fw6_t2.yaml
    python ml/scripts/run_search.py ml/configs/search_fw6_t2.yaml --hours 0.02 --workers 2

Run it from the top of the repository: the config's own paths (`kit`, `seed_from`) and the
output folder are taken from the folder it is run in. Results go to
ml/artifacts/search/<run name>/ (not tracked in git):
  archive.json   the best design per niche so far, rewritten every round
  log.jsonl      one line per round
Re-running the same config continues from archive.json.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

import yaml

from . import search
from .layouts import LAYOUTS


def _island(args):
    layout_name, seed, seconds, budget, empty_share, elites, doors, kit = args
    return search.run_island(LAYOUTS[layout_name](), seed, seconds, budget, empty_share, elites, doors, kit)


def _measure(args):
    layout_name, genome, budget, doors, kit = args
    return genome, search.evaluate(LAYOUTS[layout_name](), genome, budget, doors, kit)


def main(argv=None) -> None:
    root = Path.cwd()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("config")
    parser.add_argument("--hours", type=float, help="override the config's time limit")
    parser.add_argument("--workers", type=int, help="override the number of worker processes")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    name = config["name"]
    layout_name = config["layout"]
    hours = args.hours if args.hours is not None else float(config.get("hours", 1))
    workers = args.workers or int(config.get("workers") or max(1, (os.cpu_count() or 2) - 2))
    round_seconds = float(config.get("round_seconds", 120))
    budget = int(config.get("budget", 1500))
    empty_share = float(config.get("empty_share", 0.4))
    seed = int(config.get("seed", 1))
    doors = config.get("doors", False)          # true, or "fit": round the key only where its door needs
    # sticks already owned: designs that need fewer new ones score higher and are kept apart
    kit = json.loads((root / config["kit"]).read_text(encoding="utf-8")) if config.get("kit") else None

    layout = LAYOUTS[layout_name]()
    out = root / "ml" / "artifacts" / "search" / name
    out.mkdir(parents=True, exist_ok=True)
    archive_path, log_path = out / "archive.json", out / "log.jsonl"

    archive: dict = {}
    rounds_done = 0
    if archive_path.exists():
        saved = json.loads(archive_path.read_text(encoding="utf-8"))
        if saved.get("layout") != layout_name:
            raise SystemExit(f"{archive_path} is for layout {saved.get('layout')}, not {layout_name}")
        search.merge(archive, [(tuple(e["genome"]), e["metrics"]) for e in saved["designs"]])
        rounds_done = saved.get("rounds", 0)
        print(f"continuing {name}: {len(archive)} niches after {rounds_done} rounds", flush=True)
    elif config.get("seed_from"):
        # start from designs already found, measured again under this layout and these rules
        for source in config["seed_from"]:
            saved = json.loads((root / source).read_text(encoding="utf-8"))
            # measuring is slow for big maps, so it is shared out among the workers
            with Pool(workers) as pool:
                measured = pool.map(_measure, [(layout_name, tuple(g), budget, doors, kit) for g in saved["genomes"]],
                                    chunksize=4)
            kept = [(g, m) for g, m in measured if m is not None]
            search.merge(archive, kept)
            print(f"seeded from {source}: {len(kept)} of {len(saved['genomes'])} hold here", flush=True)

    print(f"{name}: layout {layout_name}, {len(layout.variable)} open cells, {workers} workers, "
          f"{hours} h in rounds of {round_seconds:.0f} s", flush=True)
    deadline = time.time() + hours * 3600
    totals = {"tried": 0, "captive": 0}
    with Pool(workers) as pool:
        while time.time() < deadline:
            seconds = min(round_seconds, max(1.0, deadline - time.time()))
            elites = list(archive.values())
            jobs = [(layout_name, seed * 100003 + rounds_done * 1009 + w, seconds, budget, empty_share, elites, doors, kit)
                    for w in range(workers)]
            results = pool.map(_island, jobs)
            better = sum(search.merge(archive, r["archive"]) for r in results)
            rounds_done += 1
            tried = sum(r["tried"] for r in results)
            captive = sum(r["captive"] for r in results)
            totals["tried"] += tried
            totals["captive"] += captive
            designs = [
                {"genome": list(g), "metrics": m, **layout.as_entry(g)}
                for g, m in sorted(archive.values(), key=lambda e: -e[1]["score"])
            ]
            tmp = archive_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"name": name, "layout": layout_name, "rounds": rounds_done,
                                       "designs": designs}), encoding="utf-8")
            os.replace(tmp, archive_path)
            kinds: dict = {}
            for _g, m in archive.values():
                kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
            line = {"round": rounds_done, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "tried": tried,
                    "captive": captive, "niches": len(archive), "improved": better, "kinds": kinds,
                    "best_score": max((m["score"] for _g, m in archive.values()), default=0),
                    "circuit_niches": sum(1 for _g, m in archive.values() if m["circuits"] > 0)}
            if doors:
                outcomes: dict = {}
                for _g, m in archive.values():
                    outcomes[m["door_outcome"]] = outcomes.get(m["door_outcome"], 0) + 1
                line["doors"] = outcomes
            with log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
            print(json.dumps(line), flush=True)
    print(f"done: {totals['tried']} designs tried, {len(archive)} niches", flush=True)


if __name__ == "__main__":
    main()
