# Changelog

Định dạng dựa trên [Keep a Changelog](https://keepachangelog.com/), versioning
theo [SemVer](https://semver.org/) (MAJOR.MINOR.PATCH).

## Eis report [1.1.0] + Eis milestone [1.1.0] - 2026-12-07

### Added
- Dữ liệu special (vd mix thử nghiệm TKS) trên timeseries Task 3, đọc từ
  `config/special.xlsx` — cấu trúc giống `config/milestone.xlsx`:
  Year | Month | Day | Week | Type | MixNo | WtAvEis1..6 | WtAvEis14 | Special | Status.
  WtAvEis14 để trống thì tự tính = WtAvEis4 + |WtAvEis1| - |WtAvEis2|.
- Cột Status = màu sao: OK = xanh dương, NOK = đỏ, trống = đen (giá trị khác:
  cảnh báo + vẽ như trống).
- Cột Special = tên special event (TKS, HKM...) = số cánh sao: 1 event -> sao 5
  cánh; nhiều event -> 4, 6, 8... cánh theo thứ tự xuất hiện đầu tiên trong
  file (cùng event cùng kiểu sao ở mọi chart). Trống = "Special". Tên event
  được bỏ dấu tiếng Việt khi hiển thị.
- Không ghi chữ trên chart; legend bên dưới ghi event + Status + số lần xuất
  hiện, vd "TKS OK (1)". Điểm special chỉ
  vẽ cho đúng loại hàng ở cột Type, không tính vào moving average, không vào
  boxplot / file Excel.
- `main.py` và `main_milestone.py` hỏi ngay khi chạy: "Đọc thêm dữ liệu special
  từ config/special.xlsx? [y/N]". Không (Enter) = vẽ như bình thường.
  `--special` / `--no-special` để khỏi hỏi; chạy không có người trả lời (theo
  lịch) = không đọc.
- Config `report.task3.special_points` (file / sheet).

## [Unreleased]

## Eis milestone [1.0.0] - 2026-10-02

Từ đây repo có 2 bản dùng chung code + dữ liệu (`data/history`), chạy độc lập:

| Bản | Lệnh chạy | Trước đây gọi là | File ra |
|---|---|---|---|
| **Eis report v1.0.0** | `python main.py` | Eis report v1.0.0 | `output/EIS_Report_<ngày>.pptx` |
| **Eis milestone v1.0.0** | `python main_milestone.py` | Eis report v0.6.2 | `output/EIS_Milestone_<ngày>.pptx` |

### Added (Eis milestone)
- Mốc thay đổi đọc từ `config/milestone.xlsx` (cột Year | Month | Day | Week |
  Type | Change content), không còn fix CW37 trong code/config. Mỗi dòng = 1 mốc:
  đường đỏ + chữ `Change content`; nền chart đổi màu xen kẽ tại mỗi mốc.
  Task 3 đặt mốc theo ngày; Task 1 + 2 đặt theo `Week`, chỉ các mốc thuộc
  năm đang vẽ. Nhiều mốc gần nhau thì chữ tự so le.
- Cột `Type`: mốc chỉ vẽ cho loại hàng đó (nhiều loại ngăn bằng dấu phẩy; để
  trống / "All" = mọi loại hàng). Loại hàng không có mốc -> chart nền 1 màu.
  Ô `Type` bị Excel tự đổi thành ngày (30/12 -> 30-Dec) được đọc lại đúng tên
  loại hàng. `Type` không có trong material_mapping thì in cảnh báo.
- `main_milestone.py` (hoặc `python main.py --product milestone`), mục config
  `milestone_report:`; chart ra `output/charts_milestone/`.
- Tên bản + version in ở đầu lúc chạy, trên slide mở đầu và trong
  `data/history/_run_log.txt`.

### Changed
- Eis report v1.0.0 không đổi hành vi (không mốc, nền 1 màu).

## [1.0.0] - 2026-10-01

Bản chính thức đầu tiên của luồng mới (fetch 3 nguồn -> join SDC -> Task 1/2/3 -> PPTX).

### Changed
- Bỏ mốc 4M CW37 khỏi mọi chart của report chính: không còn đường đỏ, chữ
  "4M Implement" và nền 2 màu trước/sau. Nền chart giờ 1 màu
  (`report.milestone.background_color`, mặc định `#DCE9F7`). Tiêu đề slide và
  slide mở đầu cũng không còn nhắc mốc.
- Bật lại mốc như v0.6.x: `report.milestone.enabled: true` trong
  `config/data_sources.yaml`.
- Luồng `--legacy` giữ nguyên như cũ (vẫn có mốc CW37).

## [0.6.2] - 2026-09-30

### Fixed
- Task 3: chữ trong legend bị mất trên Windows (chỉ còn marker, sót 1 ký tự
  "ừ" của "(từng mix)") do matplotlib trộn Calibri với font dự phòng cho ký
  tự tiếng Việt. Chữ trong chart giờ chỉ dùng ASCII ("per mix", "2022-Now",
  dấu trừ "-" thường), legend gắn dưới trục (`ax.legend`), font dự phòng thứ
  2 là Arial. Đã kiểm tra: 0 cảnh báo thiếu glyph kể cả với font tối giản.
  Tiêu đề slide trong PPTX vẫn tiếng Việt (PowerPoint hiển thị bình thường).

## [0.6.1] - 2026-09-30

### Fixed
- Lịch sử: lần query ra 0 dòng vẫn bị ghi "đã có dữ liệu 2022 -> nay", khiến
  các lần sau chỉ query 2 ngày cuối. Giờ lịch sử rỗng được coi như chưa query
  -> lần sau query lại toàn bộ (áp dụng cho cả nguồn 1 và 2). Các đoạn rỗng ở
  đầu (chưa sản xuất) vẫn được tính khi về sau có dữ liệu.

### Added
- `python scripts/fetch_source1_mix.py --probe`: liệt kê mã vật liệu
  (`ElementNEMaterialNumber`) có trong `MSE1_MixResult_Info` kèm số mix, và
  đánh dấu mã nào khớp cột Mix / FB của mapping
  (`data/raw/source1_mix_result/_probe_materials.xlsx`).
- Cảnh báo khi 1 mã Mix không có dòng nào trong toàn bộ khoảng thời gian.

## [0.6.0] - 2026-09-30

Hoàn thiện theo lưu đồ dự án: fetch -> join SDC -> Task 1/2/3 -> PPTX.

### Added
- `python main.py` chạy cả chuỗi: fetch 3 nguồn (chỉ phần mới), join SDC, vẽ
  chart theo từng loại hàng, ghép PPTX. `--skip-fetch`, `--types`, `--full`.
  Nguồn lỗi khi fetch thì vẫn vẽ report bằng dữ liệu cũ (exit code 3).
- Join SDC ↔ Mix theo MixNo (`eis_report/sources/sdc_join.py`): cột
  `SDC_tests`, `SDC_result`, `SDC_frequency`, cờ `SDC_ok/element/facet_loop/
  slip/other`, `SDC_fail`. File `mix_<Type>_<Mix>.xlsx` giờ có các cột này.
- Report mới (`eis_report/report_v2.py`, config `report:`): Task 1 boxplot
  production Eis 1–5 + Eis 14; Task 2 boxplot WtAvgEis1–5, 14 năm hiện tại;
  Task 3 timeseries 2022→nay, MA 100, marker lỗi SDC; LTL/UTL từ sheet
  `Control_Limit` (theo Type / biến / năm). Đọc dữ liệu từ `data/history`,
  không query DB.
- `date_from` riêng cho từng nguồn + giá trị `"current_year"`: nguồn 1 từ
  2022-01-01, nguồn 2 từ đầu năm hiện tại.
- Nhật ký chạy `data/history/_run_log.txt`.
- `template_keep_slides` (mặc định false): bỏ các slide có sẵn trong
  template (intro riêng 30-12) khi tạo report nhiều loại hàng.

### Changed
- Luồng report cũ vẫn chạy được: `python main.py --legacy --config
  config/settings.yaml` (hoặc `--legacy --demo`).

## [0.5.0] - 2026-09-29

### Added
- Lịch sử cho nguồn 1 + 2 (`eis_report/sources/history.py`, config
  `history`): dữ liệu đã query lưu ở `data/history/<nguồn>/<mã>.parquet` (hoặc
  `.pkl` nếu chưa có pyarrow) + `.state.json`. Mỗi lần chạy chỉ query phần
  chưa có + 2 ngày cuối (overlap), bản ghi trùng khoá được thay bằng bản mới.
  Khoá: nguồn 1 `MatNo+MixNo+MixCreateTime`; nguồn 2
  `PRUEFLOS+OPERATION+MERKNR+PROBENR+STUECKNR`.
- Query lớn chia đoạn 31 ngày, lưu sau mỗi đoạn -> chạy lại tiếp tục được
  sau khi bị ngắt. Không có gì mới thì không kết nối DB.
- `--full` cho các script fetch: bỏ lịch sử, query lại từ đầu.
- Nguồn 2: `excel_long_values` (mặc định tắt) — không ghi sheet
  `long_values` vào Excel vì ghi hàng trăm nghìn dòng rất chậm; dữ liệu gốc
  vẫn nằm trong `data/history/`.

### Changed
- Nguồn 1 query riêng từng mã Mix (để lưu lịch sử theo mã).
- Nguồn 2 SQL: thêm `MATNR LIKE 'mã%'` cạnh `TRIM(MATNR) = mã` để Oracle
  dùng được index trên MATNR.

## [0.4.3] - 2026-09-29

### Changed
- Nguồn 2: đặc tính QM3 tên `Requirement N; <loại>` (Eis = Requirement) giờ
  ra cột `Eis N`. Chỉ lấy Requirement 1–5 (`requirements` trong config);
  mọi FB đều có đủ cột `Eis 1`…`Eis 5`, loại không đo thì để trống + cảnh báo.
  Sheet `long_values` chỉ còn các Requirement được chọn; sheet
  `characteristics` giữ đủ, thêm cột `selected`.
- Đã đối chiếu với file thật FB 0320800353 (24/6), 21–24/09/2026: 188 mẫu,
  Eis 1–4 khớp tuyệt đối bản v0.4.2; 24/6 không có Requirement 5 ở op 4020.

## [0.4.2] - 2026-09-29

### Added
- Nguồn 2 có query thật (`sql/source2_production_qm3.sql`, không còn
  placeholder), dựa trên kết quả `--discover`: bảng giao tiếp SAP QM trong QM3
  — `QAISE` (giá trị đo `MESSWERT`), `QAIPP` (mẫu, CHARGE ở cột `USERC1`),
  `QAIMV` (tên đặc tính `KURZTEXT`). Lọc `TRIM(MATNR)` = FB, `TRIM(VORNR)` =
  `'4020'`, bỏ bản ghi trùng (QAIPP Q83/Q84, dữ liệu gửi lại).
- Script xoay dữ liệu dài thành 1 dòng / mẫu (sheet `production`) + sheet
  `characteristics` và `long_values`; tuỳ chọn `characteristic_names` để đổi
  tên cột đặc tính.

### Changed
- `operation` trong config giờ là chuỗi `"4020"` (VORNR là cột CHAR).

## [0.4.1] - 2026-09-29

### Fixed
- Nguồn 1: lỗi lệch số tham số khi chạy thật trên SQL Server (16 tham số được
  gửi cho 8 chỗ nhận). Nguyên nhân: comment đầu file SQL có ghi `:date_from`,
  `:date_to`, `:materials` và SQLAlchemy coi đó cũng là tham số. Giờ script bỏ
  toàn bộ comment trước khi gửi query (áp dụng cho cả nguồn 2), comment trong
  file SQL cũng không còn dấu `:`.

### Changed
- Nguồn 2 `--discover` dò rộng hơn vì lần chạy đầu không thấy bảng nào có
  MEETMOMENT/Eis: lấy toàn bộ cột mọi bảng/view QM3R đọc được, thêm sheet
  `synonyms` (bảng ở schema khác), chấm điểm theo từ khoá Anh/Hà Lan/Đức
  (MOMENT, TIJD, WAARDE, KENMERK, BEWERK...) và lấy 20 dòng mẫu của 15 bảng
  điểm cao nhất (sheet `s_<tên bảng>`).

## [0.4.0] - 2026-09-29

### Added
- Bước thu thập dữ liệu từ 3 nguồn (chưa đụng tới phần tạo report), mỗi
  nguồn 1 script chạy riêng được, cấu hình chung ở `config/data_sources.yaml`:
  - `scripts/fetch_source1_mix.py` — Mix Result (SQL Server
    `LTH-SQL-CLUSTER` / `DB_DATAMART_SQL`), từ 01/01/2026 tới hiện tại, chia
    1 file cho mỗi mã **Mix** trong material mapping + 1 file tổng
    `mix_ALL.xlsx`.
  - `scripts/fetch_source2_production.py` — dữ liệu đo sản xuất (Oracle
    QM3), chỉ **operation 4020**, từ 01/01/2026 tới hiện tại, chia 1 file cho
    mỗi mã **FB**. Có `--discover` để dò tên bảng/cột trong QM3.
  - `scripts/fetch_source3_sdc.py` — đọc + làm sạch `SDC_result.xlsx`
    (sheet `SDC_Result`): bỏ các cột tổng hợp trống, chuẩn hoá Frequency
    (`0k`/`0K` -> `0K`, thêm cột số `Frequency_k`), thêm `MixYear`/`MixCW`.
  - `scripts/fetch_all_sources.py` — chạy lần lượt cả 3 nguồn.
- `config/material_mapping.xlsx` (Type | FB | Mix, 6 loại belt).
- Khoảng thời gian đổi được qua config hoặc `--date-from/--date-to`.
- Password Oracle lấy từ biến môi trường `EIS_ORACLE_PASSWORD`, hoặc
  `config/secrets.yaml` (gitignored), hoặc hỏi khi chạy — không lưu trong repo.
- `.gitignore` (bỏ `__pycache__`, file lock `~$*.xlsx`, `data/raw/`, `output/`,
  `config/secrets.yaml`).

### Changed
- Query Mix Result mới (`sql/source1_mix_result.sql`) lọc theo ngày tạo mix
  và danh sách Mix trong mapping thay vì cố định `0320800451` + tiền tố
  `C2..C9`; `WtAvgEis14` giờ tính cho mọi mã (trước chỉ cho 0451/0453); thêm
  cột `MixCreateTime`, `NoOfBatches`.
- Năm của MixNo tính theo chữ cái đầu (B=201x, C=202x) cho dữ liệu mới —
  `B952-636` ra 2019 thay vì 2029.

### Chưa xong
- `sql/source2_production_qm3.sql` còn placeholder `<...>` cho tên bảng/cột
  QM3 — cần điền trước khi chạy nguồn 2.

## [0.3.0] - 2026-09-14

### Added
- Task 3: hỗ trợ file không có cột ngày thật — nếu chỉ có cột năm
  (`group_column`, dạng số hoặc `"YYYY-MM"`) cộng với CW, tool tự tổng hợp
  ngày (thứ Hai của tuần ISO đó) để vẽ timeseries và tách mốc 4M đúng theo
  từng năm.
- Task 3: tự bỏ tiền tố `Raw.` khỏi tên cột khi hiển thị trục/label chart
  (ví dụ cột thật `Raw.WtAvgEis2` → hiển thị `WtAvgEis2`) nếu không đụng tên
  cột khác.
- Mở rộng phạm vi dò dòng tiêu đề thật (tự động) từ 15 lên 40 dòng đầu file,
  vì có file thực tế header nằm tận dòng 21.
- Thêm `config/settings.task3_real_file.example.yaml`: mẫu cấu hình Task 3
  khớp đúng cấu trúc file `Wt Avg Eis 2022-2026_all type.xlsx` thật (sheet
  `Element_Mix_WtAvgEis2`, header dòng 21, không có cột ngày, cột năm là
  `Group`).

## [0.2.0] - 2026-09-14

### Added
- Hỗ trợ config `header: <0-based row index>` cho từng task, dùng khi file
  Excel có dòng title/merged-cell phía trên dòng tiêu đề thật.
- Tự động dò dòng tiêu đề thật khi không set `header` và kết quả đọc ra toàn
  cột `Unnamed: N` — in ra console dòng đã dò được.
- Thông báo lỗi `KeyError` (thiếu cột MixNo/datetime) giờ có gợi ý sửa khi
  phát hiện cột `Unnamed: N`.

## [0.1.0] - 2026-09-14

### Added
- Task 1: boxplot theo CW cho Eis2/Eis5/Eis14 từ `productiondata.xlsx`, CW tính
  từ `MEETMOMENT`. Eis14 tự tính = `Eis4 + abs(Eis1) - abs(Eis2)` nếu thiếu.
- Task 2: boxplot theo CW cho WtAvgEis2/5/14 từ `Mix_result.xlsx`, CW tính từ
  `MixNo` (ký tự thứ 3–4).
- Task 3: timeseries + moving average cho WtAvgEis2/5/14 từ
  `Wt Avg Eis 2022-2026_all type.xlsx`, milestone lấy từ cột `Group`.
- Mốc "4M Implement" tại CW37 trên mọi chart: nền xanh dương (trước) / xanh lá
  (sau), line + title màu đỏ.
- Timeseries tự tách 2 panel và giãn rộng phần "after" khi dữ liệu sau mốc quá
  thưa so với phần trước.
- Xuất PPTX theo template chuẩn, chart full khung nội dung slide.
- Config YAML (`config/settings.example.yaml`) để map tên file/cột mà không
  cần sửa code.
- Script sinh dữ liệu mẫu (`scripts/generate_sample_data.py`) + chế độ
  `--demo` để chạy thử không cần file thật.
- Unit test cho tính CW và công thức Eis14.
