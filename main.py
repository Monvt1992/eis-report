#!/usr/bin/env python3
"""Entry point.

    python main.py                  # fetch 3 nguồn (chỉ phần mới) -> join SDC -> chart -> PPTX
    python main.py --skip-fetch     # chỉ vẽ lại report từ dữ liệu đã lưu
    python main.py --legacy --config config/settings.yaml   # luồng report cũ
"""

import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)  # mọi đường dẫn trong config tính từ thư mục repo

from eis_report.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
