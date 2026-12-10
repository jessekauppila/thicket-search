"""Compare our evaluator with BurrTools on a set of designs and record the result.

BurrTools is run as an outside program (its command-line solver, burrTxt). It
is GPL software: nothing from it is copied into this repository. Only the
numbers it reports are recorded, in ml/tests/data/burrtools_oracle.json, so
that CI can check our evaluator against them without BurrTools installed.

Needs a `burrTxt` binary. The simplest way is a container image; see
docs/solutions/tooling/burrtools-as-an-outside-oracle.md.

    python ml/scripts/burrtools_compare.py --docker-image burrtools-src
    python ml/scripts/burrtools_compare.py --burrtxt /path/to/burrTxt
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml"))

from thicket.burrtools_io import to_xmpuzzle  # noqa: E402

RESEARCH = REPO / "docs" / "research" / "prototype"
OUT = REPO / "ml" / "tests" / "data" / "burrtools_oracle.json"


def pick_designs(seed: int = 7) -> list[dict]:
    """Our own six-stick designs: escaping, captive, and the ones the prototype could not settle."""
    rng = random.Random(seed)
    sample = json.loads((RESEARCH / "archives" / "stage_a_random_sample.json").read_text(encoding="utf-8"))
    chosen = []
    for holes in (3, 4, 5, 6, 8, 10):
        pool = [e for e in sample if e["result"]["holes"] == holes and e["result"]["status"] == "escapes"]
        for k, e in enumerate(rng.sample(pool, 10)):
            chosen.append({"name": f"escapes-h{holes}-{k}", "pieces": e["pieces"]})
    for k, e in enumerate(e for e in sample if e["result"]["status"] == "loose"):
        chosen.append({"name": f"unsettled-{k}", "pieces": e["pieces"]})
    moving = [e for e in sample if e["result"]["status"] == "captive" and e["result"]["N"] > 1]
    for k, e in enumerate(rng.sample(moving, 10)):
        chosen.append({"name": f"captive-moving-{k}", "pieces": e["pieces"]})
    for e in json.loads((RESEARCH / "captive_shortlist.json").read_text(encoding="utf-8")):
        chosen.append({"name": f"shortlist-{e['name']}", "pieces": e["pieces"]})
    return chosen


def run_burrtxt(command: list[str], folder: Path, name: str, timeout: int) -> dict:
    try:
        done = subprocess.run(command + [f"{name}.xmpuzzle"], capture_output=True, text=True,
                              timeout=timeout, cwd=folder)
    except subprocess.TimeoutExpired:
        return {"error": "timeout"}
    text = done.stdout + done.stderr
    summary = re.search(r"(\d+) assemblies and (\d+) solutions", text)
    if not summary:
        return {"error": text[-300:]}
    levels = [[int(n) for n in m.split(".")] for m in re.findall(r"^level: ([\d.]+)", text, re.M)]
    return {"assemblies": int(summary.group(1)), "solutions": int(summary.group(2)), "levels": levels}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--docker-image")
    parser.add_argument("--burrtxt")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    if not (args.docker_image or args.burrtxt):
        parser.error("give --docker-image or --burrtxt")

    designs = pick_designs()
    with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
        folder = Path(tmp)
        for d in designs:
            (folder / f"{d['name']}.xmpuzzle").write_text(
                to_xmpuzzle(list(d["pieces"].values()), list(d["pieces"])), encoding="utf-8")
        if args.docker_image:
            command = ["docker", "run", "--rm", "-v", f"{folder}:/puz:ro", "-w", "/puz",
                       args.docker_image, "/src/build/burrTxt", "-d"]
        else:
            command = [args.burrtxt, "-d"]
        for d in designs:
            d["burrtools"] = run_burrtxt(command, folder, d["name"], args.timeout)
            print(d["name"], d["burrtools"], flush=True)
    version = ""
    if args.docker_image:
        version = subprocess.run(["docker", "run", "--rm", args.docker_image, "git", "-C", "/src", "log", "-1",
                                  "--format=%h %cd"], capture_output=True, text=True).stdout.strip()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "source": "BurrTools burrTxt -d, run as an outside program on our own designs",
        "burrtools_version": version,
        "designs": designs,
    }, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
