"""Nguồn 3: kết quả SDC từ file Excel SDC_result.xlsx (sheet SDC_Result)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from ..cw import cw_from_mixno
from .common import year_from_mixno_prefix, output_dir, print_summary, write_table

SOURCE_KEY = "source3_sdc"

# 8 cột dữ liệu thật; các cột bên phải trong sheet là vùng tổng hợp trống.
DATA_COLUMNS = [
    "Belt type",
    "Frequency",
    "Mix number",
    "Select for KPI",
    "Test Order",
    "PCP Running hours/SDC status",
    "Breakage infor.",
    "SDC result",
]


def clean_sdc(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    missing = [c for c in DATA_COLUMNS if c not in raw.columns]
    if missing:
        raise KeyError(f"Sheet SDC thiếu cột {missing}. Cột hiện có: {list(raw.columns)}")

    df = raw[DATA_COLUMNS].copy()
    df = df.dropna(subset=["Mix number"]).reset_index(drop=True)
    for c in ["Belt type", "Mix number", "Select for KPI", "Test Order", "Breakage infor.", "SDC result"]:
        df[c] = df[c].astype("string").str.strip()

    # "0k"/"0K"/"400k" -> 0 / 400 (nghìn km), giữ cột gốc để đối chiếu
    freq = df["Frequency"].astype("string").str.strip().str.upper()
    df["Frequency"] = freq
    df["Frequency_k"] = pd.to_numeric(freq.str.rstrip("K"), errors="coerce").astype("Int64")

    df["MixYear"] = year_from_mixno_prefix(df["Mix number"])
    df["MixCW"] = cw_from_mixno(df["Mix number"])
    return df


def fetch_source3(cfg: Dict[str, Any], file: Optional[str] = None) -> pd.DataFrame:
    scfg = cfg[SOURCE_KEY]
    path = Path(file or scfg.get("file", "data/SDC_result.xlsx"))
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file SDC: {path}")
    sheet = scfg.get("sheet", "SDC_Result")

    raw = pd.read_excel(path, sheet_name=sheet)
    df = clean_sdc(raw)
    print(f"[Nguồn 3] {path} / sheet {sheet!r}: {len(raw)} dòng thô -> {len(df)} dòng hợp lệ")

    out_path = write_table(df, output_dir(cfg, SOURCE_KEY) / "sdc_result.xlsx", "sdc_result")
    rows = [("SDC_Result", len(df), out_path)]
    print_summary("Nguồn 3 - SDC result (Excel)", rows)
    print("  Phân bố SDC result:")
    print(df["SDC result"].value_counts(dropna=False).to_string())
    return df
