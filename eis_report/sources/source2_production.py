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

from .common import EXCEL_MAX_ROWS, strip_sql_comments, output_dir, print_summary, resolve_date_range, safe_name, write_table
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
    body = strip_sql_comments(Path(path).read_text(encoding="utf-8"))
    left = sorted(set(_PLACEHOLDER_RE.findall(body)))
    if left:
        raise ValueError(
            f"File {path} còn placeholder chưa điền: {', '.join(left)}.\n"
            f"-> Chạy `python scripts/fetch_source2_production.py --discover` để dò "
            f"tên bảng/cột trong QM3, rồi sửa file SQL này."
        )
    return body


# Từ khoá (Anh / Hà Lan / Đức) để chấm điểm bảng nghi chứa dữ liệu đo.
# Dữ liệu QM3 có thể lưu dạng "dài": mỗi dòng = 1 đặc tính + 1 giá trị, nên
# ngoài tên cột Eis còn tìm cột kiểu WAARDE/VALUE/KENMERK.
KEYWORD_GROUPS = {
    "time": r"MEETMOMENT|MOMENT|TIJD|DATUM|DATE|TIME|ZEIT",
    "charge": r"CHARGE|BATCH|LOT",
    "operation": r"OPERA|BEWERK|STAP|STEP|ARBEITSGANG|AG_?NR|OPNR",
    "measure": r"EIS|WAARDE|VALUE|MEETW|MESSW|KENMERK|MERKMAL|CHARACT|RESULT",
    "material": r"MATERI|ARTIKEL|SACHN|PART|PRODUCT|TYPE|FB",
}


def score_tables(cols: pd.DataFrame) -> pd.DataFrame:
    rank = cols.groupby(["OWNER", "TABLE_NAME"])["COLUMN_NAME"].apply(list).reset_index()
    for key, pat in KEYWORD_GROUPS.items():
        rank[f"has_{key}"] = rank["COLUMN_NAME"].map(
            lambda names, p=pat: any(re.search(p, str(n)) for n in names)
        )
    flag_cols = [f"has_{k}" for k in KEYWORD_GROUPS]
    rank["score"] = rank[flag_cols].sum(axis=1)
    rank["n_columns"] = rank["COLUMN_NAME"].map(len)
    rank["all_columns"] = rank.pop("COLUMN_NAME").map(", ".join)
    return rank.sort_values(["score", "n_columns"], ascending=[False, False]).reset_index(drop=True)


def discover_schema(
    cfg: Dict[str, Any],
    runner: Optional[QueryRunner] = None,
    sample_tables: int = 15,
    sample_rows: int = 20,
) -> Path:
    """Dò toàn bộ bảng/view/synonym user QM3R đọc được + lấy vài dòng mẫu.

    Chỉ đọc metadata và tối đa `sample_rows` dòng mỗi bảng.
    """
    scfg = cfg[SOURCE_KEY]
    sql = strip_sql_comments(
        Path(scfg.get("discover_query_file", "sql/source2_discover_qm3.sql")).read_text(encoding="utf-8")
    )
    runner = runner or make_oracle_runner(scfg)
    cols = runner(sql, {})
    cols.columns = [c.upper() for c in cols.columns]
    rank = score_tables(cols)

    sheets: Dict[str, pd.DataFrame] = {"table_ranking": rank, "all_columns": cols}

    syn_sql = strip_sql_comments(Path("sql/source2_discover_synonyms.sql").read_text(encoding="utf-8"))
    try:
        syn = runner(syn_sql, {})
        sheets["synonyms"] = syn
        print(f"[Nguồn 2] {len(syn)} synonym trỏ tới bảng ngoài schema hệ thống")
    except Exception as exc:  # noqa: BLE001
        print(f"[Nguồn 2] Không đọc được synonym: {exc}")

    samples = []
    for _, row in rank.head(sample_tables).iterrows():
        name = f'"{row["OWNER"]}"."{row["TABLE_NAME"]}"'
        try:
            df = runner(f"SELECT * FROM {name} WHERE ROWNUM <= {int(sample_rows)}", {})
            samples.append((row["TABLE_NAME"], df))
            print(f"[Nguồn 2] Mẫu {name}: {len(df)} dòng, {len(df.columns)} cột")
        except Exception as exc:  # noqa: BLE001
            print(f"[Nguồn 2] Không đọc được mẫu {name}: {exc}")

    path = output_dir(cfg, SOURCE_KEY) / "_qm3_schema_discovery.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path) as xw:
        for sheet, df in sheets.items():
            df.to_excel(xw, sheet_name=sheet, index=False)
        used = set(sheets)
        for table, df in samples:
            sheet = ("s_" + table)[:31]
            i = 2
            while sheet in used:
                sheet = f"s{i}_{table}"[:31]
                i += 1
            used.add(sheet)
            _excel_safe(df).to_excel(xw, sheet_name=sheet, index=False)

    print(f"\n[Nguồn 2] {len(cols)} cột trong {len(rank)} bảng/view -> {path}")
    show = ["OWNER", "TABLE_NAME", "score", "n_columns"] + [f"has_{k}" for k in KEYWORD_GROUPS]
    print(rank[show].head(20).to_string(index=False))
    return path


