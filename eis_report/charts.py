"""Matplotlib chart builders: CW boxplots and Eis timeseries."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.gridspec import GridSpec  # noqa: E402

from .cw import cw_label


def _apply_style(style_cfg: Dict[str, Any]) -> None:
    import logging

    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    # Fall back gracefully if the requested font (e.g. Calibri, common on
    # Windows) isn't installed on this machine.
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = [
        style_cfg.get("font_family", "Calibri"), "Arial", "DejaVu Sans", "Helvetica",
    ]
    plt.rcParams["axes.unicode_minus"] = False  # dấu "-" ASCII, không cần font dự phòng
    plt.rcParams["axes.titlesize"] = 16
    plt.rcParams["axes.labelsize"] = 12
    plt.rcParams["figure.dpi"] = style_cfg.get("dpi", 200)


def _milestone_split_date(
    dates: pd.Series,
    milestone_cfg: Dict[str, Any],
    group_milestones: Optional[Dict[Any, pd.Timestamp]] = None,
) -> Optional[pd.Timestamp]:
    """Resolve the actual calendar date that CW37 corresponds to for a
    (possibly multi-year) timeseries.

    Priority:
      1. explicit `milestone.date` in config
      2. explicit `milestone.year` (+ CW) in config
      3. a label in `group_milestones` (from the Group column) whose text
         matches the milestone title (e.g. "4M Implement") - this is the
         most reliable source since it's tied to the actual event, not just
         a recurring week number
      4. fallback: CW37 of the most recent year present in the data (a
         guess - configure `milestone.year` or `.date` for accuracy)
    """
    explicit_date = milestone_cfg.get("date")
    if explicit_date:
        return pd.Timestamp(explicit_date)

    cw = int(milestone_cfg.get("cw", 37))
    year = milestone_cfg.get("year")

    if year is None and group_milestones:
        title = str(milestone_cfg.get("title", "")).strip().lower()
        for label, d in group_milestones.items():
            if title and title in str(label).strip().lower():
                return pd.Timestamp(d)

    valid_dates = pd.to_datetime(dates, errors="coerce").dropna()
    if valid_dates.empty:
        return None

    if year is None:
        year = int(valid_dates.dt.year.max())

    monday = _dt.date.fromisocalendar(int(year), cw, 1)
    return pd.Timestamp(monday)


def milestone_enabled(milestone_cfg: Dict[str, Any]) -> bool:
    """`milestone.enabled: false` -> không vẽ mốc 4M, nền 1 màu (v1.0.0)."""
    return bool(milestone_cfg.get("enabled", True))


def milestone_items(milestone_cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Danh sách mốc cần vẽ: [{date, year, week, label}, ...].

    - `items` có sẵn (Eis milestone: đọc từ config/milestone.xlsx) -> dùng nguyên.
    - Không có `items` (luồng legacy): 1 mốc từ `cw` / `year` / `title` trong config.
    - `enabled: false` -> không có mốc nào.
    """
    if not milestone_enabled(milestone_cfg):
        return []
    if milestone_cfg.get("items") is not None:
        return list(milestone_cfg["items"])
    cw = int(milestone_cfg.get("cw", 37))
    return [{
        "date": milestone_date(milestone_cfg),
        "year": milestone_cfg.get("year"),
        "week": cw,
        "label": f"{milestone_cfg.get('title', '4M Implement')} (CW{cw})",
    }]


def _band_colors(milestone_cfg: Dict[str, Any]) -> Tuple[str, str]:
    return milestone_cfg.get("before_color", "#DCE9F7"), milestone_cfg.get("after_color", "#DFF3E1")


def _milestone_label(ax, x, label: str, k: int, milestone_cfg: Dict[str, Any], xycoords) -> None:
    """Chữ mốc phía trên trục; mốc thứ 2, 4... đặt cao hơn 1 dòng để không đè nhau."""
    ax.annotate(str(label), xy=(x, 1.0), xycoords=xycoords, xytext=(0, 4 + 14 * (k % 2)),
                textcoords="offset points", ha="center", va="bottom", fontsize=11, fontweight="bold",
                color=milestone_cfg.get("title_color", "#C00000"), annotation_clip=False)


