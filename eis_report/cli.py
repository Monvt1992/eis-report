"""Command-line entry point.

Hai bản dùng chung dữ liệu, chạy độc lập:

    python main.py                      # Eis report: fetch (chỉ phần mới) -> join SDC -> chart -> PPTX
    python main_milestone.py            # Eis milestone: như trên + mốc từ config/milestone.xlsx
    python main.py --skip-fetch         # chỉ vẽ lại report từ dữ liệu đã có trong data/history
    python main.py --types 24/6 30/12   # chỉ một số loại hàng
    python main.py --full               # query lại từ đầu (bỏ lịch sử) rồi vẽ report

Luồng cũ (report từ 3 file Excel có sẵn, trước v0.4):

    python main.py --legacy --config config/settings.yaml
    python main.py --legacy --demo
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

NEW_CONFIG = "config/data_sources.yaml"


def _run_legacy(args: argparse.Namespace) -> int:
    from .config import load_config
    from .pipeline import run

    config_path = None if args.demo else (args.config or "config/settings.yaml")
    if not args.demo and not Path(config_path).exists():
        print(f"[!] Không thấy config {config_path}", file=sys.stderr)
        return 2
    try:
        run(load_config(config_path))
    except Exception as exc:  # noqa: BLE001
        print(f"[!] Failed to generate report: {exc}", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0


def ask_use_special(args: argparse.Namespace, cfg: dict) -> bool:
    """Hỏi có đọc thêm dữ liệu special không. --special / --no-special bỏ qua câu hỏi.

    Không có người trả lời (chạy theo lịch, chuyển hướng input) -> mặc định "không".
    """
    if args.special is not None:
        return bool(args.special)
    sp_file = (((cfg.get("report") or {}).get("task3") or {}).get("special_points") or {}).get(
        "file", "config/special.xlsx")
    if not sys.stdin or not sys.stdin.isatty():
        print(f"(Không hỏi được -> không đọc dữ liệu special. Dùng --special để đọc {sp_file}.)")
        return False
    while True:
        try:
            ans = input(f"Đọc thêm dữ liệu special từ {sp_file}? [y/N]: ").strip().lower()
        except EOFError:
            return False
        if ans in ("", "n", "no", "k", "khong", "không"):
            return False
        if ans in ("y", "yes", "c", "co", "có"):
            return True
        print("  Gõ y (có) hoặc n (không), Enter = không.")


def _run_new(args: argparse.Namespace) -> int:
    from . import PRODUCTS
    from .report_v2 import build_report
    from .sources.common import load_sources_config
    from .sources.history import append_run_log, history_settings
    from .sources.source1_mix import fetch_source1
    from .sources.source2_production import fetch_source2
    from .sources.source3_sdc import fetch_source3

    cfg = load_sources_config(args.config or NEW_CONFIG)
    prod = PRODUCTS[args.product]
    print(f"===== {prod['name']} v{prod['version']} =====")
    use_special = ask_use_special(args, cfg)  # hỏi trước khi fetch để phần sau chạy không cần ai trông
    failed = []
    if not args.skip_fetch:
        only_fb = None
        if args.types:
            from .sources.mapping import load_material_mapping

            m = load_material_mapping(cfg)
            only_fb = list(m.loc[m["Type"].isin(args.types), "FB"])
        jobs = [
            ("Nguồn 3 (SDC Excel)", lambda: fetch_source3(cfg)),
            ("Nguồn 1 (Mix Result + SDC)", lambda: fetch_source1(cfg, full=args.full)),
            ("Nguồn 2 (Production QM3)", lambda: fetch_source2(cfg, full=args.full, only_fb=only_fb or None)),
        ]
        for name, job in jobs:
            print(f"\n########## {name} ##########")
            try:
                job()
            except Exception as e:  # noqa: BLE001 - nguồn lỗi thì vẫn vẽ bằng dữ liệu cũ
                print(f"✗ {name} lỗi: {type(e).__name__}: {e}\n  -> report dùng dữ liệu đã có trong lịch sử")
                failed.append(name)

    print("\n########## Report ##########")
    hist_dir, _, _ = history_settings(cfg)
    try:
        pptx = build_report(cfg, types=args.types or None, product=args.product, use_special=use_special)
    except Exception as exc:  # noqa: BLE001
        print(f"[!] Lỗi khi tạo report: {exc}", file=sys.stderr)
        traceback.print_exc()
        append_run_log(hist_dir, prod["name"], f"LỖI: {exc}")
        return 1
    append_run_log(hist_dir, prod["name"], f"v{prod['version']}  {pptx}" + (f"  (nguồn lỗi: {', '.join(failed)})" if failed else ""))
    if failed:
        print(f"\n! Có nguồn lỗi khi fetch: {', '.join(failed)} — report dùng dữ liệu cũ của nguồn đó.")
        return 3
    return 0


def main(argv: list[str] | None = None, product: str = "report") -> int:
    for stream in (sys.stdout, sys.stderr):  # in tiếng Việt trên cmd Windows
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    parser = argparse.ArgumentParser(description="EIS report: 3 nguồn dữ liệu -> chart -> PPTX",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--config", "-c", default=None,
                        help=f"file config (mặc định {NEW_CONFIG}; --legacy: config/settings.yaml)")
    parser.add_argument("--skip-fetch", action="store_true", help="không query DB, chỉ vẽ report từ lịch sử")
    parser.add_argument("--full", action="store_true", help="bỏ lịch sử, query lại toàn bộ")
    parser.add_argument("--types", nargs="*", default=None, help="chỉ các loại hàng này, vd 24/6 30/12")
    parser.add_argument("--product", choices=["report", "milestone"], default=product,
                        help="report = Eis report (không mốc); milestone = Eis milestone (mốc từ config/milestone.xlsx)")
    sp = parser.add_mutually_exclusive_group()
    sp.add_argument("--special", dest="special", action="store_true", default=None,
                    help="đọc thêm dữ liệu special (config/special.xlsx), không hỏi")
    sp.add_argument("--no-special", dest="special", action="store_false",
                    help="không đọc dữ liệu special, không hỏi")
    parser.add_argument("--legacy", action="store_true", help="chạy luồng report cũ từ 3 file Excel")
    parser.add_argument("--demo", action="store_true", help="(legacy) chạy với sample_data/")
    args = parser.parse_args(argv)

    legacy = args.legacy or args.demo or (args.config and Path(args.config).name.startswith("settings"))
    return _run_legacy(args) if legacy else _run_new(args)


if __name__ == "__main__":
    raise SystemExit(main())