def _excel_safe(df: pd.DataFrame) -> pd.DataFrame:
    """LOB/bytes/timezone không ghi được ra Excel -> đổi sang chuỗi."""
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: v if v is None or isinstance(v, (str, int, float)) else str(v)[:500])
        elif isinstance(df[c].dtype, pd.DatetimeTZDtype):
            df[c] = df[c].dt.tz_localize(None)
    return df


# "Eis" (tiếng Hà Lan) = "Requirement". KURZTEXT trong QM3 có dạng
# "Requirement 1; 24/6" hoặc "Requirement 9; 24/6 1.5" -> lấy số ngay sau chữ.
_EIS_RE = re.compile(r"^\s*(?:EIS|REQUIREMENT)\s*[-_ ]?\s*(\d+)(?!\d)", re.IGNORECASE)


def requirement_number(kurztext: Any) -> Optional[int]:
    if pd.isna(kurztext):
        return None
    m = _EIS_RE.match(str(kurztext))
    return int(m.group(1)) if m else None


def characteristic_label(kurztext: Any, merknr: Any, rename: Optional[Dict[str, str]] = None) -> str:
    """Tên cột cho 1 đặc tính: ưu tiên map trong config, rồi 'Eis N', rồi KURZTEXT."""
    text = "" if pd.isna(kurztext) else str(kurztext).strip()
    code = "" if pd.isna(merknr) else str(merknr).strip()
    rename = rename or {}
    for key in (code, text):
        if key and key in rename:
            return rename[key]
    n = requirement_number(text)
    if n is not None:
        return f"Eis {n}"
    return text or f"MERK_{code}"


def pivot_production(
    long: pd.DataFrame,
    rename: Optional[Dict[str, str]] = None,
    required_columns: Optional[list[str]] = None,
) -> pd.DataFrame:
    """Xoay dữ liệu dài -> 1 dòng / mẫu (PRUEFLOS + PROBENR).

    MEETMOMENT = thời điểm lấy mẫu (QAIPP), thiếu thì lấy lần đo sớm nhất.
    Mỗi đặc tính = trung bình các chi tiết (STUECKNR) trong mẫu đó.
    """
    required_columns = required_columns or []
    if long.empty:
        return pd.DataFrame(columns=["MEETMOMENT", "CHARGE", "PRUEFLOS", "PROBENR", *required_columns])
    df = long.copy()
    df["MESSWERT"] = pd.to_numeric(df["MESSWERT"], errors="coerce")
    df["CHAR_LABEL"] = [characteristic_label(k, m, rename) for k, m in zip(df["KURZTEXT"], df["MERKNR"])]
    keys = ["PRUEFLOS", "PROBENR"]

    head = df.groupby(keys, dropna=False).agg(
        SAMPLE_TIME=("SAMPLE_TIME", "min"),
        MEASURE_TIME=("MEASURE_TIME", "min"),
        CHARGE=("CHARGE", "first"),
        MASCHINE=("MASCHINE", "first"),
    )
    head["MEETMOMENT"] = pd.to_datetime(head["SAMPLE_TIME"], errors="coerce").fillna(
        pd.to_datetime(head["MEASURE_TIME"], errors="coerce")
    )
    values = df.pivot_table(index=keys, columns="CHAR_LABEL", values="MESSWERT", aggfunc="mean", dropna=False)
    values.columns.name = None
    for col in required_columns:  # loại hàng không đo Requirement này -> cột trống
        if col not in values.columns:
            values[col] = float("nan")

    # "Eis 1, Eis 2, ..." xếp theo số, các đặc tính khác xếp sau
    def _order(c: str):
        m = re.match(r"^Eis (\d+)$", c)
        return (0, int(m.group(1)), "") if m else (1, 0, c)

    values = values[sorted(values.columns, key=_order)]
    wide = head[["MEETMOMENT", "CHARGE", "MASCHINE"]].join(values).reset_index()
    first = ["MEETMOMENT", "CHARGE"]
    wide = wide[first + [c for c in wide.columns if c not in first]]
    return wide.sort_values("MEETMOMENT", kind="stable").reset_index(drop=True)


def characteristic_catalog(long: pd.DataFrame, rename: Optional[Dict[str, str]] = None) -> pd.DataFrame:
    """Danh mục đặc tính đo ở operation này, để kiểm tra cột nào là Eis 1/2/4/5."""
    if long.empty:
        return pd.DataFrame()
    df = long.copy()
    df["MESSWERT"] = pd.to_numeric(df["MESSWERT"], errors="coerce")
    cat = (
        df.groupby(["MERKNR", "KURZTEXT", "VERWMERKM"], dropna=False)
        .agg(
            n_values=("MESSWERT", "size"),
            mean=("MESSWERT", "mean"),
            min=("MESSWERT", "min"),
            max=("MESSWERT", "max"),
            SOLLWERT=("SOLLWERT", "first"),
            TOL_LOW=("TOL_LOW", "first"),
            TOL_HIGH=("TOL_HIGH", "first"),
            UNIT=("UNIT", "first"),
        )
        .reset_index()
    )
    cat.insert(0, "column_in_output", [characteristic_label(k, m, rename) for k, m in zip(cat["KURZTEXT"], cat["MERKNR"])])
    return cat


