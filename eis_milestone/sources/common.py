"""Tiện ích dùng chung cho bước thu thập dữ liệu 3 nguồn."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import yaml

DEFAULT_SOURCES_CONFIG = "config/data_sources.yaml"
EXCEL_MAX_ROWS = 1_048_575  # giới hạn dòng của 1 sheet Excel (trừ header)


def load_sources_config(path: str | Path = DEFAULT_SOURCES_CONFIG) -> Dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file cấu hình nguồn dữ liệu: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _parse_date(value: Any, now: Optional[dt.datetime] = None) -> Optional[dt.datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, str) and value.strip().lower() == "current_year":
        return dt.datetime((now or dt.datetime.now()).year, 1, 1)
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time())
    return dt.datetime.fromisoformat(str(value).strip())


def resolve_date_range(
    cfg: Dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    now: Optional[dt.datetime] = None,
    source_key: Optional[str] = None,
) -> Tuple[dt.datetime, dt.datetime]:
    """Trả về (from bao gồm, to không bao gồm).

    Thứ tự ưu tiên cho ngày bắt đầu: tham số dòng lệnh > `date_from` riêng của
    nguồn (`cfg[source_key]["date_from"]`) > `date_range.date_from` chung.
    Giá trị "current_year" = 1/1 năm hiện tại.
    `date_to` để trống -> thời điểm hiện tại (lấy trọn tới lúc chạy).
    `date_to` dạng ngày (không có giờ) -> tính trọn cả ngày đó.
    """
    rng = cfg.get("date_range", {}) or {}
    src = (cfg.get(source_key) or {}) if source_key else {}
    start = (
        _parse_date(date_from, now)
        or _parse_date(src.get("date_from"), now)
        or _parse_date(rng.get("date_from"), now)
        or dt.datetime((now or dt.datetime.now()).year, 1, 1)
    )
    raw_end = date_to if date_to not in (None, "") else rng.get("date_to")
    end = _parse_date(raw_end)
    if end is None:
        end = now or dt.datetime.now()
    elif end.time() == dt.time() and len(str(raw_end).strip()) <= 10:
        end = end + dt.timedelta(days=1)  # "2026-09-30" -> hết ngày 30/9
    if end <= start:
        raise ValueError(f"Khoảng thời gian không hợp lệ: {start} -> {end}")
    return start, end


def safe_name(text: Any) -> str:
    """'24/9 AVO' -> '24-9_AVO' để dùng làm tên file an toàn trên Windows."""
    s = str(text).strip().replace("/", "-").replace("\\", "-")
    s = re.sub(r"\s+", "_", s)
    return re.sub(r"[^0-9A-Za-z_.\-]", "", s)


def write_table(df: pd.DataFrame, path: Path, sheet_name: str = "data") -> Path:
    """Ghi ra .xlsx; tự chuyển sang .csv nếu vượt giới hạn dòng Excel."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if len(df) > EXCEL_MAX_ROWS:
        path = path.with_suffix(".csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        df.to_excel(path, index=False, sheet_name=sheet_name[:31])
    return path


def output_dir(cfg: Dict[str, Any], source_key: str) -> Path:
    base = Path(cfg.get("output_dir", "data/raw"))
    sub = (cfg.get(source_key) or {}).get("subdir", source_key)
    return base / sub


def print_summary(title: str, rows: list[tuple[str, int, Path]]) -> None:
    print(f"\n=== {title} ===")
    width = max([len(r[0]) for r in rows] + [5])
    for label, n, p in rows:
        print(f"  {label:<{width}}  {n:>8} dòng  ->  {p}")


def year_from_mixno_prefix(series: pd.Series) -> pd.Series:
    """Năm từ MixNo, tính cả thập kỷ theo chữ cái đầu: A=200x, B=201x, C=202x.

    'C636-501' -> 2026, 'B952-636' -> 2019. (Hàm cũ `cw.year_from_mixno`
    luôn giả định 202x nên đọc B952 thành 2029.)
    """

    def _parse(value: Any) -> Optional[int]:
        if pd.isna(value):
            return None
        text = str(value).strip().upper()
        if len(text) < 2 or not text[0].isalpha() or not text[1].isdigit():
            return None
        return 2000 + 10 * (ord(text[0]) - ord("A")) + int(text[1])

    return series.map(_parse).astype("Int64")


def strip_sql_comments(sql: str) -> str:
    """Bỏ comment `-- ...` (cả dòng lẫn cuối dòng) và dấu ';' cuối.

    Bắt buộc trước khi chạy: SQLAlchemy/oracledb vẫn coi `:ten` nằm trong
    comment là tham số -> truyền trùng tham số (lỗi COUNT field incorrect).
    Không xử lý `--` nằm trong chuỗi '...' (các file SQL của tool không có).
    """
    lines = []
    for line in sql.splitlines():
        code = line.split("--", 1)[0].rstrip()
        if code.strip():
            lines.append(code)
    return "\n".join(lines).strip().rstrip(";").strip()
