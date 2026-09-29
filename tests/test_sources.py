"""Test bước thu thập dữ liệu 3 nguồn, không cần kết nối DB thật."""

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from eis_report.sources.common import resolve_date_range, safe_name
from eis_report.sources.mapping import load_material_mapping, normalize_material
from eis_report.sources.source1_mix import fetch_source1
from eis_report.sources.source2_production import fetch_source2, load_query
from eis_report.sources.source3_sdc import clean_sdc

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def cfg(tmp_path):
    mapping = tmp_path / "mapping.xlsx"
    pd.DataFrame(
        {"Type": ["24/6", "24/9 AVO"], "FB": ["0320800353", "0320800410"], "Mix": ["0320800360", "0320800418"]}
    ).to_excel(mapping, sheet_name="material_mapping", index=False)
    sql2 = tmp_path / "q2.sql"
    sql2.write_text(
        "-- comment <NOT_A_PLACEHOLDER>\nSELECT * FROM T WHERE m = :material AND op = :operation "
        "AND t >= :date_from AND t < :date_to;"
    )
    return {
        "date_range": {"date_from": "2026-01-01", "date_to": "2026-09-30"},
        "material_mapping": {"file": str(mapping), "sheet": "material_mapping"},
        "output_dir": str(tmp_path / "raw"),
        "history": {"dir": str(tmp_path / "hist"), "chunk_days": 400},  # 1 lần query / mã
        "source1_mix_result": {"server": "s", "database": "d", "query_file": str(ROOT / "sql/source1_mix_result.sql"), "subdir": "s1"},
        "source2_production": {"user": "u", "dsn": "x", "operation": 4020, "query_file": str(sql2), "subdir": "s2"},
    }


def test_normalize_material_keeps_leading_zero():
    assert normalize_material(320800353) == "0320800353"
    assert normalize_material("0320800353") == "0320800353"
    assert normalize_material(320800353.0) == "0320800353"


def test_real_mapping_file_loads():
    m = load_material_mapping({"material_mapping": {"file": str(ROOT / "config/material_mapping.xlsx")}})
    assert len(m) == 6
    assert m["Mix"].str.len().eq(10).all() and m["FB"].str.len().eq(10).all()


def test_date_range_defaults_and_inclusive_end(cfg):
    start, end = resolve_date_range(cfg)
    assert start == dt.datetime(2026, 1, 1)
    assert end == dt.datetime(2026, 10, 1)  # trọn ngày 30/9
    _, end_now = resolve_date_range({"date_range": {"date_from": "2026-01-01"}}, now=dt.datetime(2026, 9, 29, 11))
    assert end_now == dt.datetime(2026, 9, 29, 11)


def test_safe_name():
    assert safe_name("24/9 AVO") == "24-9_AVO"


def test_source1_splits_by_mix(cfg):
    seen = []

    def fake_runner(sql, params):
        seen.append(params)
        return pd.DataFrame(
            {
                "MatNo": ["0320800360", "0320800360", "320800418"],  # mất số 0 đầu vẫn map đúng
                "MixNo": ["C601-501", "C602-502", "C636-501"],
                "MixCreateTime": [dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 9), dt.datetime(2026, 9, 1)],
                "WtAvgEis2": [1.0, 2.0, 3.0],
            }
        )

    parts = fetch_source1(cfg, runner=fake_runner)
    assert [p["materials"] for p in seen] == [["0320800360"], ["0320800418"]]  # query riêng từng Mix
    assert seen[0]["date_from"] == dt.datetime(2026, 1, 1)
    assert len(parts["0320800360"]) == 2 and len(parts["0320800418"]) == 1
    assert parts["0320800418"]["Type"].iloc[0] == "24/9 AVO"
    assert parts["0320800418"]["MixCW"].iloc[0] == 36
    out = Path(cfg["output_dir"]) / "s1"
    assert (out / "mix_24-6_0320800360.xlsx").exists()
    assert (out / "mix_24-9_AVO_0320800418.xlsx").exists()
    assert (out / "mix_ALL.xlsx").exists()


def test_source1_sql_compiles_with_expanding_in_list():
    from sqlalchemy import bindparam, text
    from sqlalchemy.dialects import mssql

    sql = (ROOT / "sql/source1_mix_result.sql").read_text(encoding="utf-8")
    stmt = text(sql).bindparams(bindparam("materials", expanding=True))
    stmt = stmt.bindparams(materials=["0320800360", "0320800418"], date_from=dt.datetime(2026, 1, 1), date_to=dt.datetime(2026, 9, 30))
    compiled = stmt.compile(dialect=mssql.dialect(), compile_kwargs={"render_postcompile": True})
    compiled_sql = " ".join(str(compiled).split())
    assert "[ElementNEMaterialNumber] IN (" in compiled_sql
    assert "IN (:materials_1, :materials_2)" in compiled_sql  # mỗi mã Mix 1 tham số


