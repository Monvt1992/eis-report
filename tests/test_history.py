"""Test lưu lịch sử + chỉ query phần mới (nguồn 1 và 2)."""

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from eis_report.sources.history import HistoryStore, plan_windows
from eis_report.sources.source1_mix import fetch_source1
from eis_report.sources.source2_production import fetch_source2

D = dt.datetime
DAY = dt.timedelta(days=1)
MONTH = dt.timedelta(days=31)
ROOT = Path(__file__).resolve().parent.parent


def test_plan_no_history_is_chunked():
    w = plan_windows(None, D(2026, 1, 1), D(2026, 3, 15), 2 * DAY, MONTH)
    assert w[0] == (D(2026, 1, 1), D(2026, 2, 1)) and w[-1][1] == D(2026, 3, 15)
    assert all(a < b for a, b in w) and all(w[i][1] == w[i + 1][0] for i in range(len(w) - 1))


def test_plan_only_tail_with_overlap():
    cov = (D(2026, 1, 1), D(2026, 9, 28, 10))
    assert plan_windows(cov, D(2026, 1, 1), D(2026, 9, 29, 16), 2 * DAY, MONTH) == [
        (D(2026, 9, 26, 10), D(2026, 9, 29, 16))
    ]


def test_plan_earlier_start_fetches_head_backwards_then_tail():
    cov = (D(2026, 3, 1), D(2026, 9, 28))
    w = plan_windows(cov, D(2026, 1, 1), D(2026, 9, 29), 2 * DAY, MONTH)
    assert w[0][1] == D(2026, 3, 1)  # đoạn sát lịch sử trước -> luôn liên tục
    assert w[1][1] == w[0][0] and w[1][0] == D(2026, 1, 1)
    assert w[-1] == (D(2026, 9, 26), D(2026, 9, 29))


def test_plan_disjoint_request_never_leaves_gap():
    cov = (D(2026, 1, 1), D(2026, 2, 1))
    w = plan_windows(cov, D(2026, 5, 1), D(2026, 5, 10), 2 * DAY, MONTH)
    assert w[0][0] == D(2026, 1, 30)  # nối tiếp lịch sử, không nhảy tới 1/5


def test_store_merge_replaces_duplicates(tmp_path):
    st = HistoryStore(tmp_path, "x", ["k"])
    st.add(pd.DataFrame({"k": [1, 2], "v": [10, 20]}), (D(2026, 1, 1), D(2026, 1, 5)))
    full, added = st.add(pd.DataFrame({"k": [2, 3], "v": [21, 30]}), (D(2026, 1, 3), D(2026, 1, 8)))
    assert added == 1
    assert full.set_index("k")["v"].to_dict() == {1: 10, 2: 21, 3: 30}
    assert st.coverage() == (D(2026, 1, 1), D(2026, 1, 8))


# ------------------------------------------------------------------ nguồn 1
@pytest.fixture
def cfg(tmp_path):
    mapping = tmp_path / "mapping.xlsx"
    pd.DataFrame({"Type": ["24/6"], "FB": ["0320800353"], "Mix": ["0320800360"]}).to_excel(
        mapping, sheet_name="material_mapping", index=False
    )
    return {
        "date_range": {"date_from": "2026-01-01", "date_to": "2026-03-31"},
        "material_mapping": {"file": str(mapping), "sheet": "material_mapping"},
        "output_dir": str(tmp_path / "raw"),
        "history": {"dir": str(tmp_path / "hist"), "overlap_days": 2, "chunk_days": 31},
        "source1_mix_result": {"server": "s", "database": "d", "query_file": str(ROOT / "sql/source1_mix_result.sql"), "subdir": "s1"},
        "source2_production": {"user": "u", "dsn": "x", "operation": "4020", "requirements": [1],
                               "query_file": str(ROOT / "sql/source2_production_qm3.sql"), "subdir": "s2"},
    }


def _mix_db():
    """Giả lập bảng Mix: 1 mix mỗi ngày từ 1/1 tới 31/3."""
    days = pd.date_range("2026-01-01 08:00", "2026-03-31 08:00", freq="D")
    return pd.DataFrame({"MatNo": "0320800360", "MixNo": [f"C6{i:02d}-{d.dayofyear:03d}" for i, d in enumerate(days)],
                         "MixCreateTime": days, "WtAvgEis2": range(len(days))})


def _mix_runner(db, calls):
    def run(sql, p):
        calls.append((p["date_from"], p["date_to"]))
        t = db["MixCreateTime"]
        return db.loc[(t >= p["date_from"]) & (t < p["date_to"]) & db["MatNo"].isin(p["materials"])].copy()
    return run


def test_source1_second_run_only_queries_new(cfg):
    db = _mix_db()
    calls = []
    parts = fetch_source1(cfg, date_to="2026-02-15", runner=_mix_runner(db, calls))
    assert len(parts["0320800360"]) == 46 and len(calls) == 2  # 1/1..15/2 (trọn ngày 15/2), 2 đoạn

    calls.clear()
    parts = fetch_source1(cfg, date_to="2026-03-31", runner=_mix_runner(db, calls))
    assert len(calls) == 2  # chỉ phần đuôi (từ 14/2, chia 2 đoạn), không query lại tháng 1
    assert calls[0][0] == D(2026, 2, 14)  # 16/2 - 2 ngày overlap
    assert len(parts["0320800360"]) == 90
    assert parts["0320800360"]["MixNo"].is_unique

    calls.clear()
    fetch_source1(cfg, date_to="2026-03-31", runner=_mix_runner(db, calls), full=True)
    assert calls[0][0] == D(2026, 1, 1)  # --full query lại từ đầu


