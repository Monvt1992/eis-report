"""Ghép kết quả SDC (nguồn 3) vào Mix result (nguồn 1) theo MixNo.

Một mix có thể được test SDC nhiều lần (PC + Repeat...). Mỗi mix được gộp
thành 1 dòng:
  - SDC_tests       : số lần test
  - SDC_result      : các kết quả gốc, nối bằng " | "
  - SDC_frequency   : các mốc Frequency đã test
  - SDC_ok / SDC_element / SDC_facet_loop / SDC_slip / SDC_other : True nếu
    loại kết quả đó xuất hiện trong BẤT KỲ lần test nào
  - SDC_fail        : True nếu có ít nhất 1 loại lỗi (element/facet_loop/slip/other)
Kết quả ghép kiểu "SDC slip/SDC OK" được tính là có cả slip lẫn OK -> SDC_fail.
Nhờ join theo MixNo, SDC tự có Type (từ mã Mix), không cần map Belt type.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

# (khoá cột, nhãn hiển thị, từ khoá nhận diện) — thứ tự = thứ tự vẽ/legend
SDC_CATEGORIES: List[Tuple[str, str, Tuple[str, ...]]] = [
    ("SDC_element", "SDC element breakage", ("element",)),
    ("SDC_facet_loop", "SDC facet/loop breakage", ("facet", "loop")),
    ("SDC_slip", "SDC slip", ("slip",)),
    ("SDC_other", "SDC other failure", ("other",)),
    ("SDC_ok", "SDC OK", ("ok",)),
]
FAIL_KEYS = [k for k, _, _ in SDC_CATEGORIES if k != "SDC_ok"]
SDC_COLUMNS = ["SDC_tests", "SDC_result", "SDC_frequency", *[k for k, _, _ in SDC_CATEGORIES], "SDC_fail"]


def classify(result: Any) -> Set[str]:
    """'SDC slip/SDC OK' -> {'SDC_slip', 'SDC_ok'}; 'Facet' -> {'SDC_facet_loop'}."""
    if result is None or pd.isna(result):
        return set()
    out: Set[str] = set()
    for token in str(result).replace("\\", "/").split("/"):
        t = token.strip().lower()
        if not t:
            continue
        for key, _, words in SDC_CATEGORIES:
            # "ok" phải là từ riêng ("unbroken" không phải OK)
            hit = re.search(r"\bok\b", t) if key == "SDC_ok" else any(w in t for w in words)
            if hit:
                out.add(key)
                break
    return out


def summarize_sdc(sdc: pd.DataFrame, kpi_values: List[str] | None = None) -> pd.DataFrame:
    """sdc = kết quả `source3_sdc.clean_sdc`. Trả về 1 dòng / MixNo."""
    if sdc.empty:
        return pd.DataFrame(columns=["MixNo", *SDC_COLUMNS])
    df = sdc.copy()
    if kpi_values:
        df = df[df["Select for KPI"].isin(kpi_values)]
    df["MixNo"] = df["Mix number"].astype(str).str.strip().str.upper()
    df["_cats"] = df["SDC result"].map(classify)

    def _join(values: pd.Series) -> str:
        seen: List[str] = []
        for v in values.dropna().astype(str):
            if v and v not in seen:
                seen.append(v)
        return " | ".join(seen)

    rows: List[Dict[str, Any]] = []
    for mix, g in df.groupby("MixNo", sort=True):
        cats: Set[str] = set().union(*g["_cats"]) if len(g) else set()
        row: Dict[str, Any] = {
            "MixNo": mix,
            "SDC_tests": int(len(g)),
            "SDC_result": _join(g["SDC result"]),
            "SDC_frequency": _join(g["Frequency"]),
        }
        for key, _, _ in SDC_CATEGORIES:
            row[key] = key in cats
        row["SDC_fail"] = any(row[k] for k in FAIL_KEYS)
        rows.append(row)
    return pd.DataFrame(rows, columns=["MixNo", *SDC_COLUMNS])


def join_mix_sdc(mix: pd.DataFrame, summary: pd.DataFrame) -> pd.DataFrame:
    """Left join: giữ mọi mix, thêm cột SDC_* (trống nếu mix chưa test SDC)."""
    if mix.empty:
        return mix
    out = mix.drop(columns=[c for c in SDC_COLUMNS if c in mix.columns]).copy()
    key = out["MixNo"].astype(str).str.strip().str.upper()
    merged = out.assign(_key=key).merge(
        summary.rename(columns={"MixNo": "_key"}), on="_key", how="left"
    ).drop(columns="_key")
    for k, _, _ in SDC_CATEGORIES:
        merged[k] = merged[k].astype("boolean").fillna(False).astype(bool)
    merged["SDC_fail"] = merged["SDC_fail"].astype("boolean").fillna(False).astype(bool)
    merged["SDC_tests"] = merged["SDC_tests"].fillna(0).astype(int)
    return merged


def load_sdc_summary(cfg: Dict[str, Any]) -> pd.DataFrame:
    """Đọc file SDC (nguồn 3) và gộp theo MixNo. Không có file -> bảng rỗng."""
    from .source3_sdc import clean_sdc

    scfg = cfg.get("source3_sdc", {}) or {}
    path = Path(scfg.get("file", "data/SDC_result.xlsx"))
    if not path.exists():
        print(f"[SDC] ! Không thấy {path} -> Mix result sẽ không có cột SDC")
        return summarize_sdc(pd.DataFrame())
    raw = pd.read_excel(path, sheet_name=scfg.get("sheet", "SDC_Result"))
    return summarize_sdc(clean_sdc(raw), scfg.get("kpi_values") or None)