def background_color(milestone_cfg: Dict[str, Any]) -> str:
    return milestone_cfg.get("background_color") or milestone_cfg.get("before_color", "#DCE9F7")


def boxplot_by_cw(
    df: pd.DataFrame,
    value_col: str,
    cw_col: str,
    title: str,
    milestone_cfg: Dict[str, Any],
    style_cfg: Dict[str, Any],
    out_path: str | Path,
    limits: Optional[Tuple[Optional[float], Optional[float]]] = None,
) -> Path:
    """Boxplot of `value_col` grouped by CW, with a mean-trend line and a
    before/after 4M-implementation split at `milestone_cfg['cw']`.
    `limits` = (LTL, UTL): vẽ đường giới hạn ngang (None = không có).
    """
    _apply_style(style_cfg)

    data = df[[cw_col, value_col]].dropna()
    cws: List[int] = sorted(data[cw_col].unique().tolist())
    groups = [data.loc[data[cw_col] == cw, value_col].values for cw in cws]
    positions = np.arange(1, len(cws) + 1)

    fig, ax = plt.subplots(
        figsize=(style_cfg.get("figure_width_in", 12.0), style_cfg.get("figure_height_in", 6.0))
    )

    # Mốc (milestone): mỗi mốc là 1 đường dọc tại ranh giới giữa CW cuối "trước
    # mốc" và CW đầu "từ mốc trở đi"; nền đổi màu xen kẽ tại mỗi mốc.
    items = sorted((it for it in milestone_items(milestone_cfg) if it.get("week") is not None),
                   key=lambda it: int(it["week"]))
    splits: List[Tuple[float, str]] = []
    for it in items:
        before_idx = [i for i, cw in enumerate(cws) if cw < int(it["week"])]
        splits.append(((max(before_idx) + 1.5) if before_idx else 0.5, str(it.get("label", ""))))
    if splits:
        edges = [0.5] + [x for x, _ in splits] + [len(cws) + 0.5]
        colors = _band_colors(milestone_cfg)
        for k in range(len(edges) - 1):
            if edges[k + 1] > edges[k]:
                ax.axvspan(edges[k], edges[k + 1], color=colors[k % 2], zorder=0)
    else:  # không có mốc -> nền 1 màu
        ax.set_facecolor(background_color(milestone_cfg))

    bp = ax.boxplot(
        groups,
        positions=positions,
        widths=0.6,
        patch_artist=True,
        showmeans=False,
        boxprops=dict(facecolor=style_cfg.get("box_color", "#4472C4"), alpha=0.75),
        medianprops=dict(color="black", linewidth=1.5),
        flierprops=dict(marker="o", markersize=3, alpha=0.5),
        zorder=3,
    )

    # Trend line across the mean of each CW group.
    means = [np.nanmean(g) if len(g) else np.nan for g in groups]
    ax.plot(
        positions,
        means,
        color=style_cfg.get("trend_color", "#ED7D31"),
        marker="o",
        markersize=4,
        linewidth=2,
        label="Trend (mean)",
        zorder=4,
    )

    if limits:
        _draw_limit_lines(ax, 0.5, len(cws) + 0.5, limits)

    for k, (split_x, label) in enumerate(splits):
        ax.axvline(split_x, color=milestone_cfg.get("line_color", "#C00000"), linewidth=2, linestyle="--", zorder=5)
        _milestone_label(ax, split_x, label, k, milestone_cfg, ("data", "axes fraction"))

    ax.set_xticks(positions)
    ax.set_xticklabels([cw_label(cw) for cw in cws], rotation=45, ha="right")
    ax.set_xlim(0.5, len(cws) + 0.5)
    ax.set_ylabel(value_col)
    ax.set_title(title, fontweight="bold", pad=10 + (16 if splits else 0) + (14 if len(splits) > 1 else 0))
    ax.legend(loc="upper left")
    ax.grid(axis="y", linestyle=":", alpha=0.5, zorder=1)

    fig.tight_layout()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=style_cfg.get("dpi", 200), bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return out_path