def test_source1_resumes_after_interrupt(cfg):
    db = _mix_db()
    calls = []
    base = _mix_runner(db, calls)

    def flaky(sql, p):
        if len(calls) == 1:  # đoạn thứ 2 lỗi mạng
            calls.append("fail")
            raise ConnectionError("mất mạng")
        return base(sql, p)

    with pytest.raises(ConnectionError):
        fetch_source1(cfg, runner=flaky)
    calls.clear()
    parts = fetch_source1(cfg, runner=_mix_runner(db, calls))
    assert calls[0][0] == D(2026, 1, 30)  # chạy tiếp từ cuối tháng 1 (trừ overlap), không từ 1/1
    assert len(parts["0320800360"]) == 90


def test_source1_no_db_connection_when_nothing_new(cfg):
    db = _mix_db()
    fetch_source1(cfg, date_from="2026-01-01", date_to="2026-01-20", runner=_mix_runner(db, []))

    def must_not_run(sql, p):
        raise AssertionError("không được query")

    parts = fetch_source1(cfg, date_from="2026-01-05", date_to="2026-01-10", runner=must_not_run)
    assert len(parts["0320800360"]) == 6  # 5/1..10/1 trọn ngày


# ------------------------------------------------------------------ nguồn 2
def _qm3_db():
    rows = []
    for d in pd.date_range("2026-01-01 06:00", "2026-03-31 06:00", freq="D"):
        for piece in (1, 2, 3):
            rows.append({"PRUEFLOS": f"1300{d:%m%d}", "OPERATION": "4020", "MERKNR": "0010",
                         "KURZTEXT": "Requirement 1; 24/6", "VERWMERKM": "1", "PROBENR": "000001",
                         "STUECKNR": piece, "MESSWERT": float(piece), "BEWERTUNG": "A", "MASCHINE": None,
                         "MEASURE_TIME": d, "SAMPLE_TIME": d, "CHARGE": f"{d:%y%m%d}A001", "CHARG": None,
                         "SOLLWERT": None, "TOL_LOW": None, "TOL_HIGH": None, "UNIT": "MIM"})
    return pd.DataFrame(rows)


def test_source2_incremental(cfg):
    db = _qm3_db()
    calls = []

    def run(sql, p):
        calls.append(p["date_from"])
        t = db["MEASURE_TIME"]
        return db.loc[(t >= p["date_from"]) & (t < p["date_to"])].copy()

    parts = fetch_source2(cfg, date_to="2026-03-01", runner=run)
    assert len(parts["0320800353"]) == 60  # 1/1..1/3 trọn ngày
    calls.clear()
    parts = fetch_source2(cfg, date_to="2026-03-31", runner=run)
    assert calls[0] == D(2026, 2, 28) and len(calls) == 2  # chỉ phần mới (từ 2/3 - 2 ngày overlap), chia đoạn 31 ngày
    wide = parts["0320800353"]
    assert len(wide) == 90 and wide["CHARGE"].is_unique  # 1/1..31/3
    assert wide["Eis 1"].eq(2.0).all()  # trung bình 3 chi tiết, không bị nhân đôi do overlap
    assert (Path(cfg["history"]["dir"]) / "source2_production" / "0320800353_op4020.state.json").exists()


def test_empty_result_does_not_mark_range_as_done(tmp_path):
    """Lỗi thật trên máy: query ra 0 dòng vẫn bị ghi 'đã có 2022 -> nay'."""
    st = HistoryStore(tmp_path, "x", ["k"])
    st.add(pd.DataFrame(columns=["k"]), (D(2022, 1, 1), D(2026, 9, 30)))
    assert st.coverage() is None  # lần sau phải query lại toàn bộ
    assert plan_windows(st.coverage(), D(2022, 1, 1), D(2026, 9, 30), 2 * DAY, MONTH)[0][0] == D(2022, 1, 1)


def test_empty_early_chunks_then_data_keeps_full_coverage(tmp_path):
    st = HistoryStore(tmp_path, "x", ["k"])
    st.add(pd.DataFrame(columns=["k"]), (D(2022, 1, 1), D(2022, 2, 1)))   # tháng đầu chưa sản xuất
    st.add(pd.DataFrame({"k": [1]}), (D(2022, 2, 1), D(2022, 3, 1)))
    assert st.coverage() == (D(2022, 1, 1), D(2022, 3, 1))


def test_source1_rerun_after_empty_first_run_queries_everything(cfg):
    calls = []

    def empty(sql, p):
        calls.append(p["date_from"])
        return pd.DataFrame(columns=["MatNo", "MixNo", "MixCreateTime", "WtAvgEis2"])

    fetch_source1(cfg, runner=empty)
    first = len(calls)
    calls.clear()
    fetch_source1(cfg, runner=_mix_runner(_mix_db(), calls))
    assert calls[0][0] == D(2026, 1, 1) and len(calls) == first  # query lại từ đầu, không chỉ 2 ngày cuối


def test_probe_marks_mapping_matches(cfg, capsys):
    from eis_report.sources.source1_mix import probe_source1

    def fake(sql, p):
        assert "GROUP BY" in sql and set(p) == {"date_from"}
        return pd.DataFrame({"MatNo": ["320800353", "0320800451"], "n_mix": [10, 900],
                             "first_mix": [D(2026, 1, 2)] * 2, "last_mix": [D(2026, 9, 29)] * 2,
                             "example_mixno": ["C601-501", "C601-502"]})

    df = probe_source1(cfg, runner=fake)
    assert df.set_index("MatNo").loc["0320800353", "match_mapping"] == "FB của 24/6"
    out = capsys.readouterr().out
    assert "Mix trong mapping không thấy trong bảng: 24/6 (Mix 0320800360)" in out
