"""Nguồn 2: dữ liệu đo sản xuất từ Oracle QM3, chia file theo cột FB,
chỉ lấy operation 4020 (cấu hình ở `source2_production.operation`)."""

from __future__ import annotations

import datetime as dt
import getpass
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import pandas as pd
import yaml

from .common import output_dir, print_summary, resolve_date_range, safe_name, write_table
from .mapping import load_material_mapping

SOURCE_KEY = "source2_production"
SECRETS_FILE = Path("config/secrets.yaml")
QueryRunner = Callable[[str, Dict[str, Any]], pd.DataFrame]
_PLACEHOLDER_RE = re.compile(r"<[A-Z0-9_]+>")


def get_password(scfg: Dict[str, Any]) -> str:
    env_name = scfg.get("password_env", "EIS_ORACLE_PASSWORD")
    if os.environ.get(env_name):
        return os.environ[env_name]
    if SECRETS_FILE.exists():
        secrets = yaml.safe_load(SECRETS_FILE.read_text(encoding="utf-8")) or {}
        if secrets.get("oracle_password"):
            return str(secrets["oracle_password"])
    return getpass.getpass(f"Password Oracle cho user {scfg['user']}: ")


def connect(scfg: Dict[str, Any]):
    try:
        import oracledb
    except ImportError as exc:
        raise ImportError("Thiếu oracledb: pip install -r requirements-db.txt") from exc

    if scfg.get("thick_mode"):
        lib_dir = scfg.get("instant_client_dir")
        oracledb.init_oracle_client(lib_dir=lib_dir) if lib_dir else oracledb.init_oracle_client()
    try:
        return oracledb.connect(user=scfg["user"], password=get_password(scfg), dsn=scfg["dsn"])
    except Exception as exc:
        raise ConnectionError(
            f"Không kết nối được Oracle QM3 ({type(exc).__name__}: {exc}).\n"
            "-> Kiểm tra: máy đang ở mạng Bosch/VPN, đúng user/password; nếu báo "
            "DPY-3015 thì đặt thick_mode: true + instant_client_dir trong config/data_sources.yaml."
        ) from exc


def make_oracle_runner(scfg: Dict[str, Any]) -> QueryRunner:
    conn = connect(scfg)

    def _run(sql: str, params: Dict[str, Any]) -> pd.DataFrame:
        # Oracle báo ORA-01036 nếu truyền bind không có trong câu SQL
        used = set(re.findall(r":([A-Za-z_]\w*)", sql))
        params = {k: v for k, v in params.items() if k in used}
        with conn.cursor() as cur:
            cur.arraysize = 5000
            cur.execute(sql, params)
            cols = [d[0] for d in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)

    return _run


def load_query(path: Path) -> str:
    sql = Path(path).read_text(encoding="utf-8")
    # bỏ comment dòng để kiểm tra placeholder + tránh lỗi ORA-00911 do ';'
    body = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    left = sorted(set(_PLACEHOLDER_RE.findall(body)))
    if left:
        raise ValueError(
            f"File {path} còn placeholder chưa điền: {', '.join(left)}.\n"
            f"-> Chạy `python scripts/fetch_source2_production.py --discover` để dò "
            f"tên bảng/cột trong QM3, rồi sửa file SQL này."
        )
    return body.strip().rstrip(";")


def discover_schema(cfg: Dict[str, Any], runner: Optional[QueryRunner] = None) -> Path:
    scfg = cfg[SOURCE_KEY]
    sql = Path(scfg.get("discover_query_file", "sql/source2_discover_qm3.sql")).read_text(encoding="utf-8")
    sql = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--")).strip().rstrip(";")
    runner = runner or make_oracle_runner(scfg)
    cols = runner(sql, {})
    cols.columns = [c.upper() for c in cols.columns]

    # Xếp hạng bảng: bảng nào có đủ nhóm cột (thời gian đo / charge / operation /
    # eis / vật liệu) thì nhiều khả năng là bảng cần tìm.
    groups = {
        "has_meetmoment": r"MEETMOMENT",
        "has_charge": r"CHARGE",
        "has_operation": r"OPERA|BEWERK",
        "has_eis": r"EIS",
        "has_material": r"MATERI|ARTIKEL|SACHNR|PARTNO",
    }
    rank = cols.groupby(["OWNER", "TABLE_NAME"])["COLUMN_NAME"].apply(list).reset_index()
    for key, pat in groups.items():
        rank[key] = rank["COLUMN_NAME"].map(lambda names, p=pat: any(re.search(p, n) for n in names))
    rank["score"] = rank[list(groups)].sum(axis=1)
    rank["matched_columns"] = rank.pop("COLUMN_NAME").map(", ".join)
    rank = rank.sort_values(["score", "OWNER", "TABLE_NAME"], ascending=[False, True, True])

    path = output_dir(cfg, SOURCE_KEY) / "_qm3_schema_discovery.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path) as xw:
        rank.to_excel(xw, sheet_name="table_ranking", index=False)
        cols.to_excel(xw, sheet_name="columns", index=False)
    print(f"[Nguồn 2] Tìm thấy {len(cols)} cột trong {len(rank)} bảng/view -> {path}")
    print(rank.head(15).to_string(index=False))
    return path


def fetch_source2(
    cfg: Dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    runner: Optional[QueryRunner] = None,
    only_fb: Optional[list[str]] = None,
) -> Dict[str, pd.DataFrame]:
    scfg = cfg[SOURCE_KEY]
    mapping = load_material_mapping(cfg)
    if only_fb:
        mapping = mapping[mapping["FB"].isin(only_fb)].reset_index(drop=True)
    start, end = resolve_date_range(cfg, date_from, date_to)
    sql = load_query(Path(scfg.get("query_file", "sql/source2_production_qm3.sql")))
    operation = scfg.get("operation", 4020)

    print(f"[Nguồn 2] Oracle QM3 user {scfg['user']}, operation = {operation}")
    print(f"[Nguồn 2] Thời gian: {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M}")
    runner = runner or make_oracle_runner(scfg)

    out = output_dir(cfg, SOURCE_KEY)
    parts: Dict[str, pd.DataFrame] = {}
    summary = []
    for _, row in mapping.iterrows():
        fb, typ = row["FB"], row["Type"]
        t0 = dt.datetime.now()
        df = runner(sql, {"date_from": start, "date_to": end, "material": fb, "operation": operation})
        df.insert(0, "Type", typ)
        df.insert(1, "FB", fb)
        if "MEETMOMENT" in df.columns:
            df["MEETMOMENT"] = pd.to_datetime(df["MEETMOMENT"], errors="coerce")
            iso = df["MEETMOMENT"].dt.isocalendar()
            df["Year"] = iso["year"].astype("Int64")
            df["CW"] = iso["week"].astype("Int64")
        parts[fb] = df
        print(f"[Nguồn 2] FB {fb} ({typ}): {len(df)} dòng ({(dt.datetime.now() - t0).seconds}s)")
        label = f"{typ} (FB {fb})"
        if df.empty:
            summary.append((label, 0, Path("(không có dữ liệu, không tạo file)")))
            continue
        path = out / f"production_{safe_name(typ)}_{fb}_op{operation}.xlsx"
        summary.append((label, len(df), write_table(df, path, "production")))
    print_summary(f"Nguồn 2 - Production QM3 op {operation} (chia theo FB)", summary)
    return parts