def _first_occurrence_labels(dates: pd.Series, labels: pd.Series) -> Dict[Any, pd.Timestamp]:
    """First date at which each distinct (non-null) label value appears."""
    out: Dict[Any, pd.Timestamp] = {}
    for d, lab in zip(dates, labels):
        if pd.isna(lab) or pd.isna(d):
            continue
        if lab not in out:
            out[lab] = d
    return out


def timeseries_with_ma(
    df: pd.DataFrame,
    date_col: str,
    value_col: str,
    title: str,
    milestone_cfg: Dict[str, Any],
    style_cfg: Dict[str, Any],
    out_path: str | Path,
    group_col: Optional[str] = None,
    ma_window: int = 5,
    stretch_after: bool = True,
    min_after_width_ratio: float = 0.35,
) -> Path:
    """Timeseries line chart with moving average, a before/after CW37 split
    (shaded blue/green, red milestone line+label) and optional extra
    milestones taken from `group_col` values.
    """
    _apply_style(style_cfg)

    data = df[[date_col, value_col] + ([group_col] if group_col else [])].copy()
    data[date_col] = pd.to_datetime(data[date_col], errors="coerce")
    data = data.dropna(subset=[date_col, value_col]).sort_values(date_col).reset_index(drop=True)

    data["_ma"] = data[value_col].rolling(window=ma_window, min_periods=1).mean()

    extra_milestones = (
        _first_occurrence_labels(data[date_col], data[group_col]) if group_col else {}
    )

    split_date = _milestone_split_date(data[date_col], milestone_cfg, extra_milestones)
    before = data[data[date_col] < split_date] if split_date is not None else data
    after = data[data[date_col] >= split_date] if split_date is not None else data.iloc[0:0]

    # Don't double-draw the 4M-implement milestone: it already gets the red
    # split line + title, so drop it from the plain grey Group annotations.
    _milestone_title_lower = str(milestone_cfg.get("title", "")).strip().lower()
    extra_milestones = {
        lab: d for lab, d in extra_milestones.items()
        if not (_milestone_title_lower and _milestone_title_lower in str(lab).strip().lower())
    }

    fig = plt.figure(
        figsize=(style_cfg.get("figure_width_in", 12.0), style_cfg.get("figure_height_in", 6.0))
    )

    use_split_panels = stretch_after and split_date is not None and not before.empty and not after.empty

    if use_split_panels:
        n_before, n_after = len(before), len(after)
        raw_ratio_after = n_after / max(n_before + n_after, 1)
        width_after = max(raw_ratio_after, min_after_width_ratio)
        width_before = 1 - width_after
        gs = GridSpec(1, 2, width_ratios=[width_before, width_after], wspace=0.04)
        ax_before = fig.add_subplot(gs[0, 0])
        ax_after = fig.add_subplot(gs[0, 1], sharey=ax_before)

        ax_before.set_facecolor(milestone_cfg.get("before_color", "#DCE9F7"))
        ax_after.set_facecolor(milestone_cfg.get("after_color", "#DFF3E1"))

        for ax, seg in ((ax_before, before), (ax_after, after)):
            ax.plot(seg[date_col], seg[value_col], color=style_cfg.get("box_color", "#4472C4"),
                     linewidth=1.2, marker="o", markersize=2.5, alpha=0.85, label=value_col)
            ax.plot(seg[date_col], seg["_ma"], color=style_cfg.get("ma_color", "#ED7D31"),
                     linewidth=2.2, label=f"Moving avg ({ma_window})")
            ax.grid(axis="y", linestyle=":", alpha=0.5)
            ax.tick_params(axis="x", rotation=45)
            for lab, d in extra_milestones.items():
                if seg[date_col].min() <= d <= seg[date_col].max():
                    ax.axvline(d, color="#666666", linestyle=":", linewidth=1)
                    ax.text(d, ax.get_ylim()[1], f" {lab}", rotation=90, va="top", ha="right",
                            fontsize=8, color="#444444")

        ax_after.tick_params(axis="y", labelleft=False)
        ax_before.set_ylabel(value_col)
        ax_before.legend(loc="upper left", fontsize=9)

        # Milestone marker drawn at the seam between the two panels.
        ax_before.axvline(before[date_col].max(), color=milestone_cfg.get("line_color", "#C00000"),
                           linewidth=2, linestyle="--")
        ax_after.axvline(after[date_col].min(), color=milestone_cfg.get("line_color", "#C00000"),
                          linewidth=2, linestyle="--")
        fig.text(
            width_before, 0.96,
            f"{milestone_cfg.get('title', '4M Implement')} (CW{int(milestone_cfg.get('cw', 37))})",
            color=milestone_cfg.get("title_color", "#C00000"),
            fontweight="bold", fontsize=11, ha="center", va="top",
        )
        fig.suptitle(title, fontweight="bold", y=1.02)

    else:
        ax = fig.add_subplot(111)
        if split_date is not None:
            ax.axvspan(data[date_col].min(), split_date, color=milestone_cfg.get("before_color", "#DCE9F7"), zorder=0)
            ax.axvspan(split_date, data[date_col].max(), color=milestone_cfg.get("after_color", "#DFF3E1"), zorder=0)
            ax.axvline(split_date, color=milestone_cfg.get("line_color", "#C00000"), linewidth=2, linestyle="--", zorder=5)
            ax.text(split_date, ax.get_ylim()[1],
                    f"{milestone_cfg.get('title', '4M Implement')} (CW{int(milestone_cfg.get('cw', 37))})",
                    color=milestone_cfg.get("title_color", "#C00000"), fontweight="bold",
                    va="bottom", ha="center", fontsize=11)

        ax.plot(data[date_col], data[value_col], color=style_cfg.get("box_color", "#4472C4"),
                linewidth=1.2, marker="o", markersize=2.5, alpha=0.85, label=value_col, zorder=3)
        ax.plot(data[date_col], data["_ma"], color=style_cfg.get("ma_color", "#ED7D31"),
                linewidth=2.2, label=f"Moving avg ({ma_window})", zorder=4)

        for lab, d in extra_milestones.items():
            ax.axvline(d, color="#666666", linestyle=":", linewidth=1, zorder=2)
            ax.text(d, ax.get_ylim()[1], f" {lab}", rotation=90, va="top", ha="right",
                    fontsize=8, color="#444444")

        ax.set_ylabel(value_col)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.tick_params(axis="x", rotation=45)
        ax.legend(loc="upper left", fontsize=9)
        ax.set_title(title, fontweight="bold")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=style_cfg.get("dpi", 200), bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------
