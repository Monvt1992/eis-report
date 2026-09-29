#!/usr/bin/env python3
"""Nguồn 1: query Mix Result (SQL Server) từ đầu năm tới hiện tại, chia file theo Mix.

    python scripts/fetch_source1_mix.py
    python scripts/fetch_source1_mix.py --date-from 2026-01-01 --date-to 2026-09-30

Kết quả: data/raw/source1_mix_result/mix_<Type>_<Mix>.xlsx + mix_ALL.xlsx

Chỉ query phần chưa có: lịch sử lưu ở data/history/ (xem config history).
Thêm --full để bỏ lịch sử và query lại từ đầu.
"""
import argparse

import _bootstrap  # noqa: F401

from eis_report.sources.common import DEFAULT_SOURCES_CONFIG, load_sources_config
from eis_report.sources.source1_mix import fetch_source1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=DEFAULT_SOURCES_CONFIG)
    ap.add_argument("--date-from", default=None, help="YYYY-MM-DD (mặc định theo config: 2026-01-01)")
    ap.add_argument("--date-to", default=None, help="YYYY-MM-DD, tính trọn ngày (mặc định: hiện tại)")
    ap.add_argument("--full", action="store_true",
                    help="bỏ lịch sử đã lưu, query lại toàn bộ khoảng thời gian")
    args = ap.parse_args()
    try:
        fetch_source1(load_sources_config(args.config), args.date_from, args.date_to, full=args.full)
    except Exception as e:  # noqa: BLE001
        print(f"✗ Nguồn 1 lỗi: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
