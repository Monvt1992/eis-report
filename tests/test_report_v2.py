"""Test v0.6.0: join SDC, control limits, date_from theo nguồn, report end-to-end."""

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eis_report import datasets
from eis_report.sources.common import resolve_date_range
from eis_report.sources.history import HistoryStore
from eis_report.sources.sdc_join import classify, join_mix_sdc, summarize_sdc

ROOT = Path(__file__).resolve().parent.parent


def test_date_from_per_source_and_current_year():
    cfg = {"date_range": {"date_from": "current_year"}, "s1": {"date_from": "2022-01-01"}, "s2": {}}
    now = dt.datetime(2026, 9, 30, 12)
    assert resolve_date_range(cfg, now=now, source_key="s1")[0] == dt.datetime(2022, 1, 1)
    assert resolve_date_range(cfg, now=now, source_key="s2")[0] == dt.datetime(2026, 1, 1)
    assert resolve_date_range(cfg, date_from="2025-06-01", now=now, source_key="s1")[0] == dt.datetime(2025, 6, 1)


def test_classify_sdc_results():
    assert classify("SDC slip/SDC OK") == {"SDC_slip", "SDC_ok"}
    assert classify("SDC facet/loop breakage") == {"SDC_facet_loop"}
    assert classify("Element") == {"SDC_element"}
    assert classify("SDC_other failure") == {"SDC_other"}
    assert classify("Unbroken") == set()


def _sdc_rows():
    return pd.DataFrame({
        "Mix number": ["C636-501", "C636-501", "C601-100"],
        "Frequency": ["0K", "0K", "40K"],
        "Select for KPI": ["PC", "Repeat", "PC"],
        "SDC result": ["SDC facet/loop breakage", "SDC OK", "SDC OK"],
    })


def test_summarize_and_join_sdc():
    summ = summarize_sdc(_sdc_rows())
    r = summ.set_index("MixNo").loc["C636-501"]
    assert r["SDC_tests"] == 2 and r["SDC_facet_loop"] and r["SDC_ok"] and r["SDC_fail"]
    assert not summ.set_index("MixNo").loc["C601-100", "SDC_fail"]

    mix = pd.DataFrame({"MixNo": ["c636-501 ", "C601-100", "C699-999"], "WtAvgEis2": [1.0, 2.0, 3.0]})
    j = join_mix_sdc(mix, summ)
    assert len(j) == 3  # left join, không nhân dòng
    assert j["SDC_fail"].tolist() == [True, False, False]
    assert j["SDC_tests"].tolist() == [2, 1, 0]


def test_control_limits_from_real_sdc_file():
    cfg = {"report": {"control_limits": {"file": str(ROOT / "data/SDC_result.xlsx"), "sheet": "Control_Limit"}}}
    lim = datasets.load_control_limits(cfg)
    by_year = datasets.limits_for(lim, "30/12", "WtAvgEis2")
    assert by_year[2025] == (-1.5, 1.5) and by_year[2026] == (-1.5, 1.3)
    assert datasets.limits_for(lim, "30/12", "WtAvgEis4")[2026] == (None, 7.0)
    assert datasets.limits_for(lim, "30/12", "WtAvgEis1") == {}  # "-" = không có giới hạn
    assert datasets.limits_for(lim, "24/6", "WtAvgEis2") == {}


def test_add_eis14():
    df = pd.DataFrame({"Eis 1": [-1.0], "Eis 2": [-2.0], "Eis 4": [3.0]})
    assert datasets.add_eis14(df, "Eis 1", "Eis 2", "Eis 4", "Eis 14")["Eis 14"].iloc[0] == pytest.approx(2.0)


@pytest.fixture
def cfg(tmp_path):
    mapping = tmp_path / "mapping.xlsx"
    pd.DataFrame({"Type": ["30/12", "24/6"], "FB": ["0320800156", "0320800353"],
                  "Mix": ["0320800292", "0320800360"]}).to_excel(mapping, sheet_name="material_mapping", index=False)
    sdc = tmp_path / "sdc.xlsx"
    with pd.ExcelWriter(sdc) as xw:
        pd.DataFrame({"Belt type": ["901082-L-TbP"] * 3, "Frequency": ["0K"] * 3,
                      "Mix number": ["C610-501", "C620-501", "C505-501"], "Select for KPI": ["PC"] * 3,
                      "Test Order": ["T"] * 3, "PCP Running hours/SDC status": ["EOT"] * 3,
                      "Breakage infor.": ["x"] * 3,
                      "SDC result": ["SDC element breakage", "SDC OK", "SDC slip"]}).to_excel(xw, sheet_name="SDC_Result", index=False)
        pd.DataFrame({"Element type": ["30/12"], "Variable": ["WtAvgEis2"], "Group": [2026],
                      "LTL": [-1.5], "UTL": [1.3]}).to_excel(xw, sheet_name="Control_Limit", index=False)
    return {
        "material_mapping": {"file": str(mapping), "sheet": "material_mapping"},
        "output_dir": str(tmp_path / "raw"),
        "history": {"dir": str(tmp_path / "hist")},
        "source2_production": {"operation": "4020", "requirements": [1, 2, 3, 4, 5]},
        "source3_sdc": {"file": str(sdc), "sheet": "SDC_Result"},
        "report": {
            "output_pptx": str(tmp_path / "out" / "r_{date}.pptx"), "charts_dir": str(tmp_path / "out" / "charts"),
            "template": "", "current_year": 2026, "milestone": {"cw": 37, "year": 2026},
            "task3": {"moving_average_window": 5},
            "control_limits": {"file": str(sdc), "sheet": "Control_Limit"},
            "style": {"dpi": 40},
        },
    }