def _fake_long(material):
    """Giả lập kết quả dạng dài của sql/source2_production_qm3.sql."""
    if material == "0320800410":
        return pd.DataFrame(columns=["PRUEFLOS", "OPERATION", "MERKNR", "KURZTEXT", "VERWMERKM", "PROBENR",
                                     "STUECKNR", "MESSWERT", "BEWERTUNG", "MASCHINE", "MEASURE_TIME",
                                     "SAMPLE_TIME", "CHARGE", "CHARG", "SOLLWERT", "TOL_LOW", "TOL_HIGH", "UNIT"])
    rows = []
    t = dt.datetime(2026, 9, 7, 8, 0)
    for merk, name, vals in [("0010", "EIS1", [0.1, 0.3, 0.5]), ("0020", "Eis 2", [-3, -4, -5]), ("0030", "Dicke", [1.0, 1.0, 1.0])]:
        for i, v in enumerate(vals, start=1):
            rows.append({"PRUEFLOS": "130000901346", "OPERATION": "4020", "MERKNR": merk, "KURZTEXT": name,
                         "VERWMERKM": "X", "PROBENR": "000312", "STUECKNR": i, "MESSWERT": v, "BEWERTUNG": "A",
                         "MASCHINE": "M1", "MEASURE_TIME": t + dt.timedelta(seconds=i), "SAMPLE_TIME": t,
                         "CHARGE": "260907A001", "CHARG": None, "SOLLWERT": None, "TOL_LOW": None,
                         "TOL_HIGH": None, "UNIT": "UM"})
    return pd.DataFrame(rows)


def test_source2_calls_once_per_fb_and_pivots(cfg):
    calls = []

    def fake_runner(sql, params):
        calls.append(params)
        return _fake_long(params["material"])

    cfg["source2_production"]["characteristic_names"] = {"Dicke": "Thickness"}
    cfg["source2_production"]["excel_long_values"] = True
    parts = fetch_source2(cfg, runner=fake_runner)
    assert [c["material"] for c in calls] == ["0320800353", "0320800410"]
    assert all(c["operation"] == "4020" for c in calls)  # VORNR là CHAR -> truyền chuỗi
    wide = parts["0320800353"]
    assert len(wide) == 1  # 1 mẫu
    row = wide.iloc[0]
    assert row["CHARGE"] == "260907A001" and row["CW"] == 37
    assert row["Eis 1"] == pytest.approx(0.3) and row["Eis 2"] == pytest.approx(-4)
    assert row["Thickness"] == pytest.approx(1.0)
    assert list(wide.columns[:4]) == ["Type", "FB", "MEETMOMENT", "CHARGE"]
    out = Path(cfg["output_dir"]) / "s2"
    book = pd.read_excel(out / "production_24-6_0320800353_op4020.xlsx", sheet_name=None)
    assert set(book) == {"production", "characteristics", "long_values"}
    assert len(book["long_values"]) == 9
    assert not list(out.glob("*0320800410*"))  # FB không có dữ liệu -> không tạo file


def test_source2_real_sql_has_no_placeholders_and_expected_binds():
    import re as _re

    q = load_query(ROOT / "sql/source2_production_qm3.sql")
    assert set(_re.findall(r":([A-Za-z_]\w*)", q)) == {"date_from", "date_to", "material", "operation"}


def test_source2_load_query_ignores_comments_and_semicolon(cfg):
    q = load_query(Path(cfg["source2_production"]["query_file"]))
    assert "NOT_A_PLACEHOLDER" not in q and not q.endswith(";")


def test_clean_sdc():
    raw = pd.DataFrame(
        {
            "Belt type": ["901082-L-TbP", "901094-L-HcP", None],
            "Frequency": ["0K", "400k", None],
            "Mix number": ["C636-501", "B952-636", None],
            "Select for KPI": ["PC", None, None],
            "Test Order": ["PC1", None, None],
            "PCP Running hours/SDC status": ["EOT", 28.3, None],
            "Breakage infor.": ["Unbroken", "Element", None],
            "SDC result": ["SDC OK", "SDC element breakage", None],
            "SDC OK": [None, None, None],
        }
    )
    df = clean_sdc(raw)
    assert len(df) == 2
    assert df["Frequency_k"].tolist() == [0, 400]
    assert df["MixCW"].iloc[0] == 36 and df["MixYear"].iloc[0] == 2026
    assert df["MixYear"].iloc[1] == 2019  # B952 -> 2019, không phải 2029
    assert "SDC OK" not in df.columns


