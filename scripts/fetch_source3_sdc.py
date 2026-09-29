#!/usr/bin/env python3
"""Nguồn 3: đọc + làm sạch SDC_result.xlsx (sheet SDC_Result).

    python scripts/fetch_source3_sdc.py
    python scripts/fetch_source3_sdc.py --file "D:/path/SDC_result.xlsx"

Kết quả: data/raw/source3_sdc/sdc_result.xlsx
"""
import argparse

import _bootstrap  # noqa: F401

from eis_report.sources.common import DEFAULT_SOURCES_CONFIG, load_sources_config
from eis_report.sources.source3_sdc import fetch_source3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=DEFAULT_SOURCES_CONFIG)
    ap.add_argument("--file", default=None, help="đường dẫn SDC_result.xlsx (mặc định theo config)")
    args = ap.parse_args()
    try:
        fetch_source3(load_sources_config(args.config), args.file)
    except Exception as e:  # noqa: BLE001
        print(f"✗ Nguồn 3 lỗi: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