# v0.6.0: giới hạn LTL/UTL + timeseries có marker SDC (Task 3)
# --------------------------------------------------------------------------
LIMIT_COLOR = "#52514e"
# Điểm special (config/special.xlsx): màu theo cột Status, số cánh sao theo event (cột Star)
SPECIAL_COLORS = {
    "OK": "#0b3fbf",   # xanh dương
    "NOK": "#d00000",  # đỏ
    "": "#0b0b0b",     # trống -> đen
}
MA_COLOR = "#2a78d6"
POINT_COLOR = "#b4b2a9"
# (cột cờ, nhãn, màu, marker) — màu theo bảng categorical đã kiểm tra CVD;
# mỗi loại có hình marker riêng để không phụ thuộc chỉ vào màu.
SDC_MARKERS = [
    ("SDC_element", "SDC element breakage", "#eb6834", "X"),
    ("SDC_facet_loop", "SDC facet/loop breakage", "#1baf7a", "D"),
    ("SDC_slip", "SDC slip", "#eda100", "^"),
    ("SDC_other", "SDC other failure", "#e87ba4", "s"),
]


def _draw_limit_lines(ax, x0, x1, limits, label: bool = True) -> None:
    ltl, utl = limits
    for val, name in ((ltl, "LTL"), (utl, "UTL")):
        if val is None:
            continue
        ax.hlines(val, x0, x1, colors=LIMIT_COLOR, linestyles=(0, (6, 3)), linewidth=1.2, zorder=4)
        if label:
            ax.annotate(f"{name} {val:g}", xy=(x1, val), xytext=(4, 0), textcoords="offset points",
                        va="center", ha="left", fontsize=9, color=LIMIT_COLOR, annotation_clip=False)


