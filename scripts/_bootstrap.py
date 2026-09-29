"""Cho phép chạy `python scripts/xxx.py` mà không cần cài package.

Tự chuyển thư mục làm việc về gốc repo để mọi đường dẫn trong config đúng,
dù bạn đứng ở đâu khi gọi script.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
for _stream in (sys.stdout, sys.stderr):  # tránh lỗi in tiếng Việt trên cmd Windows
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:
        pass