def _seed_history(cfg):
    rng = np.random.default_rng(1)
    hist = Path(cfg["history"]["dir"])
    rows = []
    for year in (2025, 2026):
        for cw in range(1, 39 if year == 2026 else 53):
            for k in range(3):
                d = pd.Timestamp(dt.date.fromisocalendar(year, cw, 1)) + pd.Timedelta(hours=k)
                rows.append({"MatNo": "0320800292", "MixNo": f"C{year % 10}{cw:02d}-5{k:02d}", "MixCreateTime": d,
                             **{f"WtAvgEis{i}": rng.normal() for i in (1, 2, 3, 4, 5)}, "WtAvgEis14": rng.normal()})
    HistoryStore(hist / "source1_mix_result", "0320800292", ["MatNo", "MixNo", "MixCreateTime"]).add(
        pd.DataFrame(rows), (dt.datetime(2022, 1, 1), dt.datetime(2026, 9, 30)))
    long = []
    for i, d in enumerate(pd.date_range("2026-01-05", "2026-09-28", freq="7D")):
        for merk, n in (("0010", 1), ("0020", 2), ("0040", 4)):
            for piece in (1, 2, 3):
                long.append({"PRUEFLOS": f"L{i}", "OPERATION": "4020", "MERKNR": merk, "KURZTEXT": f"Requirement {n}; 30/12",
                             "PROBENR": "000001", "STUECKNR": piece, "MESSWERT": rng.normal(), "MASCHINE": None,
                             "MEASURE_TIME": d, "SAMPLE_TIME": d, "CHARGE": f"C{i}"})
    HistoryStore(hist / "source2_production", "0320800156_op4020",
                 ["PRUEFLOS", "OPERATION", "MERKNR", "PROBENR", "STUECKNR"]).add(
        pd.DataFrame(long), (dt.datetime(2026, 1, 1), dt.datetime(2026, 9, 30)))


def test_report_end_to_end(cfg):
    from pptx import Presentation

    from eis_report.report_v2 import build_report

    _seed_history(cfg)
    pptx = build_report(cfg)
    charts = Path(cfg["report"]["charts_dir"])
    names = sorted(p.name for p in (charts / "30-12").glob("*.png"))
    # Task 1: Eis 1, 2, 4, 14 (không có Eis 3, 5); Task 2 + 3: đủ 6 biến
    assert [n for n in names if n.startswith("task1")] == ["task1_Eis_1.png", "task1_Eis_14.png", "task1_Eis_2.png", "task1_Eis_4.png"]
    assert len([n for n in names if n.startswith("task2")]) == 6
    assert len([n for n in names if n.startswith("task3")]) == 6
    assert not (charts / "24-6").exists() or not list((charts / "24-6").glob("*.png"))  # 24/6 chưa có dữ liệu
    prs = Presentation(pptx)
    assert len(prs.slides) == 1 + 2 + 16  # title + 2 section + 16 chart


def test_cli_skip_fetch_runs_report(cfg, tmp_path, monkeypatch):
    import yaml

    from eis_report.cli import main

    _seed_history(cfg)
    cfg["report"]["types"] = ["30/12"]
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    assert main(["--config", str(p), "--skip-fetch"]) == 0
    assert list((tmp_path / "out").glob("r_*.pptx"))
    assert "report" in (Path(cfg["history"]["dir"]) / "_run_log.txt").read_text(encoding="utf-8")


def _all_text(pptx_path):
    from pptx import Presentation

    return " ".join(sh.text_frame.text for s in Presentation(pptx_path).slides
                    for sh in s.shapes if sh.has_text_frame)


def test_v1_default_has_no_milestone(cfg):
    from eis_report import charts
    from eis_report.report_v2 import build_report, report_settings

    _seed_history(cfg)
    assert not charts.milestone_enabled(report_settings(cfg)["milestone"])  # mặc định v1.0.0: tắt
    text = _all_text(build_report(cfg))
    assert "4M" not in text and "mốc" not in text


def test_milestone_can_be_switched_back_on(cfg):
    from eis_report.report_v2 import build_report

    _seed_history(cfg)
    cfg["report"]["milestone"]["enabled"] = True
    cfg["report"]["task1"] = {"enabled": False}
    cfg["report"]["task3"] = {"enabled": False}
    assert "4M Implement" in _all_text(build_report(cfg))


def test_background_single_color_when_disabled(tmp_path):
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_hex

    from eis_report import charts

    df = pd.DataFrame({"CW": [1, 1, 2, 2, 40, 40], "v": [1.0, 2, 3, 4, 5, 6]})
    seen = {}
    orig = plt.Figure.savefig

    def spy(self, *a, **k):
        ax = self.axes[0]
        seen["face"] = to_hex(ax.get_facecolor())
        seen["spans"] = len(ax.patches) - len([p for p in ax.patches if p.get_label() == "_nolegend_"])
        seen["vlines"] = [l for l in ax.lines if l.get_linestyle() == "--"]
        return orig(self, *a, **k)

    plt.Figure.savefig = spy
    try:
        charts.boxplot_by_cw(df, "v", "CW", "t", {"enabled": False, "background_color": "#dce9f7"},
                             {"dpi": 30}, tmp_path / "b.png")
    finally:
        plt.Figure.savefig = orig
    assert seen["face"] == "#dce9f7"
    assert seen["vlines"] == []  # không có đường mốc đỏ
