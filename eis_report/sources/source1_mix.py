"""Nguồn 1: Mix Result từ SQL Server, chia file theo cột Mix của mapping."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import pandas as pd

from ..cw import cw_from_mixno
from .common import strip_sql_comments, year_from_mixno_prefix, output_dir, print_summary, resolve_date_range, safe_name, write_table
from .history import HistoryStore, append_run_log, fmt_window, history_settings, plan_windows
from .sdc_join import join_mix_sdc, load_sdc_summary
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
        stmt = text(sql)
        if ":materials" in sql:
            stmt = stmt.bindparams(bindparam("materials", expanding=True))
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


KEY_COLUMNS = ["MatNo", "MixNo", "MixCreateTime"]


def fetch_source1(
    cfg: Dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    runner: Optional[QueryRunner] = None,
    full: bool = False,
) -> Dict[str, pd.DataFrame]:
    """Query Mix Result theo từng mã Mix, chỉ phần chưa có trong lịch sử.

    `full=True`: bỏ lịch sử cũ, query lại toàn bộ khoảng thời gian.
    """
    scfg = cfg[SOURCE_KEY]
    mapping = load_material_mapping(cfg)
    start, end = resolve_date_range(cfg, date_from, date_to, source_key=SOURCE_KEY)
    sql = strip_sql_comments(
        Path(scfg.get("query_file", "sql/source1_mix_result.sql")).read_text(encoding="utf-8")
    )
    hist_dir, overlap, chunk = history_settings(cfg)

    print(f"[Nguồn 1] SQL Server {scfg['server']} / {scfg['database']}")
    print(f"[Nguồn 1] Thời gian: {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M}"
          f"{'  (FULL: query lại từ đầu)' if full else ''}")

    runner_holder: Dict[str, QueryRunner] = {}

    def get_runner() -> QueryRunner:  # chỉ kết nối DB khi thật sự cần query
        if "r" not in runner_holder:
            runner_holder["r"] = runner or make_sqlserver_runner(scfg)
        return runner_holder["r"]

    frames = []
    for _, row in mapping.iterrows():
        mix, typ = row["Mix"], row["Type"]
        store = HistoryStore(hist_dir / SOURCE_KEY, mix, KEY_COLUMNS)
        if full:
            store.reset()
        cov = store.coverage()
        windows = plan_windows(cov, start, end, overlap, chunk)
        have = f"lịch sử {fmt_window(cov)}" if cov else "chưa có lịch sử"
        print(f"[Nguồn 1] Mix {mix} ({typ}): {have}; cần query {len(windows)} đoạn")
        total_added = 0
        for w in windows:
            t0 = dt.datetime.now()
            new = get_runner()(sql, {"date_from": w[0], "date_to": w[1], "materials": [mix]})
            if not new.empty:  # chỉ lưu đúng mã Mix này vào lịch sử của nó
                new = new.loc[new["MatNo"].map(normalize_material) == mix]
            _, added = store.add(new, w)
            total_added += added
            print(f"          {fmt_window(w)}: {len(new)} dòng (+{added} mới) "
                  f"({(dt.datetime.now() - t0).seconds}s)")
        append_run_log(hist_dir, SOURCE_KEY, f"Mix {mix} ({typ}): {'FULL, ' if full else ''}"
                       f"{len(windows)} đoạn query, +{total_added} dòng mới")
        hist = store.load()
        if hist.empty:
            print(f"          ! Mix {mix} ({typ}): KHÔNG có dòng nào từ {start:%Y-%m-%d}. Kiểm tra mã Mix "
                  f"trong mapping: chạy `python scripts/fetch_source1_mix.py --probe`")
        if not hist.empty:
            t = pd.to_datetime(hist["MixCreateTime"], errors="coerce")
            frames.append(hist.loc[(t >= start) & (t < end)])

    raw = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=KEY_COLUMNS)
    df = enrich(raw, mapping) if not raw.empty else raw
    if not df.empty:  # ghép kết quả SDC (nguồn 3) theo MixNo
        sdc = load_sdc_summary(cfg)
        df = join_mix_sdc(df, sdc)
        print(f"[Nguồn 1] Ghép SDC: {int((df['SDC_tests'] > 0).sum())}/{len(df)} mix có kết quả SDC, "
              f"{int(df['SDC_fail'].sum())} mix có lỗi SDC")
    out = output_dir(cfg, SOURCE_KEY)
    parts = split_by_mix(df, mapping) if not df.empty else {m: df for m in mapping["Mix"]}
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


def probe_source1(cfg: Dict[str, Any], date_from: Optional[str] = None,
                  runner: Optional[QueryRunner] = None) -> pd.DataFrame:
    """Liệt kê mã vật liệu (ElementNEMaterialNumber) có trong MSE1_MixResult_Info
    và đánh dấu mã nào khớp cột Mix / FB của mapping. Chỉ đọc số lượng."""
    scfg = cfg[SOURCE_KEY]
    mapping = load_material_mapping(cfg)
    start, _ = resolve_date_range(cfg, date_from, None, source_key=SOURCE_KEY)
    sql = strip_sql_comments(Path(scfg.get("probe_query_file", "sql/source1_probe.sql")).read_text(encoding="utf-8"))
    runner = runner or make_sqlserver_runner(scfg)
    df = runner(sql, {"date_from": start})
    df["MatNo"] = df["MatNo"].map(normalize_material)
    by_mix = dict(zip(mapping["Mix"], mapping["Type"]))
    by_fb = dict(zip(mapping["FB"], mapping["Type"]))
    df["match_mapping"] = df["MatNo"].map(
        lambda m: f"Mix của {by_mix[m]}" if m in by_mix else (f"FB của {by_fb[m]}" if m in by_fb else ""))
    path = output_dir(cfg, SOURCE_KEY) / "_probe_materials.xlsx"
    write_table(df, path, "materials")
    pd.set_option("display.width", 200)
    print(f"[Nguồn 1] Mã vật liệu trong MSE1_MixResult_Info từ {start:%Y-%m-%d} (top 30 / {len(df)}):")
    print(df.head(30).to_string(index=False))
    hits = df[df["match_mapping"] != ""]
    print(f"\n[Nguồn 1] Khớp mapping: {len(hits)} mã" + (":" if len(hits) else " -> mã trong mapping KHÔNG có trong bảng này"))
    if len(hits):
        print(hits.to_string(index=False))
    missing = [f"{t} (Mix {m})" for m, t in by_mix.items() if m not in set(df["MatNo"])]
    if missing:
        print(f"[Nguồn 1] Mix trong mapping không thấy trong bảng: {', '.join(missing)}")
    print(f"-> Chi tiết: {path}")
    return df
