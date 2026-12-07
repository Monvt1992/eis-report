"""Dữ liệu special (vd mix thử nghiệm TKS) vẽ thêm trên timeseries Task 3.

Đọc từ config/special.xlsx, cấu trúc giống config/milestone.xlsx; mỗi dòng = 1 mix:

    Year | Month | Day | Week | Type | MixNo | WtAvEis1 .. WtAvEis6 | WtAvEis14 | Status

- Ngày = Year-Month-Day; thiếu Month/Day thì lấy thứ Hai của tuần ISO `Week`.
  (File cũ có cột `Date` cũng đọc được.)
- Type: loại hàng (đúng tên trong material_mapping, vd "30/12"). Excel tự đổi
  "30/12" thành ngày 30-tháng-12 thì code tự đổi lại.
- WtAvEisN hoặc WtAvgEisN đều được. WtAvEis14 để trống thì tự tính
  = WtAvEis4 + |WtAvEis1| - |WtAvEis2|.
- Status: OK -> ngôi sao xanh dương, NOK -> ngôi sao đỏ, trống -> ngôi sao đen.
  Giá trị khác được coi như trống (có cảnh báo).
Điểm special KHÔNG tính vào moving average, không vào boxplot / file Excel,
và không có chữ ghi chú trên chart (chỉ ngôi sao + mục trong legend).
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from .milestones import normalize_type

STATUSES = ("OK", "NOK", "")
OUT_COLUMNS = ["Date", "Type", "MixNo", "Status",
               "WtAvgEis1", "WtAvgEis2", "WtAvgEis3", "WtAvgEis4", "WtAvgEis5", "WtAvgEis6", "WtAvgEis14"]


def _canon(col: Any) -> str:
    return re.sub(r"[\s_\-.]", "", str(col)).lower()


def _int(v: Any) -> Optional[int]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else int(f)


def normalize_status(value: Any) -> str:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    return str(value).strip().upper().replace(" ", "")


def load_special_points(path: str | Path, sheet: Any = 0) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file special: {path}")
    raw = pd.read_excel(path, sheet_name=sheet)

    rename: Dict[str, str] = {}
    for c in raw.columns:
        k = _canon(c)
        m = re.fullmatch(r"wtav(?:g)?eis(\d+)", k)
        if m:
            rename[c] = f"WtAvgEis{int(m.group(1))}"
        elif k in ("year", "month", "day", "week", "date", "status"):
            rename[c] = k.capitalize()
        elif k in ("type", "elementtype", "loaihang"):
            rename[c] = "Type"
        elif k in ("mixno", "mix", "mixnumber"):
            rename[c] = "MixNo"
    df = raw.rename(columns=rename).dropna(how="all").copy()
    if "Type" not in df.columns:
        raise KeyError(f"File {path} thiếu cột Type. Cột hiện có: {list(raw.columns)}")
    if "Date" not in df.columns and "Year" not in df.columns:
        raise KeyError(f"File {path} cần cột Year (+ Month/Day hoặc Week). Cột hiện có: {list(raw.columns)}")

    dates = []
    for n, row in df.iterrows():
        where = f"{path} dòng {n + 2}"
        if "Date" in df.columns and pd.notna(row.get("Date")):
            d = pd.to_datetime(row["Date"], errors="coerce", format="mixed", dayfirst=True)
            if pd.isna(d):
                raise ValueError(f"{where}: không đọc được Date {row['Date']!r}")
            dates.append(pd.Timestamp(d))
            continue
        year, month, day = _int(row.get("Year")), _int(row.get("Month")), _int(row.get("Day"))
        week = _int(row.get("Week"))
        try:
            if year is None:
                raise ValueError("thiếu Year")
            if month is not None and day is not None:
                dates.append(pd.Timestamp(dt.date(year, month, day)))
            elif week is not None:
                dates.append(pd.Timestamp(dt.date.fromisocalendar(year, week, 1)))
            else:
                raise ValueError("cần Month + Day hoặc Week")
        except ValueError as exc:
            raise ValueError(f"{where}: ngày không hợp lệ ({exc})") from exc
    df["Date"] = dates

    df["Type"] = df["Type"].map(normalize_type)
    df = df[df["Type"] != ""].copy()
    df["MixNo"] = df["MixNo"].fillna("").astype(str).str.strip() if "MixNo" in df.columns else ""
    df["Status"] = df["Status"].map(normalize_status) if "Status" in df.columns else ""
    odd = ~df["Status"].isin(STATUSES)
    if odd.any():
        print(f"[Special] ! Status không phải OK/NOK/trống ở dòng {[int(i) + 2 for i in df.index[odd]]} "
              f"({sorted(df.loc[odd, 'Status'].unique())}) -> vẽ như trống (ngôi sao đen)")
        df.loc[odd, "Status"] = ""
    for n in (1, 2, 3, 4, 5, 6, 14):
        col = f"WtAvgEis{n}"
        df[col] = pd.to_numeric(df[col], errors="coerce") if col in df.columns else float("nan")
    need14 = df["WtAvgEis14"].isna()
    df.loc[need14, "WtAvgEis14"] = (df["WtAvgEis4"] + df["WtAvgEis1"].abs() - df["WtAvgEis2"].abs())[need14]
    return df[OUT_COLUMNS].sort_values("Date").reset_index(drop=True)


def points_for(points: Optional[pd.DataFrame], typ: str) -> pd.DataFrame:
    if points is None or points.empty:
        return pd.DataFrame(columns=OUT_COLUMNS)
    return points[points["Type"].str.lower() == normalize_type(typ).lower()].reset_index(drop=True)
