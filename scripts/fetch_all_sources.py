#!/usr/bin/env python3
"""Chạy lần lượt cả 3 nguồn; nguồn nào lỗi thì báo lỗi rồi chạy tiếp nguồn sau.

    python scripts/fetch_all_sources.py
"""
import argparse

import _bootstrap  # noqa: F401

from eis_report.sources.common import DEFAULT_SOURCES_CONFIG, load_sources_config
from eis_report.sources.source1_mix import fetch_source1
from eis_report.sources.source2_production import fetch_source2
from eis_report.sources.source3_sdc import fetch_source3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=DEFAULT_SOURCES_CONFIG)
    ap.add_argument("--date-from", default=None)
    ap.add_argument("--date-to", default=None)
    ap.add_argument("--full", action="store_true",
                    help="bỏ lịch sử đã lưu, query lại toàn bộ khoảng thời gian")
    args = ap.parse_args()
    cfg = load_sources_config(args.config)
    jobs = [
        ("Nguồn 1 (Mix Result)", lambda: fetch_source1(cfg, args.date_from, args.date_to, full=args.full)),
        ("Nguồn 2 (Production QM3)", lambda: fetch_source2(cfg, args.date_from, args.date_to, full=args.full)),
        ("Nguồn 3 (SDC Excel)", lambda: fetch_source3(cfg)),
    ]
    failed = []
    for name, job in jobs:
        print(f"\n########## {name} ##########")
        try:
            job()
        except Exception as e:  # noqa: BLE001
            print(f"✗ {name} lỗi: {type(e).__name__}: {e}")
            failed.append(name)
    print("\nKết quả:", "OK cả 3 nguồn" if not failed else f"lỗi ở {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
