from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from iraqi_law_rag.cli import import_uploaded_laws


def main() -> None:
    import_uploaded_laws()


if __name__ == "__main__":
    main()
