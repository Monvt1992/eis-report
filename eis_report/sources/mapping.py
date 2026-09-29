"""Đọc bảng material mapping (Type | FB | Mix)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd

REQUIRED_COLUMNS = ["Type", "FB", "Mix"]


def normalize_material(value: Any) -> str:
    """Chuẩn hoá mã vật liệu thành chuỗi 10 ký tự, giữ số 0 đầu.

    Excel hay tự đổi '0320800353' thành số 320800353 -> bù lại số 0.
    """
    if pd.isna(value):
        return ""
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s.zfill(10) if s.isdigit() else s


def load_material_mapping(cfg: Dict[str, Any]) -> pd.DataFrame:
    mcfg = cfg.get("material_mapping", {}) or {}
    path = Path(mcfg.get("file", "config/material_mapping.xlsx"))
    sheet = mcfg.get("sheet", "material_mapping")
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file material mapping: {path}")

    df = pd.read_excel(path, sheet_name=sheet, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(
            f"File mapping {path} (sheet {sheet!r}) thiếu cột {missing}. "
            f"Cột hiện có: {list(df.columns)}"
        )

    df = df[REQUIRED_COLUMNS].dropna(how="all").copy()
    df["Type"] = df["Type"].astype(str).str.strip()
    df["FB"] = df["FB"].map(normalize_material)
    df["Mix"] = df["Mix"].map(normalize_material)
    return df.reset_index(drop=True)
