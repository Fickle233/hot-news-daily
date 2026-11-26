#!/usr/bin/env python3
"""全球热点日报 —— 一键入口。

    python main.py --dry-run
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hotnews.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
