"""客户端 1 的 PyInstaller 打包入口。"""
from __future__ import annotations

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    _PROJECT_ROOT = Path(__file__).resolve().parent.parent
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))

from client1.app import main

if __name__ == "__main__":
    main()
