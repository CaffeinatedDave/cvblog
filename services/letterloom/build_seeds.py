"""Compile the ordered eligible seed list when packaging the Lambda."""

import sys
from pathlib import Path

from app import seed_candidates


if __name__ == "__main__":
    source = Path(sys.argv[1])
    words = source.read_text(encoding="ascii").splitlines()
    seeds = tuple(seed_candidates(words))
    if not seeds:
        raise SystemExit("No eligible rack seeds in the ENABLE dictionary")
    sys.stdout.write("\n".join(seeds) + "\n")
