"""Save the best designs of a finished run as one file to send back.

    python ml/scripts/save_contribution.py ml/configs/search_c9_sym5.yaml --by "Your Name"

Reads the run's archive (ml/artifacts/search/<run name>/archive.json) and writes
contributions/<run name>-<your name>.json: the highest-scoring designs with the
few measures that will be checked again when the file is submitted.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
FORMAT = "thicket-contribution/1"
CLAIMED = ("positions", "door_outcome", "keys", "hand_door")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("config")
    parser.add_argument("--by", required=True, help="the name to credit finds to")
    parser.add_argument("--top", type=int, default=300, help="how many designs to keep, best first (default 300)")
    args = parser.parse_args()

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    archive_path = REPO / "ml" / "artifacts" / "search" / config["name"] / "archive.json"
    if not archive_path.exists():
        raise SystemExit(f"no archive at {archive_path}: run the search first")
    archive = json.loads(archive_path.read_text(encoding="utf-8"))
    designs = sorted(archive["designs"], key=lambda e: -e["metrics"]["score"])[:args.top]
    out = {
        "format": FORMAT,
        "found_by": args.by,
        "run": config["name"],
        "config": Path(args.config).name,
        "layout": config["layout"],
        "doors": config.get("doors", False),
        "budget": int(config.get("budget", 1500)),
        "kit": config.get("kit"),
        "rounds": archive.get("rounds", 0),
        "designs_in_archive": len(archive["designs"]),
        "designs": [{"genome": e["genome"], "claims": {k: e["metrics"].get(k) for k in CLAIMED}} for e in designs],
    }
    slug = re.sub(r"[^a-z0-9]+", "-", args.by.lower()).strip("-") or "anon"
    path = REPO / "contributions" / f"{config['name']}-{slug}.json"
    path.write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote {path.relative_to(REPO)}: {len(designs)} of {len(archive['designs'])} designs")
    print("check it with: python ml/scripts/check_contribution.py " + str(path.relative_to(REPO)))


if __name__ == "__main__":
    main()
