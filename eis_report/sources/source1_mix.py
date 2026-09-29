"""Nguồn 1: Mix Result từ SQL Server, chia file theo cột Mix của mapping."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import pandas as pd

from ..cw import cw_from_mixno
from .common import strip_sql_comments, year_from_mixno_prefix, output_dir, print_summary, resolve_date_range, safe_name, write_table
from .mapping import load_material_mapping, normalize_material

SOURCE_KEY = "source1_mix_result"
QueryRunner = Callable[[str, Dict[str, Any]], pd.DataFrame]


def build_engine(scfg: Dict[str, Any]):
    try:
        from sqlalchemy import create_engine, text
    except ImportError as exc:
        raise ImportError(
            "Thiếu sqlalchemy/pyodbc: pip install -r requirements-db.txt"
        ) from exc
    driver = scfg.get("driver", "ODBC Driver 17 for SQL Server").replace(" ", "+")
    url = (
        f"mssql+pyodbc://@{scfg['server']}/{scfg['database']}"
        f"?driver={driver}&trusted_connection=yes"
    )
    try:
        engine = create_engine(url)
        with engine.connect() as conn:  # báo lỗi kết nối sớm, rõ ràng
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise ConnectionError(
            f"Không kết nối được SQL Server {scfg['server']} ({type(exc).__name__}: {exc}).\n"
            "-> Kiểm tra: máy đang ở mạng Bosch/VPN, đã cài 'ODBC Driver 17 for SQL Server', "
            "tài khoản Windows có quyền đọc DB_DATAMART_SQL."
        ) from exc
    return engine


def make_sqlserver_runner(scfg: Dict[str, Any]) -> QueryRunner:
    from sqlalchemy import bindparam, text

    engine = build_engine(scfg)

    def _run(sql: str, params: Dict[str, Any]) -> pd.DataFrame:
        stmt = text(sql).bindparams(bindparam("materials", expanding=True))
        with engine.connect() as conn:
            return pd.read_sql(stmt, conn, params=params)

    return _run


def split_by_mix(df: pd.DataFrame, mapping: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Trả về {mã Mix: DataFrame} theo đúng thứ tự dòng trong mapping."""
    df = df.copy()
    df["MatNo"] = df["MatNo"].map(normalize_material)
    return {mix: df.loc[df["MatNo"] == mix].reset_index(drop=True) for mix in mapping["Mix"]}


def enrich(df: pd.DataFrame, mapping: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["MatNo"] = df["MatNo"].map(normalize_material)
    type_by_mix = dict(zip(mapping["Mix"], mapping["Type"]))
    df.insert(0, "Type", df["MatNo"].map(type_by_mix))
    if "MixNo" in df.columns:
        df["MixYear"] = year_from_mixno_prefix(df["MixNo"])
        df["MixCW"] = cw_from_mixno(df["MixNo"])
    return df


def fetch_source1(
    cfg: Dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    runner: Optional[QueryRunner] = None,
) -> Dict[str, pd.DataFrame]:
    scfg = cfg[SOURCE_KEY]
    mapping = load_material_mapping(cfg)
    start, end = resolve_date_range(cfg, date_from, date_to)
    sql = strip_sql_comments(
        Path(scfg.get("query_file", "sql/source1_mix_result.sql")).read_text(encoding="utf-8")
    )
    materials = [m for m in mapping["Mix"] if m]

    print(f"[Nguồn 1] SQL Server {scfg['server']} / {scfg['database']}")
    print(f"[Nguồn 1] Thời gian: {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M}")
    print(f"[Nguồn 1] {len(materials)} mã Mix: {', '.join(materials)}")

    runner = runner or make_sqlserver_runner(scfg)
    t0 = dt.datetime.now()
    raw = runner(sql, {"date_from": start, "date_to": end, "materials": materials})
    print(f"[Nguồn 1] Query xong: {len(raw)} dòng ({(dt.datetime.now() - t0).seconds}s)")

    df = enrich(raw, mapping)
    out = output_dir(cfg, SOURCE_KEY)
    parts = split_by_mix(df, mapping)
    summary = []
    for _, row in mapping.iterrows():
        part = parts[row["Mix"]]
        path = out / f"mix_{safe_name(row['Type'])}_{row['Mix']}.xlsx"
        if part.empty:
            summary.append((f"{row['Type']} (Mix {row['Mix']})", 0, Path("(không có dữ liệu, không tạo file)")))
            continue
        summary.append((f"{row['Type']} (Mix {row['Mix']})", len(part), write_table(part, path, "mix_result")))
    all_path = write_table(df, out / "mix_ALL.xlsx", "mix_result")
    summary.append(("TẤT CẢ", len(df), all_path))
    print_summary("Nguồn 1 - Mix Result (chia theo Mix)", summary)
    return parts
