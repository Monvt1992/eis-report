"""Dữ liệu lịch sử -> chart Task 1/2/3 theo từng loại hàng -> PPTX.

Hai bản (product) dùng chung hàm này:
  - "report"    = Eis report    : không có mốc, nền chart 1 màu
  - "milestone" = Eis milestone : mốc đọc từ config/milestone.xlsx, nền đổi màu tại mỗi mốc

Với mỗi Type trong config/material_mapping.xlsx:
  Task 1  production (FB, op 4020), năm hiện tại : boxplot theo CW, Eis 1..5, 14
  Task 2  mix result (Mix), năm hiện tại         : boxplot theo CW, WtAvgEis1..5, 14
  Task 3  mix result (Mix), 2022 -> nay          : timeseries + MA + marker SDC
LTL/UTL (sheet Control_Limit) được vẽ khi có cho Type/biến/năm đó.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from . import PRODUCTS, charts, datasets
from .milestones import applies_to, load_milestones
from .special_points import load_special_points, points_for
from .pptx_builder import PptxReportBuilder
from .sources.common import safe_name
from .sources.mapping import load_material_mapping
from .sources.sdc_join import load_sdc_summary

DEFAULT_REPORT: Dict[str, Any] = {
    "output_pptx": "output/EIS_Report_{date}.pptx",
    "charts_dir": "output/charts",
    "template": "assets/template.pptx",
    "template_keep_slides": False,
    "types": [],
    "current_year": None,
    "milestone": {"enabled": False, "background_color": "#DCE9F7",
                  "cw": 37, "year": 2026, "title": "4M Implement", "before_color": "#DCE9F7",
                  "after_color": "#DFF3E1", "line_color": "#C00000", "title_color": "#C00000"},
    "task1": {"enabled": True, "metrics": ["Eis 1", "Eis 2", "Eis 3", "Eis 4", "Eis 5", "Eis 14"]},
    "task2": {"enabled": True, "metrics": ["WtAvgEis1", "WtAvgEis2", "WtAvgEis3", "WtAvgEis4", "WtAvgEis5", "WtAvgEis14"]},
    "task3": {"enabled": True, "metrics": ["WtAvgEis1", "WtAvgEis2", "WtAvgEis3", "WtAvgEis4", "WtAvgEis5", "WtAvgEis14"],
              "date_from": "2022-01-01", "moving_average_window": 100, "sdc_markers": True, "sdc_ok_markers": True,
              # Dữ liệu special: chỉ đọc khi lần chạy chọn "có" (main.py / main_milestone.py hỏi)
              "special_points": {"file": "config/special.xlsx", "sheet": 0}},
    "control_limits": {"enabled": True, "file": "data/SDC_result.xlsx", "sheet": "Control_Limit"},
    "style": {"figure_width_in": 13.0, "figure_height_in": 6.5, "dpi": 150, "box_color": "#4472C4",
              "trend_color": "#ED7D31", "font_family": "Calibri"},
}


def _merge(base: Dict[str, Any], over: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# Phần khác biệt của bản Eis milestone so với Eis report; ghi đè bằng mục
# `milestone_report:` trong config.
DEFAULT_MILESTONE_REPORT: Dict[str, Any] = {
    "output_pptx": "output/EIS_Milestone_{date}.pptx",
    "charts_dir": "output/charts_milestone",
    "milestone_file": "config/milestone.xlsx",
    "milestone_sheet": 0,
}


def report_settings(cfg: Dict[str, Any], product: str = "report") -> Dict[str, Any]:
    r = _merge(DEFAULT_REPORT, cfg.get("report") or {})
    if product == "milestone":
        r = _merge(_merge(r, DEFAULT_MILESTONE_REPORT), cfg.get("milestone_report") or {})
        r["milestone"] = {**r["milestone"], "enabled": True}
    return r


def _has_values(df: pd.DataFrame, col: str) -> bool:
    return col in df.columns and pd.to_numeric(df[col], errors="coerce").notna().any()


def build_report(cfg: Dict[str, Any], types: Optional[List[str]] = None,
                 product: str = "report", use_special: bool = False) -> Optional[Path]:
    """`use_special=True`: vẽ thêm dữ liệu special (config/special.xlsx) trên Task 3."""
    if product not in PRODUCTS:
        raise ValueError(f"product phải là một trong {list(PRODUCTS)}")
    prod_name = f"{PRODUCTS[product]['name']} v{PRODUCTS[product]['version']}"
    rcfg = report_settings(cfg, product)
    cfg = {**cfg, "report": rcfg}
    mapping = load_material_mapping(cfg)
    wanted = types or rcfg.get("types") or []
    if wanted:
        unknown = [t for t in wanted if t not in set(mapping["Type"])]
        if unknown:
            print(f"[Report] ! Không có Type {unknown} trong mapping (có: {list(mapping['Type'])})")
        mapping = mapping[mapping["Type"].isin(wanted)].reset_index(drop=True)
    if mapping.empty:
        print("[Report] Không có loại hàng nào để vẽ.")
        return None

    year = int(rcfg.get("current_year") or dt.date.today().year)
    ms = dict(rcfg["milestone"])
    if product == "milestone":  # mốc lấy từ file Excel, không fix trong code/config
        ms["items"] = load_milestones(rcfg["milestone_file"], rcfg.get("milestone_sheet", 0))
        print(f"[Report] {prod_name}: {len(ms['items'])} mốc từ {rcfg['milestone_file']}")
        known = {t.lower() for t in load_material_mapping(cfg)["Type"]}
        for it in ms["items"]:
            scope = "mọi loại hàng" if it.get("types") is None else ", ".join(it["types"])
            print(f"           {it['date']:%Y-%m-%d} (CW{it['week']}) [{scope}]: {it['label']}")
            unknown_t = [t for t in (it.get("types") or []) if t.lower() not in known]
            if unknown_t:
                print(f"           ! Type {unknown_t} không có trong material_mapping -> mốc này không được vẽ cho loại nào")
    else:
        print(f"[Report] {prod_name}")

    def ms_for(typ: str, y: Optional[int] = None) -> Dict[str, Any]:
        """Mốc áp dụng cho 1 loại hàng (cột Type); boxplot theo CW của năm `y`
        chỉ lấy thêm các mốc thuộc năm đó."""
        if ms.get("items") is None:
            return ms
        its = [it for it in ms["items"] if applies_to(it, typ)]
        if y is not None:
            its = [it for it in its if it.get("year") == y]
        return {**ms, "items": its}

    def ms_text(typ: str) -> str:
        labels = [str(it["label"]) for it in charts.milestone_items(ms_for(typ))]
        return ", ".join(labels) if len(labels) <= 2 else f"{len(labels)} mốc thay đổi"

    style = rcfg["style"]
    charts_dir = Path(rcfg["charts_dir"])
    limits = datasets.load_control_limits(cfg)
    sdc = load_sdc_summary(cfg)
    t3_from = pd.Timestamp(rcfg["task3"].get("date_from") or "2022-01-01")
    specials = pd.DataFrame()
    spcfg = rcfg["task3"].get("special_points") or {}
    sp_file = spcfg.get("file") or "config/special.xlsx"
    if use_special:
        try:
            specials = load_special_points(sp_file, spcfg.get("sheet", 0))
            known = {t.lower() for t in load_material_mapping(cfg)["Type"]}
            print(f"[Report] Dữ liệu special (Task 3): {len(specials)} mix từ {sp_file}")
            for _, r in specials.iterrows():
                warn = "" if r["Type"].lower() in known else "  ! Type không có trong material_mapping"
                print(f"           {r['Date']:%Y-%m-%d} {r['Type']} {r['MixNo']} {r['Special']} (sao {r['Star']} cánh) [{r['Status'] or 'trống'}]{warn}")
        except FileNotFoundError:
            print(f"[Report] ! Không có {sp_file} -> vẽ như bình thường, không có dữ liệu special")
    else:
        print("[Report] Không đọc dữ liệu special")

    builder = PptxReportBuilder(rcfg.get("template") or None)
    if not rcfg.get("template_keep_slides", False):
        builder.remove_existing_slides()  # slide mẫu trong template (vd intro riêng 30-12)
    all_items = charts.milestone_items(ms)
    builder.add_title_slide(
        prod_name,
        f"{', '.join(mapping['Type'])}  |  tạo ngày {dt.date.today():%d/%m/%Y}"
        + (f"  |  {len(all_items)} mốc thay đổi" if all_items else ""),
    )
    title_color = ms.get("title_color", "#C00000")

    def heading_kw_for(typ: str) -> Dict[str, Any]:
        text = ms_text(typ)
        return dict(milestone_title=text, milestone_color=title_color) if text else {}

    n_charts = 0
    skipped: List[str] = []

    for _, row in mapping.iterrows():
        typ, fb, mix = row["Type"], row["FB"], row["Mix"]
        tdir = charts_dir / safe_name(typ)
        print(f"\n[Report] === {typ}  (FB {fb}, Mix {mix}) ===")
        heading_kw = heading_kw_for(typ)
        builder.add_title_slide(
            f"Loại hàng {typ}",
            f"FB {fb}  |  Mix {mix}" + (f"  |  mốc: {ms_text(typ)}" if ms_text(typ) else ""),
        )

        # ---------------- Task 1: production, năm hiện tại
        if rcfg["task1"].get("enabled", True):
            prod = datasets.load_production(cfg, fb, typ)
            prod = prod[prod["Year"] == year] if not prod.empty else prod
            print(f"[Report] Task 1: {len(prod)} mẫu production năm {year}")
            for m in rcfg["task1"]["metrics"]:
                if prod.empty or not _has_values(prod, m):
                    skipped.append(f"{typ} Task1 {m}")
                    continue
                out = charts.boxplot_by_cw(
                    prod, value_col=m, cw_col="CW", title=f"{typ} - {m} by CW {year} (production, op 4020)",
                    milestone_cfg=ms_for(typ, year), style_cfg=style, out_path=tdir / f"task1_{safe_name(m)}.png",
                )
                builder.add_chart_slide(out, f"{typ} – Task 1: {m} by CW (production {year})", **heading_kw)
                n_charts += 1

        # ---------------- Task 2 + 3: mix result
        mixdf = datasets.load_mix(cfg, mapping, mix, sdc)
        if rcfg["task2"].get("enabled", True):
            cur = mixdf[mixdf["MixYear"] == year] if not mixdf.empty else mixdf
            print(f"[Report] Task 2: {len(cur)} mix năm {year}")
            for m in rcfg["task2"]["metrics"]:
                if cur.empty or not _has_values(cur, m):
                    skipped.append(f"{typ} Task2 {m}")
                    continue
                lim = datasets.limits_for(limits, typ, m).get(year)
                out = charts.boxplot_by_cw(
                    cur, value_col=m, cw_col="MixCW", title=f"{typ} - {m} by CW {year} (mix result)",
                    milestone_cfg=ms_for(typ, year), style_cfg=style, out_path=tdir / f"task2_{m}.png", limits=lim,
                )
                builder.add_chart_slide(out, f"{typ} – Task 2: {m} by CW (mix {year})", **heading_kw)
                n_charts += 1

        if rcfg["task3"].get("enabled", True):
            now = pd.Timestamp.now()
            ts = mixdf[(mixdf["MixCreateTime"] >= t3_from) & (mixdf["MixCreateTime"] <= now)] if not mixdf.empty else mixdf
            n_fail = int(ts["SDC_fail"].sum()) if "SDC_fail" in ts.columns else 0
            print(f"[Report] Task 3: {len(ts)} mix từ {t3_from:%Y-%m-%d}, {n_fail} mix có lỗi SDC")
            for m in rcfg["task3"]["metrics"]:
                if ts.empty or not _has_values(ts, m):
                    skipped.append(f"{typ} Task3 {m}")
                    continue
                out = charts.timeseries_sdc(
                    ts, date_col="MixCreateTime", value_col=m,
                    title=f"{typ} - {m} {t3_from.year}-Now (mix result + SDC)",
                    milestone_cfg=ms_for(typ), style_cfg=style, out_path=tdir / f"task3_{m}.png",
                    ma_window=int(rcfg["task3"].get("moving_average_window", 100)),
                    limits_by_year=datasets.limits_for(limits, typ, m),
                    show_sdc=bool(rcfg["task3"].get("sdc_markers", True)),
                    show_sdc_ok=bool(rcfg["task3"].get("sdc_ok_markers", True)),
                    special_points=points_for(specials, typ),
                )
                if out:
                    builder.add_chart_slide(out, f"{typ} – Task 3: {m} timeseries", **heading_kw)
                    n_charts += 1

    out_path = Path(str(rcfg["output_pptx"]).format(date=dt.date.today().strftime("%Y%m%d")))
    pptx = builder.save(out_path)
    print(f"\n[Report] {n_charts} chart -> {pptx}")
    if skipped:
        print(f"[Report] Bỏ qua {len(skipped)} chart vì không có dữ liệu: {', '.join(skipped)}")
    return pptx
