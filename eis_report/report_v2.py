"""Report v0.6.0: dữ liệu lịch sử -> chart Task 1/2/3 theo từng loại hàng -> PPTX.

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

from . import charts, datasets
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
              "date_from": "2022-01-01", "moving_average_window": 100, "sdc_markers": True, "sdc_ok_markers": True},
    "control_limits": {"enabled": True, "file": "data/SDC_result.xlsx", "sheet": "Control_Limit"},
    "style": {"figure_width_in": 13.0, "figure_height_in": 6.5, "dpi": 150, "box_color": "#4472C4",
              "trend_color": "#ED7D31", "font_family": "Calibri"},
}


def _merge(base: Dict[str, Any], over: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def report_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return _merge(DEFAULT_REPORT, cfg.get("report") or {})


def _has_values(df: pd.DataFrame, col: str) -> bool:
    return col in df.columns and pd.to_numeric(df[col], errors="coerce").notna().any()


def build_report(cfg: Dict[str, Any], types: Optional[List[str]] = None) -> Optional[Path]:
    rcfg = report_settings(cfg)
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
    ms = rcfg["milestone"]
    style = rcfg["style"]
    charts_dir = Path(rcfg["charts_dir"])
    limits = datasets.load_control_limits(cfg)
    sdc = load_sdc_summary(cfg)
    t3_from = pd.Timestamp(rcfg["task3"].get("date_from") or "2022-01-01")

    builder = PptxReportBuilder(rcfg.get("template") or None)
    if not rcfg.get("template_keep_slides", False):
        builder.remove_existing_slides()  # slide mẫu trong template (vd intro riêng 30-12)
    builder.add_title_slide(
        "EIS Report",
        f"{', '.join(mapping['Type'])}  |  tạo ngày {dt.date.today():%d/%m/%Y}"
        + (f"  |  mốc {ms.get('title')} CW{ms.get('cw')}/{ms.get('year')}" if charts.milestone_enabled(ms) else ""),
    )
    heading_kw = (dict(milestone_title=ms.get("title"), milestone_color=ms.get("title_color", "#C00000"))
                  if charts.milestone_enabled(ms) else {})
    n_charts = 0
    skipped: List[str] = []

    for _, row in mapping.iterrows():
        typ, fb, mix = row["Type"], row["FB"], row["Mix"]
        tdir = charts_dir / safe_name(typ)
        print(f"\n[Report] === {typ}  (FB {fb}, Mix {mix}) ===")
        builder.add_title_slide(f"Loại hàng {typ}", f"FB {fb}  |  Mix {mix}")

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
                    milestone_cfg=ms, style_cfg=style, out_path=tdir / f"task1_{safe_name(m)}.png",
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
                    milestone_cfg=ms, style_cfg=style, out_path=tdir / f"task2_{m}.png", limits=lim,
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
                    milestone_cfg=ms, style_cfg=style, out_path=tdir / f"task3_{m}.png",
                    ma_window=int(rcfg["task3"].get("moving_average_window", 100)),
                    limits_by_year=datasets.limits_for(limits, typ, m),
                    show_sdc=bool(rcfg["task3"].get("sdc_markers", True)),
                    show_sdc_ok=bool(rcfg["task3"].get("sdc_ok_markers", True)),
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
