"""Lưu lịch sử dữ liệu đã query để lần sau chỉ query phần mới.

Mỗi nguồn / mỗi mã vật liệu có 1 file dữ liệu + 1 file trạng thái:

    data/history/<nguồn>/<mã>.parquet   (hoặc .pkl nếu máy chưa có pyarrow)
    data/history/<nguồn>/<mã>.state.json
        {"covered_from": "2026-01-01T00:00:00", "covered_to": "2026-09-29T15:00:00", ...}

`covered_from` → `covered_to` là khoảng thời gian ĐÃ query xong (liên tục, không
có lỗ). Lần chạy sau chỉ query:
  - phần trước `covered_from` nếu người dùng yêu cầu ngày bắt đầu sớm hơn,
  - phần từ `covered_to - overlap` tới hiện tại (query lại vài ngày cuối để bắt
    dữ liệu nhập trễ / được sửa lại).
Bản ghi trùng khoá được thay bằng bản mới nhất. Mỗi đoạn (mặc định 1 tháng)
được lưu ngay khi query xong, nên nếu bị ngắt giữa chừng thì lần sau chạy tiếp
chứ không phải làm lại từ đầu.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

Window = Tuple[dt.datetime, dt.datetime]


def _has_pyarrow() -> bool:
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        return False
    return True


class HistoryStore:
    def __init__(self, folder: Path, name: str, key_columns: List[str]):
        self.folder = Path(folder)
        self.name = name
        self.key_columns = key_columns
        self.state_path = self.folder / f"{name}.state.json"

    # ------------------------------------------------------------ file I/O
    def _data_paths(self) -> List[Path]:
        return [self.folder / f"{self.name}.parquet", self.folder / f"{self.name}.pkl"]

    def load(self) -> pd.DataFrame:
        for path in self._data_paths():
            if path.exists():
                return pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_pickle(path)
        return pd.DataFrame()

    def state(self) -> Dict[str, Any]:
        if not self.state_path.exists():
            return {}
        st = json.loads(self.state_path.read_text(encoding="utf-8"))
        for k in ("covered_from", "covered_to"):
            if st.get(k):
                st[k] = dt.datetime.fromisoformat(st[k])
        return st

    def _recorded(self) -> Optional[Window]:
        st = self.state()
        if st.get("covered_from") and st.get("covered_to") and self.load_exists():
            return st["covered_from"], st["covered_to"]
        return None

    def coverage(self) -> Optional[Window]:
        """Khoảng đã query xong, dùng để lên kế hoạch query lần sau.

        Lịch sử RỖNG (query không ra dòng nào) được coi như chưa từng query ->
        lần sau query lại toàn bộ, tránh trường hợp mã sai / lỗi tạm thời làm
        "đánh dấu đã có" cả khoảng thời gian dù không có dữ liệu.
        """
        cov = self._recorded()
        if cov is None or int(self.state().get("rows", 0)) == 0:
            return None
        return cov

    def load_exists(self) -> bool:
        return any(p.exists() for p in self._data_paths())

    def _save(self, df: pd.DataFrame, covered: Window) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        for p in self._data_paths():  # xoá bản cũ (có thể khác định dạng)
            if p.exists():
                p.unlink()
        if _has_pyarrow():
            df.to_parquet(self._data_paths()[0], index=False)
        else:
            df.to_pickle(self._data_paths()[1])
        state = {
            "covered_from": covered[0].isoformat(),
            "covered_to": covered[1].isoformat(),
            "rows": int(len(df)),
            "key_columns": self.key_columns,
            "updated_at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        self.state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def reset(self) -> None:
        for p in [*self._data_paths(), self.state_path]:
            if p.exists():
                p.unlink()

    # ------------------------------------------------------------- merging
    def merge(self, old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
        if old.empty:
            merged = new.copy()
        elif new.empty:
            merged = old.copy()
        else:
            merged = pd.concat([old, new], ignore_index=True)
        if merged.empty:
            return merged
        keys = [c for c in self.key_columns if c in merged.columns]
        if keys:
            merged = merged.drop_duplicates(subset=keys, keep="last")
        return merged.reset_index(drop=True)

    def add(self, new: pd.DataFrame, window: Window) -> Tuple[pd.DataFrame, int]:
        """Gộp dữ liệu mới của `window` vào lịch sử, mở rộng khoảng đã phủ, lưu lại.

        Trả về (toàn bộ lịch sử, số dòng thực sự mới).
        """
        old = self.load()
        merged = self.merge(old, new)
        cov = self._recorded()  # giữ cả các đoạn rỗng đã query trong lần chạy này
        covered = window if cov is None else (min(cov[0], window[0]), max(cov[1], window[1]))
        self._save(merged, covered)
        return merged, len(merged) - len(old)


def plan_windows(
    coverage: Optional[Window],
    start: dt.datetime,
    end: dt.datetime,
    overlap: dt.timedelta,
    chunk: dt.timedelta,
) -> List[Window]:
    """Các khoảng thời gian cần query, đã chia nhỏ theo `chunk`.

    Đoạn phía trước lịch sử được xếp từ gần -> xa (lùi dần về `start`) và đoạn
    phía sau xếp từ cũ -> mới, để khoảng đã phủ luôn liên tục sau mỗi đoạn.
    """
    if coverage is None:
        return _split(start, end, chunk)

    # Luôn nối liền với khoảng đã có (kể cả khi khoảng yêu cầu nằm tách rời)
    # để lịch sử không bao giờ có lỗ.
    cov_from, cov_to = coverage
    windows: List[Window] = []
    if start < cov_from:
        windows.extend(reversed(_split(start, cov_from, chunk)))
    tail_from = max(cov_to - overlap, cov_from)
    if end > tail_from:
        windows.extend(_split(tail_from, end, chunk))
    return windows


def _split(a: dt.datetime, b: dt.datetime, chunk: dt.timedelta) -> List[Window]:
    out: List[Window] = []
    cur = a
    while cur < b:
        nxt = min(cur + chunk, b)
        out.append((cur, nxt))
        cur = nxt
    return out


def fmt_window(w: Window) -> str:
    return f"{w[0]:%Y-%m-%d %H:%M} -> {w[1]:%Y-%m-%d %H:%M}"


def history_settings(cfg: Dict[str, Any]) -> Tuple[Path, dt.timedelta, dt.timedelta]:
    h = cfg.get("history", {}) or {}
    folder = Path(h.get("dir", "data/history"))
    overlap = dt.timedelta(days=float(h.get("overlap_days", 2)))
    chunk = dt.timedelta(days=float(h.get("chunk_days", 31)))
    return folder, overlap, chunk


def append_run_log(folder: Path, source: str, message: str) -> None:
    """Ghi 1 dòng vào data/history/_run_log.txt (nhật ký mỗi lần chạy)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
    with (folder / "_run_log.txt").open("a", encoding="utf-8") as fh:
        fh.write(f"{stamp}  {source:<20}  {message}\n")
