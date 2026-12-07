"""EIS Report Generator package.

Hai bản dùng chung code + dữ liệu (data/history), chạy độc lập:
  - Eis report     (python main.py)            : chart không có mốc, nền 1 màu
  - Eis milestone  (python main_milestone.py)  : chart có mốc lấy từ config/milestone.xlsx
"""

__version__ = "1.0.0"            # Eis report
MILESTONE_VERSION = "1.0.0"      # Eis milestone (kế thừa từ Eis report v0.6.2)

PRODUCTS = {
    "report": {"name": "Eis report", "version": __version__},
    "milestone": {"name": "Eis milestone", "version": MILESTONE_VERSION},
}
