#!/usr/bin/env python3
"""Eis milestone: report có mốc thay đổi (milestone) đọc từ config/milestone.xlsx.

    python main_milestone.py                  # fetch 3 nguồn (chỉ phần mới) -> chart có mốc -> PPTX
    python main_milestone.py --skip-fetch     # chỉ vẽ lại từ dữ liệu đã lưu
    python main_milestone.py --types 24/6

Dùng chung dữ liệu (data/history) và config với Eis report (main.py); file ra
riêng: output/EIS_Milestone_<ngày>.pptx, chart ở output/charts_milestone/.
Thêm / sửa mốc: sửa config/milestone.xlsx (Year | Month | Day | Week | Type | Change content).
"""

import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)  # mọi đường dẫn trong config tính từ thư mục repo

from eis_report.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(product="milestone"))
