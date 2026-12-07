"""Đọc danh sách mốc thay đổi (milestone) từ config/milestone.xlsx.

Cột: Year | Month | Day | Week | Type | Change content   (mỗi dòng = 1 mốc)

- `Type` = loại hàng mà mốc áp dụng (đúng tên trong material_mapping, vd
  "30/12"). Nhiều loại: ngăn bằng dấu phẩy ("24/6, 30/12"). Để trống hoặc ghi
  "All" = áp dụng cho mọi loại hàng. Excel hay tự đổi "30/12" thành ngày
  30-tháng-12; code tự đổi ngược lại.

- Ngày của mốc = Year-Month-Day; nếu thiếu Month/Day thì lấy thứ Hai của tuần
  ISO `Week` trong năm `Year`.
- `Week` dùng cho boxplot theo CW; nếu để trống thì tính từ ngày.
- `Change content` là chữ hiển thị trên chart (vd "4M Implement (CW37)").
Thêm mốc mới = thêm 1 dòng vào file, không cần sửa code.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

REQUIRED = ["Year", "Change content"]


def _int(v: Any) -> Optional[int]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else int(f)


ALL_TYPES = {"", "all", "*", "tat ca", "tất cả"}


def normalize_type(value: Any) -> str:
    """Tên loại hàng dạng chuẩn để so khớp: '30/12', '24/9 AVO'.

    Ô Excel bị tự đổi thành ngày (30/12 -> 30-Dec) được đổi lại 'ngày/tháng'.
    """
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if isinstance(value, (dt.datetime, dt.date, pd.Timestamp)):
        return f"{value.day}/{value.month}"
    return " ".join(str(value).split())


def parse_types(value: Any) -> Optional[List[str]]:
    """None = mọi loại hàng; ngược lại là danh sách tên loại (đã chuẩn hoá)."""
    text = normalize_type(value)
    if text.lower() in ALL_TYPES:
        return None
    parts = [normalize_type(p) for p in text.replace(";", ",").split(",")]
    return [p for p in parts if p] or None


def applies_to(item: Dict[str, Any], typ: str) -> bool:
    types = item.get("types")
    return types is None or normalize_type(typ).lower() in {t.lower() for t in types}


def load_milestones(path: str | Path, sheet: Any = 0) -> List[Dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file mốc: {path}\n"
            "-> Tạo file Excel với các cột: Year | Month | Day | Week | Type | Change content"
        )
    raw = pd.read_excel(path, sheet_name=sheet)
    raw.columns = [str(c).strip() for c in raw.columns]
    lower = {c.lower(): c for c in raw.columns}
    missing = [c for c in REQUIRED if c.lower() not in lower]
    if missing:
        raise KeyError(f"File {path} thiếu cột {missing}. Cột hiện có: {list(raw.columns)}")

    def col(name: str) -> Optional[str]:
        return lower.get(name.lower())

    items: List[Dict[str, Any]] = []
    for n, row in raw.iterrows():
        year = _int(row[col("Year")])
        label = row[col("Change content")]
        if year is None and pd.isna(label):
            continue  # dòng trống
        month = _int(row[col("Month")]) if col("Month") else None
        day = _int(row[col("Day")]) if col("Day") else None
        week = _int(row[col("Week")]) if col("Week") else None
        types = parse_types(row[col("Type")]) if col("Type") else None
        where = f"{path} dòng {n + 2}"
        if year is None:
            raise ValueError(f"{where}: thiếu Year")
        try:
            if month is not None and day is not None:
                date = dt.date(year, month, day)
            elif week is not None:
                date = dt.date.fromisocalendar(year, week, 1)
            else:
                raise ValueError("cần Month + Day hoặc Week")
        except ValueError as exc:
            raise ValueError(f"{where}: ngày không hợp lệ ({exc})") from exc
        if week is None:
            week = date.isocalendar()[1]
        items.append({
            "date": pd.Timestamp(date),
            "year": year,
            "week": week,
            "types": types,  # None = mọi loại hàng
            "label": "Milestone" if pd.isna(label) else str(label).strip(),
        })
    return sorted(items, key=lambda it: it["date"])