def _add_calendar(df: pd.DataFrame, typ: str, fb: str) -> pd.DataFrame:
    df = df.copy()
    df.insert(0, "Type", typ)
    df.insert(1, "FB", fb)
    if "MEETMOMENT" in df.columns and not df.empty:
        df["MEETMOMENT"] = pd.to_datetime(df["MEETMOMENT"], errors="coerce")
        iso = df["MEETMOMENT"].dt.isocalendar()
        df["Year"] = iso["year"].astype("Int64")
        df["CW"] = iso["week"].astype("Int64")
    return df


def _write_production(path: Path, wide: pd.DataFrame, long: pd.DataFrame, catalog: pd.DataFrame) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if len(long) > EXCEL_MAX_ROWS:
        # dữ liệu dài quá giới hạn Excel -> ghi riêng ra CSV cạnh file Excel
        long_path = path.with_name(path.stem + "_long.csv")
        long.to_csv(long_path, index=False, encoding="utf-8-sig")
        print(f"[Nguồn 2]   dữ liệu dài {len(long)} dòng > giới hạn Excel -> {long_path}")
        long = long.head(0)
    with pd.ExcelWriter(path) as xw:
        wide.to_excel(xw, sheet_name="production", index=False)
        catalog.to_excel(xw, sheet_name="characteristics", index=False)
        if not long.empty:
            _excel_safe(long).to_excel(xw, sheet_name="long_values", index=False)
    return path


def fetch_source2(
    cfg: Dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    runner: Optional[QueryRunner] = None,
    only_fb: Optional[list[str]] = None,
) -> Dict[str, pd.DataFrame]:
    """Mỗi FB -> 1 file Excel gồm 3 sheet:
    production (1 dòng / mẫu, giống productiondata.xlsx cũ), characteristics
    (danh mục đặc tính), long_values (từng giá trị đo gốc).
    """
    scfg = cfg[SOURCE_KEY]
    mapping = load_material_mapping(cfg)
    if only_fb:
        mapping = mapping[mapping["FB"].isin(only_fb)].reset_index(drop=True)
        if mapping.empty:
            raise ValueError(f"Không có mã FB nào trong mapping khớp {only_fb}")
    start, end = resolve_date_range(cfg, date_from, date_to)
    sql = load_query(Path(scfg.get("query_file", "sql/source2_production_qm3.sql")))
    operation = str(scfg.get("operation", "4020")).strip()  # VORNR là cột CHAR
    rename = scfg.get("characteristic_names") or {}
    wanted = [int(n) for n in (scfg.get("requirements") or [])]  # rỗng = giữ tất cả
    wanted_cols = [f"Eis {n}" for n in wanted]

    print(f"[Nguồn 2] Oracle QM3 user {scfg['user']}, operation (VORNR) = {operation}")
    print(f"[Nguồn 2] Thời gian: {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M}")
    runner = runner or make_oracle_runner(scfg)

    out = output_dir(cfg, SOURCE_KEY)
    parts: Dict[str, pd.DataFrame] = {}
    summary = []
    for _, row in mapping.iterrows():
        fb, typ = row["FB"], row["Type"]
        t0 = dt.datetime.now()
        long = runner(sql, {"date_from": start, "date_to": end, "material": fb, "operation": operation})
        long.columns = [str(c).upper() for c in long.columns]
        catalog = characteristic_catalog(long, rename)
        if wanted and not long.empty:
            labels = [characteristic_label(k, m, rename) for k, m in zip(long["KURZTEXT"], long["MERKNR"])]
            keep = pd.Series(labels, index=long.index).isin(wanted_cols)
            catalog.insert(1, "selected", catalog["column_in_output"].isin(wanted_cols))
            long = long.loc[keep].reset_index(drop=True)
        wide = _add_calendar(pivot_production(long, rename, wanted_cols), typ, fb)
        if wanted and not catalog.empty:
            missing = [c for c in wanted_cols if c not in set(catalog["column_in_output"])]
            if missing:
                print(f"          ! FB {fb} ({typ}) không có {', '.join(missing)} ở op {operation} -> để cột trống")
        parts[fb] = wide
        secs = (dt.datetime.now() - t0).seconds
        print(f"[Nguồn 2] FB {fb} ({typ}): {len(long)} giá trị đo -> {len(wide)} mẫu ({secs}s)")
        if not catalog.empty:
            print("          đặc tính có trong QM3: " + ", ".join(catalog["KURZTEXT"].astype(str).unique()))
        label = f"{typ} (FB {fb})"
        if long.empty:
            summary.append((label, 0, Path("(không có dữ liệu, không tạo file)")))
            continue
        path = out / f"production_{safe_name(typ)}_{fb}_op{operation}.xlsx"
        summary.append((label, len(wide), _write_production(path, wide, long, catalog)))
    print_summary(f"Nguồn 2 - Production QM3 op {operation} (chia theo FB, số dòng = số mẫu)", summary)
    return parts
