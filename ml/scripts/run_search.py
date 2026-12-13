"""Run a best-of-each-niche search from a YAML config. Safe to stop and restart.

    python ml/scripts/run_search.py ml/configs/search_c9_sym5.yaml --hours 0.05 --workers 2

The work is in `thicket.run`; this file only starts it. Run it from the top of the repository.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from thicket.run import main  # noqa: E402

if __name__ == "__main__":
    main()
