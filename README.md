# Thicket search

A computer search for sliding-stick toys: knots of notched sticks that slide against one another, hold
themselves together with no frame, and hide a stick that can make a quarter turn. Turning it opens the toy or
leads to arrangements sliding alone never reaches.

The toys can be seen moving, each beside the map of everywhere it can go, at
https://thicket-iota.vercel.app. This repository is the search behind them. You can run it on your own
machine and send back what it finds.

Nothing here has been printed and tested by hand yet. Every claim about a toy is a claim about the computer's
model of it; `docs/how-the-search-works.md` says what that model covers and what it leaves out.

## Run a search

It needs Python 3.12 and nothing else of note.

    python -m venv ml/.venv
    ml/.venv/bin/pip install -r ml/requirements.txt
    ml/.venv/bin/python ml/scripts/run_search.py ml/configs/search_c9_keys_1.yaml --hours 1 --workers 4

On Windows the interpreter is `ml\.venv\Scripts\python.exe`. Use one worker fewer than your machine has
cores. A run can be stopped and started again; it carries on from `ml/artifacts/search/<run name>/`. Each
round prints one line: designs tried, how many were captive, how many kinds of toy are held so far.

The configs in `ml/configs/` are the runs already made. Each starts from earlier results (`seed_from`), so
your run begins where the last one stopped and looks further. To look somewhere new, copy a config, give it a
new `name` and change the `seed`.

## Send back what you find

    ml/.venv/bin/python ml/scripts/save_contribution.py ml/configs/search_c9_keys_1.yaml --by "Your Name"
    ml/.venv/bin/python ml/scripts/check_contribution.py contributions/<the file it wrote>

Then open a pull request that adds that one file. See `CONTRIBUTING.md`.

## What is here

    docs/how-the-search-works.md   the maths, in plain terms
    CONCEPTS.md                    the vocabulary
    ml/thicket/                    the search: positions, maps, turning keys, IDs, the archive
    ml/scripts/                    run a search, save and check a contribution
    ml/configs/                    one file per run
    ml/results/search/             the designs kept by each run so far
    ml/tests/                      checks against known puzzles and against BurrTools
    contributions/                 results sent in by other people
    docs/research/                 data from the first prototype, kept because the tests read it

## Use it from other code

The package installs straight from this repository, and needs nothing beyond PyYAML:

    pip install "thicket-search @ git+https://github.com/jessekauppila/thicket-search"

Then `from thicket import search, evaluator` and so on. `python -m thicket.run <config>` runs a search
from whatever folder holds the configs.

## Checked against BurrTools

BurrTools is the standard program for burr puzzles. It was run as a separate program on our own designs and
its answers are stored in `ml/tests/data/burrtools_oracle.json`; the tests compare ours with them. No
BurrTools code is in this repository.

## Licence

MIT. See `LICENSE`.