def milestone_date(milestone_cfg: Dict[str, Any]) -> Optional[pd.Timestamp]:
    """Ngày bắt đầu mốc 4M: `date` nếu có, không thì thứ Hai của CW `cw` năm `year`."""
    if milestone_cfg.get("date"):
        return pd.Timestamp(milestone_cfg["date"])
    if milestone_cfg.get("year"):
        return pd.Timestamp(_dt.date.fromisocalendar(int(milestone_cfg["year"]), int(milestone_cfg.get("cw", 37)), 1))
    return None


def timeseries_sdc(
    df: pd.DataFrame,
    date_col: str,
    value_col: str,
    title: str,
    milestone_cfg: Dict[str, Any],
    style_cfg: Dict[str, Any],
    out_path: str | Path,
    ma_window: int = 100,
    limits_by_year: Optional[Dict[int, Tuple[Optional[float], Optional[float]]]] = None,
    show_sdc: bool = True,
    show_sdc_ok: bool = True,
    special_points: Optional[pd.DataFrame] = None,
) -> Optional[Path]:
    """Timeseries nhiều năm: điểm từng mix + moving average + mốc 4M +
    LTL/UTL theo năm + marker cho từng loại kết quả SDC."""
    _apply_style(style_cfg)
    data = df.copy()
    data[date_col] = pd.to_datetime(data[date_col], errors="coerce")
    data = data.dropna(subset=[date_col, value_col]).sort_values(date_col).reset_index(drop=True)
    if data.empty:
        return None
    data["_ma"] = data[value_col].rolling(window=ma_window, min_periods=max(1, ma_window // 5)).mean()

    fig, ax = plt.subplots(
        figsize=(style_cfg.get("figure_width_in", 13.0), style_cfg.get("figure_height_in", 6.5))
    )
    x_min, x_max = data[date_col].min(), data[date_col].max()

    # Điểm đặc biệt (vd TKS): cột Date, Label, <value_col>. Mở rộng trục x nếu
    # điểm nằm ngoài khoảng dữ liệu. Không tính vào moving average.
    sp = pd.DataFrame()
    if special_points is not None and not special_points.empty and value_col in special_points.columns:
        sp = special_points.dropna(subset=["Date", value_col]).copy()
        sp["Date"] = pd.to_datetime(sp["Date"])
        if not sp.empty:
            x_min, x_max = min(x_min, sp["Date"].min()), max(x_max, sp["Date"].max())

    marks = sorted(
        ((pd.Timestamp(it["date"]), str(it.get("label", ""))) for it in milestone_items(milestone_cfg)
         if it.get("date") is not None and x_min < pd.Timestamp(it["date"]) <= x_max),
        key=lambda m: m[0],
    )
    if marks:
        edges = [x_min] + [d for d, _ in marks] + [x_max]
        colors = _band_colors(milestone_cfg)
        for k in range(len(edges) - 1):
            ax.axvspan(edges[k], edges[k + 1], color=colors[k % 2], zorder=0, lw=0)
    else:  # không có mốc trong khoảng thời gian -> nền 1 màu
        ax.set_facecolor(background_color(milestone_cfg))

    ax.scatter(data[date_col], data[value_col], s=6, color=POINT_COLOR, alpha=0.7, lw=0,
               label=f"{value_col} (per mix)", zorder=2)
    ax.plot(data[date_col], data["_ma"], color=MA_COLOR, linewidth=2, label=f"Moving avg ({ma_window})", zorder=5)

    if limits_by_year:
        first = True
        for year in sorted(limits_by_year):
            a = max(pd.Timestamp(year, 1, 1), x_min)
            b = min(pd.Timestamp(year + 1, 1, 1), x_max)
            if a >= b:
                continue
            is_last = year == max(y for y in limits_by_year if pd.Timestamp(y, 1, 1) <= x_max)
            _draw_limit_lines(ax, a, b, limits_by_year[year], label=is_last)
            if first:
                ax.plot([], [], color=LIMIT_COLOR, linestyle=(0, (6, 3)), linewidth=1.2, label="LTL / UTL")
                first = False

    if show_sdc:
        if show_sdc_ok and "SDC_ok" in data.columns:
            fail = data["SDC_fail"] if "SDC_fail" in data.columns else False
            ok = data[data["SDC_ok"] & ~fail]
            if not ok.empty:
                ax.scatter(ok[date_col], ok[value_col], s=36, facecolors="none", edgecolors="#008300",
                           linewidths=1.2, marker="o", label=f"SDC OK ({len(ok)})", zorder=6)
        for col, label, color, marker in SDC_MARKERS:
            if col not in data.columns:
                continue
            hit = data[data[col]]
            if hit.empty:
                continue
            ax.scatter(hit[date_col], hit[value_col], s=64, color=color, marker=marker,
                       edgecolors="#0b0b0b", linewidths=0.6, label=f"{label} ({len(hit)})", zorder=7)

    for k, (d, label) in enumerate(marks):
        ax.axvline(d, color=milestone_cfg.get("line_color", "#C00000"), linewidth=2, linestyle="--", zorder=8)
        _milestone_label(ax, d, label, k, milestone_cfg, ("data", "axes fraction"))

    if not sp.empty:  # ngôi sao: màu theo Status, số cánh theo event; không ghi chữ trên chart
        sp["Status"] = sp.get("Status", pd.Series("", index=sp.index)).fillna("").astype(str).str.upper()
        sp.loc[~sp["Status"].isin(SPECIAL_COLORS), "Status"] = ""
        sp["Special"] = sp.get("Special", pd.Series("Special", index=sp.index)).fillna("Special").astype(str)
        sp["Star"] = pd.to_numeric(sp.get("Star", pd.Series(5, index=sp.index)), errors="coerce").fillna(5).astype(int)
        order = {k: i for i, k in enumerate(SPECIAL_COLORS)}
        groups = sorted(sp.groupby(["Star", "Special", "Status"]), key=lambda g: (g[0][0], order[g[0][2]]))
        for (star, event, status), grp in groups:
            label = f"{event} {status} ({len(grp)})" if status else f"{event} ({len(grp)})"
            ax.scatter(grp["Date"], grp[value_col], s=300, marker=(star, 1, 0), color=SPECIAL_COLORS[status],
                       edgecolors="#ffffff", linewidths=0.9, label=label, zorder=10)

    ax.set_xlim(x_min, x_max)
    ax.set_ylabel(value_col)
    ax.set_title(title, fontweight="bold", pad=10 + (16 if marks else 0) + (14 if len(marks) > 1 else 0))
    ax.grid(axis="y", linestyle=":", alpha=0.5, zorder=1)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    # Legend gắn dưới trục (ax.legend), chữ chỉ ASCII: trên Windows, trộn Calibri
    # với font dự phòng cho ký tự tiếng Việt từng làm mất chữ trong legend.
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, -0.1),
              ncol=min(len(labels), 4), fontsize=10, frameon=False,
              handletextpad=0.5, columnspacing=1.8)
    fig.tight_layout()

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=style_cfg.get("dpi", 200), bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return out_path
