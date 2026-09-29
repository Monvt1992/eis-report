#!/usr/bin/env python3
"""Nguồn 2: query dữ liệu sản xuất (Oracle QM3), operation 4020, chia file theo FB.

    python scripts/fetch_source2_production.py --discover   # dò tên bảng/cột QM3 (lần đầu)
    python scripts/fetch_source2_production.py              # lấy dữ liệu
    python scripts/fetch_source2_production.py --fb 0320800353 --date-from 2026-09-01

Kết quả: data/raw/source2_production/production_<Type>_<FB>_op4020.xlsx
"""
import argparse

import _bootstrap  # noqa: F401

from eis_report.sources.common import DEFAULT_SOURCES_CONFIG, load_sources_config
from eis_report.sources.source2_production import discover_schema, fetch_source2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=DEFAULT_SOURCES_CONFIG)
    ap.add_argument("--date-from", default=None)
    ap.add_argument("--date-to", default=None)
    ap.add_argument("--fb", nargs="*", default=None, help="chỉ lấy các mã FB này (mặc định: tất cả trong mapping)")
    ap.add_argument("--discover", action="store_true", help="chỉ dò schema QM3, không lấy dữ liệu")
    args = ap.parse_args()
    cfg = load_sources_config(args.config)
    try:
        if args.discover:
            discover_schema(cfg)
        else:
            fetch_source2(cfg, args.date_from, args.date_to, only_fb=args.fb)
    except Exception as e:  # noqa: BLE001
        print(f"✗ Nguồn 2 lỗi: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
