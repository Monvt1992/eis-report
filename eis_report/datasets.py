"""Đọc dữ liệu cho report từ lịch sử (data/history) — không kết nối DB.

- load_mix(...)        : Mix result của 1 mã Mix (mọi năm đã có) + cột SDC_*
- load_production(...) : production của 1 FB, 1 dòng / mẫu, cột Eis 1..5 + Eis 14
- load_control_limits  : LTL/UTL theo Type / biến / năm từ sheet Control_Limit
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from .sources import source1_mix, source2_production
from .sources.history import HistoryStore, history_settings
from .sources.sdc_join import join_mix_sdc

Limits = Tuple[Optional[float], Optional[float]]


def add_eis14(df: pd.DataFrame, e1: str, e2: str, e4: str, e14: str) -> pd.DataFrame:
    """Eis14 = Eis4 + |Eis1| - |Eis2| (cùng công thức với WtAvgEis14)."""
    if e14 not in df.columns and all(c in df.columns for c in (e1, e2, e4)):
        df = df.copy()
        df[e14] = df[e4] + df[e1].abs() - df[e2].abs()
    return df


def load_mix(cfg: Dict[str, Any], mapping: pd.DataFrame, mix: str, sdc_summary: pd.DataFrame) -> pd.DataFrame:
    hist_dir, _, _ = history_settings(cfg)
    store = HistoryStore(hist_dir / source1_mix.SOURCE_KEY, mix, source1_mix.KEY_COLUMNS)
    raw = store.load()
    if raw.empty:
        return raw
    df = source1_mix.enrich(raw, mapping)
    df = join_mix_sdc(df, sdc_summary)
    df["MixCreateTime"] = pd.to_datetime(df["MixCreateTime"], errors="coerce")
    for c in [c for c in df.columns if str(c).startswith("WtAvgEis")]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.sort_values("MixCreateTime", kind="stable").reset_index(drop=True)


def load_production(cfg: Dict[str, Any], fb: str, typ: str) -> pd.DataFrame:
    scfg = cfg.get(source2_production.SOURCE_KEY, {}) or {}
    operation = str(scfg.get("operation", "4020")).strip()
    rename = scfg.get("characteristic_names") or {}
    wanted = [int(n) for n in (scfg.get("requirements") or [])]
    wanted_cols = [f"Eis {n}" for n in wanted]

    hist_dir, _, _ = history_settings(cfg)
    store = HistoryStore(hist_dir / source2_production.SOURCE_KEY, f"{fb}_op{operation}",
                         source2_production.KEY_COLUMNS)
    long = store.load()
    if long.empty:
        return long
    if wanted:
        labels = [source2_production.characteristic_label(k, m, rename)
                  for k, m in zip(long["KURZTEXT"], long["MERKNR"])]
        long = long.loc[pd.Series(labels, index=long.index).isin(wanted_cols)]
    wide = source2_production.pivot_production(long, rename, wanted_cols)
    wide = source2_production._add_calendar(wide, typ, fb)
    return add_eis14(wide, "Eis 1", "Eis 2", "Eis 4", "Eis 14")


def _to_limit(v: Any) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None  # "-" hoặc trống = không có giới hạn
    return None if np.isnan(f) else f


def load_control_limits(cfg: Dict[str, Any]) -> pd.DataFrame:
    """Sheet Control_Limit: Element type | Variable | Group (năm) | LTL | UTL."""
    lcfg = (cfg.get("report", {}) or {}).get("control_limits", {}) or {}
    empty = pd.DataFrame(columns=["Type", "Variable", "Year", "LTL", "UTL"])
    if not lcfg.get("enabled", True):
        return empty
    path = Path(lcfg.get("file", "data/SDC_result.xlsx"))
    if not path.exists():
        return empty
    try:
        raw = pd.read_excel(path, sheet_name=lcfg.get("sheet", "Control_Limit"), dtype=str)
    except ValueError:  # không có sheet
        return empty
    raw.columns = [str(c).strip() for c in raw.columns]
    need = ["Element type", "Variable", "Group", "LTL", "UTL"]
    if any(c not in raw.columns for c in need):
        print(f"[Report] ! Sheet Control_Limit thiếu cột {need} -> bỏ qua LTL/UTL")
        return empty
    out = pd.DataFrame({
        "Type": raw["Element type"].astype(str).str.strip(),
        "Variable": raw["Variable"].astype(str).str.strip(),
        "Year": pd.to_numeric(raw["Group"], errors="coerce").astype("Int64"),
        "LTL": raw["LTL"].map(_to_limit),
        "UTL": raw["UTL"].map(_to_limit),
    })
    return out.dropna(subset=["Year"]).reset_index(drop=True)


def limits_for(limits: pd.DataFrame, typ: str, variable: str) -> Dict[int, Limits]:
    """{năm: (LTL, UTL)} cho 1 Type + 1 biến; bỏ năm không có giới hạn nào."""
    if limits.empty:
        return {}
    sel = limits[(limits["Type"] == str(typ)) & (limits["Variable"] == variable)]
    out: Dict[int, Limits] = {}
    for _, r in sel.iterrows():
        ltl, utl = r["LTL"], r["UTL"]
        ltl = None if ltl is None or pd.isna(ltl) else float(ltl)
        utl = None if utl is None or pd.isna(utl) else float(utl)
        if ltl is not None or utl is not None:
            out[int(r["Year"])] = (ltl, utl)
    return out