def test_strip_sql_comments_removes_bind_names_in_comments():
    from eis_report.sources.common import strip_sql_comments

    sql = "-- :date_from here\nSELECT 1 -- :materials\nFROM t WHERE a = :x;\n"
    assert strip_sql_comments(sql) == "SELECT 1\nFROM t WHERE a = :x"


def test_source1_sql_sent_to_server_has_one_marker_per_param():
    """Lỗi thật v0.4.0 trên máy: comment chứa :date_from... làm tham số bị nhân đôi."""
    from sqlalchemy import bindparam, text
    from sqlalchemy.dialects import mssql

    from eis_report.sources.common import strip_sql_comments

    raw = "-- :date_from :date_to :materials\n" + (ROOT / "sql/source1_mix_result.sql").read_text(encoding="utf-8")
    stmt = text(strip_sql_comments(raw)).bindparams(bindparam("materials", expanding=True))
    stmt = stmt.bindparams(materials=["m"] * 6, date_from=dt.datetime(2026, 1, 1), date_to=dt.datetime(2026, 9, 29))
    compiled = stmt.compile(dialect=mssql.dialect(), compile_kwargs={"render_postcompile": True})
    assert len(compiled.construct_params()) == 8
    assert str(compiled).count(":") == 8


def test_discover_schema_ranks_and_samples(cfg, tmp_path, monkeypatch):
    from eis_report.sources.source2_production import discover_schema

    monkeypatch.chdir(ROOT)  # để đọc được sql/source2_discover_synonyms.sql
    cfg["output_dir"] = str(tmp_path / "raw")
    cfg["source2_production"]["discover_query_file"] = str(ROOT / "sql/source2_discover_qm3.sql")
    cols = pd.DataFrame(
        {
            "OWNER": ["QM3"] * 5 + ["QM3"],
            "TABLE_NAME": ["MEETDATA"] * 5 + ["HG_HISTORY"],
            "COLUMN_NAME": ["MEETMOMENT", "CHARGE", "BEWERKING", "KENMERK", "WAARDE", "COILCHARGE"],
            "DATA_TYPE": ["DATE", "VARCHAR2", "NUMBER", "VARCHAR2", "NUMBER", "VARCHAR2"],
            "COLUMN_ID": [1, 2, 3, 4, 5, 1],
        }
    )

    def fake_runner(sql, params):
        if "all_tab_columns" in sql:
            return cols
        if "all_synonyms" in sql:
            return pd.DataFrame(columns=["OWNER", "SYNONYM_NAME", "TABLE_OWNER", "TABLE_NAME", "DB_LINK"])
        return pd.DataFrame({"A": [1, 2], "B": [b"\x00", None]})

    path = discover_schema(cfg, runner=fake_runner)
    book = pd.read_excel(path, sheet_name=None)
    assert book["table_ranking"]["TABLE_NAME"].iloc[0] == "MEETDATA"
    assert {"all_columns", "synonyms", "s_MEETDATA", "s_HG_HISTORY"} <= set(book)


def test_requirement_names_map_to_eis():
    from eis_report.sources.source2_production import characteristic_label, requirement_number

    assert characteristic_label("Requirement 1; 24/6", "0010") == "Eis 1"
    assert characteristic_label("Requirement 11; 24/6", "0060") == "Eis 11"
    assert characteristic_label("Requirement 9; 24/6 1.5", "0050") == "Eis 9"
    assert characteristic_label("EIS2", "0020") == "Eis 2"
    assert characteristic_label("Dicke", "0070") == "Dicke"
    assert requirement_number("Requirement 12x") is None or requirement_number("Requirement 12x") == 12


def test_source2_keeps_only_requirements_1_to_5(cfg):
    base = _fake_long("0320800353")
    extra = base[base["MERKNR"] == "0010"].copy()
    extra["MERKNR"], extra["KURZTEXT"] = "0060", "Requirement 11; 24/6"
    long = pd.concat([base, extra], ignore_index=True)
    long.loc[long["MERKNR"] == "0010", "KURZTEXT"] = "Requirement 1; 24/6"
    long.loc[long["MERKNR"] == "0020", "KURZTEXT"] = "Requirement 2; 24/6"

    cfg["source2_production"]["requirements"] = [1, 2, 3, 4, 5]
    parts = fetch_source2(cfg, runner=lambda sql, p: long.copy() if p["material"] == "0320800353" else long.head(0))
    wide = parts["0320800353"]
    eis_cols = [c for c in wide.columns if str(c).startswith("Eis")]
    assert eis_cols == ["Eis 1", "Eis 2", "Eis 3", "Eis 4", "Eis 5"]
    assert wide["Eis 1"].iloc[0] == pytest.approx(0.3)
    assert wide[["Eis 3", "Eis 4", "Eis 5"]].isna().all().all()  # không đo -> cột trống
    assert "Dicke" not in wide.columns and "Eis 11" not in wide.columns
