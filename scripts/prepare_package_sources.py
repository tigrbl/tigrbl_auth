"""Prepare pure Python dependency sources with their backend's editable metadata."""

import json
from pathlib import Path
import sys
from contextlib import chdir

from poetry.core.masonry.api import prepare_metadata_for_build_editable


def main():
    paths = json.load(sys.stdin)
    site = Path(sys.argv[1])
    for path in paths:
        with chdir(path):
            prepare_metadata_for_build_editable(str(site))
    (site / "tba-local-dependencies.pth").write_text(
        "".join(f"{Path(path) / 'src'}\n" for path in paths), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
