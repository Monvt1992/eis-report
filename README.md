# EIS Report Generator

Công cụ Python chạy **local trên máy của bạn** để tự động tạo báo cáo PPTX
(boxplot theo CW + timeseries) từ 3 file Excel, không cần upload dữ liệu lên
đâu cả và không cần chờ approve — chỉnh file Excel/config rồi chạy lại là ra
báo cáo mới.

## Công cụ này làm gì

- **Task 1** (`productiondata.xlsx`): boxplot theo CW cho `Eis2`, `Eis5`, `Eis14`
  (Eis14 tự tính = `Eis4 + abs(Eis1) - abs(Eis2)` nếu file chưa có sẵn cột này).
  CW tính từ cột `MEETMOMENT`.
- **Task 2** (`Mix_result.xlsx`): boxplot theo CW cho `WtAvgEis2`, `WtAvgEis5`,
  `WtAvgEis14`. CW tính từ `MixNo` (ký tự thứ 3–4, ví dụ `C636-501` → CW36).
  Có thể đọc từ file Excel có sẵn, hoặc tự query thẳng từ SQL Server rồi cache
  ra Excel (xem mục [Lấy dữ liệu Mix_result.xlsx từ SQL
  Server](#lấy-dữ-liệu-mix_resultxlsx-trực-tiếp-từ-sql-server-tuỳ-chọn)).
- **Task 3** (`Wt Avg Eis 2022-2026_all type.xlsx`): timeseries cho
  `WtAvgEis2`, `WtAvgEis5`, `WtAvgEis14` kèm đường moving average, các mốc
  milestone lấy từ cột `Group`.

Với mỗi chart:
- Có đường trending (mean cho boxplot, moving average cho timeseries).
- Có 1 đường mốc dọc màu đỏ "4M Implement" tại CW37, tô nền xanh dương cho
  vùng trước và xanh lá cho vùng sau.
- Title của mốc "4M Implement" được tô đỏ.
- Ở timeseries, nếu phần dữ liệu sau CW37 quá ít so với phần trước, chart tự
  tách thành 2 panel và giãn rộng panel "after" ra cho dễ nhìn (bật/tắt bằng
  config `stretch_after_milestone`).
- Toàn bộ chart được scale full khung nội dung của slide khi xuất PPTX.

## Cài đặt (một lần)

Yêu cầu Python 3.10+.

```bash
git clone <repo-url>
cd eis-report
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Hai bản: Eis report và Eis milestone

Repo này chứa 2 bản dùng chung code, config và dữ liệu (`data/history`), chạy
độc lập với nhau:

| Bản | Lệnh | Khác nhau | File ra |
|---|---|---|---|
| **Eis report v1.0.0** | `python main.py` | chart không có mốc, nền 1 màu | `output/EIS_Report_<ngày>.pptx` |
| **Eis milestone v1.0.0** | `python main_milestone.py` | chart có mốc thay đổi lấy từ `config/milestone.xlsx` | `output/EIS_Milestone_<ngày>.pptx` |

Chạy bản nào trước cũng được; bản chạy sau chỉ fetch phần dữ liệu mới (thêm
`--skip-fetch` nếu vừa fetch xong). Mọi tuỳ chọn bên dưới (`--skip-fetch`,
`--types`, `--full`) dùng được cho cả 2 lệnh.

**File mốc `config/milestone.xlsx`** (Eis milestone): mỗi dòng là 1 mốc.

| Year | Month | Day | Week | Type | Change content |
|---|---|---|---|---|---|
| 2026 | 9 | 7 | 37 | 30/12 | 4M Implement (CW37) |

- Thêm mốc = thêm dòng, không cần sửa code.
- `Type` = loại hàng mà mốc áp dụng, đúng tên trong `config/material_mapping.xlsx`.
  Nhiều loại: `24/6, 30/12`. Để trống hoặc ghi `All` = mọi loại hàng. Loại
  hàng không có mốc nào thì chart nền 1 màu, không có đường mốc.
- Task 3 (timeseries) đặt mốc theo ngày, Task 1 + 2 (boxplot theo CW) đặt theo
  `Week` và chỉ vẽ mốc của năm đang xem. Nền chart đổi màu tại mỗi mốc.
- Nên viết `Change content` không dấu để tránh lỗi font trên Windows.

**Dữ liệu special `config/special.xlsx`** (cả 2 bản, từ v1.1.0): khi chạy,
`main.py` / `main_milestone.py` hỏi có đọc file này không (Enter = không).
Mỗi dòng là 1 mix đặc biệt vẽ thêm trên timeseries Task 3 bằng ngôi sao:

| Year | Month | Day | Week | Type | MixNo | WtAvEis1 … WtAvEis6 | WtAvEis14 | Special | Status |
|---|---|---|---|---|---|---|---|---|---|
| 2026 | 9 | 7 | 37 | 30/12 | C641-999 | -1.004 … | (tự tính) | TKS | OK |
| 2026 | 10 | 10 | 42 | 30/12 | C641-998 | 0.461 … | (tự tính) | HKM | OK |

- **Status = màu**: `OK` = xanh dương, `NOK` = đỏ, để trống = đen.
- **Special = event = số cánh sao**: chỉ 1 event thì sao 5 cánh thường; từ 2
  event trở lên thì event xuất hiện đầu tiên trong file là sao 4 cánh, kế tiếp
  6 cánh, rồi 8, 10... Cùng 1 event luôn cùng kiểu sao ở mọi chart. Để trống =
  event "Special".
- Trên chart chỉ có ngôi sao + màu; legend bên dưới ghi event, Status và số
  lần xuất hiện trên chart đó, vd `TKS OK (1)`, `HKM NOK (2)`.

Chạy không hỏi: `python main.py --special` hoặc `--no-special`.

## Chạy nhanh

```bash
conda activate eis-report
python main.py                   # Eis report: fetch (chỉ phần mới) -> join SDC -> chart -> PPTX
python main_milestone.py         # Eis milestone: như trên + mốc từ config/milestone.xlsx
python main.py --skip-fetch      # không query DB, chỉ vẽ lại report từ data/history
python main.py --types 24/6 30/12
python main.py --full            # bỏ lịch sử, query lại từ đầu rồi vẽ report
python main.py --legacy --config config/settings.yaml   # report cũ từ 3 file Excel
```

Cấu hình tất cả nằm trong `config/data_sources.yaml` (mục `report:` cho phần
vẽ chart). Report ra `output/EIS_Report_<ngày>.pptx`, ảnh chart theo từng loại
hàng ở `output/charts/<Type>/`. Nhật ký mỗi lần chạy: `data/history/_run_log.txt`.

### Lưu đồ

```mermaid
flowchart TD
    S([Start: python main.py]) --> L2[Log history nguồn 2] & L1[Log history nguồn 1] & X[SDC_result.xlsx<br/>sheet SDC_Result]
    L2 --> Q2{Đã có lịch sử?}
    Q2 -- chưa --> F2a[Query QM3 QAISE/QAIPP/QAIMV<br/>từng FB, op 4020<br/>từ 1/1 năm hiện tại]
    Q2 -- có --> F2b[Query QM3 chỉ phần mới<br/>từ lần trước - 2 ngày]
    F2a & F2b --> H2[(data/history nguồn 2<br/>+ cập nhật log)]
    L1 --> Q1{Đã có lịch sử?}
    Q1 -- chưa --> F1a[Query SQL Server MSE1_MixResult_Info<br/>từng mã Mix, từ 2022]
    Q1 -- có --> F1b[Query SQL Server chỉ phần mới<br/>từ lần trước - 2 ngày]
    F1a & F1b --> H1[(data/history nguồn 1<br/>+ cập nhật log)]
    X --> J[Join SDC theo MixNo]
    H1 --> J
    H2 --> P[production_Type_FB.xlsx<br/>Eis 1-5, 1 dòng / mẫu]
    J --> M[mix_Type_Mix.xlsx + mix_ALL<br/>kèm cột SDC_*]
    CL[Control_Limit<br/>LTL/UTL theo Type/năm] --> T2 & T3
    P --> T1[Task 1: boxplot Eis 1-5, 14<br/>theo CW, năm hiện tại]
    M --> T2[Task 2: boxplot WtAvgEis1-5, 14<br/>theo CW, năm hiện tại]
    M --> T3[Task 3: timeseries WtAvgEis1-5, 14<br/>2022 -> nay + marker lỗi SDC]
    T1 & T2 & T3 --> R[PPTX report<br/>mỗi loại hàng 1 phần]
```

- **Task 1** (production, năm hiện tại): boxplot theo CW cho Eis 1–5 và
  Eis 14 (= Eis4 + |Eis1| − |Eis2|). Requirement nào loại hàng không đo thì
  bỏ chart đó.
- **Task 2** (mix result, năm hiện tại): boxplot theo CW (CW lấy từ MixNo) cho
  WtAvgEis1–5, 14, kèm đường LTL/UTL nếu sheet `Control_Limit` có.
- **Task 3** (mix result, 2022 → nay): điểm từng mix, moving average 100 mix,
  LTL/UTL theo từng năm, marker cho từng loại kết quả SDC (element, facet/loop,
  slip, other failure — mỗi loại một hình khác nhau; vòng tròn xanh = SDC OK).
- **Join SDC**: một mix có thể test SDC nhiều lần (PC + Repeat); mix được đánh
  dấu mọi loại lỗi xuất hiện trong các lần test. Kết quả kiểu "SDC slip/SDC OK"
  tính là có slip.
- **Mốc 4M**: từ v1.0.0 mặc định tắt — chart không có đường mốc, nền 1 màu
  (`report.milestone.background_color`). Bật lại bằng
  `report.milestone.enabled: true` (CW37/2026, tô nền 2 màu như v0.6.x).
- Nguồn nào lỗi khi fetch (mất mạng...), report vẫn vẽ bằng dữ liệu cũ trong
  lịch sử và báo rõ nguồn nào lỗi.

## Thu thập dữ liệu từ 3 nguồn (v0.4.0)

Bước này chỉ **lấy dữ liệu về máy** (chưa tạo report). Kết quả nằm trong
`data/raw/` (không upload lên GitHub).

| Nguồn | Script | Chia file theo | Kết quả |
|---|---|---|---|
| 1. Mix Result — SQL Server `LTH-SQL-CLUSTER` / `DB_DATAMART_SQL` | `scripts/fetch_source1_mix.py` | cột **Mix** | `data/raw/source1_mix_result/mix_<Type>_<Mix>.xlsx` + `mix_ALL.xlsx` |
| 2. Production — Oracle QM3, **operation 4020** | `scripts/fetch_source2_production.py` | cột **FB** | `data/raw/source2_production/production_<Type>_<FB>_op4020.xlsx` |
| 3. SDC result — `data/SDC_result.xlsx`, sheet `SDC_Result` | `scripts/fetch_source3_sdc.py` | (không chia) | `data/raw/source3_sdc/sdc_result.xlsx` |

Nguồn 1 và 2 mặc định lấy từ **01/01/2026 tới lúc chạy** (`date_range` trong
`config/data_sources.yaml`, hoặc thêm `--date-from 2026-01-01 --date-to 2026-09-30`).
Bảng mapping Type/FB/Mix nằm ở `config/material_mapping.xlsx`.

### Chỉ query dữ liệu mới (lịch sử)

Nguồn 1 và 2 lưu lại mọi thứ đã query vào `data/history/` (mỗi mã Mix / FB 1
file + 1 file `.state.json` ghi khoảng thời gian đã có). Lần chạy sau chỉ query:

- phần từ lần chạy trước tới hiện tại, cộng thêm 2 ngày cuối query lại
  (`history.overlap_days`) để bắt dữ liệu nhập trễ / sửa lại — bản ghi trùng
  được thay bằng bản mới;
- phần trước ngày bắt đầu cũ, nếu bạn đổi `--date-from` sớm hơn.

Lần đầu (lấy từ đầu năm) được chia thành từng đoạn 31 ngày
(`history.chunk_days`), mỗi đoạn lưu ngay khi xong — bị ngắt giữa chừng thì
chạy lại sẽ tiếp tục chứ không làm lại từ đầu. Nếu không có gì mới cần query,
script không kết nối DB. File Excel trong `data/raw/` luôn được tạo lại từ
lịch sử nên nội dung vẫn như cũ.

Muốn bỏ lịch sử và query lại từ đầu (ví dụ sau khi sửa file SQL): thêm
`--full`, hoặc xoá thư mục `data/history/<nguồn>/`.

### Cài thêm (một lần)

```bash
conda activate eis-report
pip install -r requirements-db.txt     # sqlalchemy, pyodbc, oracledb, pyarrow
```

Máy cần có "ODBC Driver 17 for SQL Server" (thường đã có trên máy Bosch) và
phải đang ở mạng Bosch/VPN.

### Password Oracle (nguồn 2)

Không ghi password vào repo. Chọn 1 trong 3 cách:

1. Copy `config/secrets.example.yaml` thành `config/secrets.yaml` rồi điền
   `oracle_password` (file này đã được `.gitignore`, đừng upload lên GitHub).
2. Hoặc đặt biến môi trường: `set EIS_ORACLE_PASSWORD=...` (cmd).
3. Hoặc để trống — script sẽ hỏi password khi chạy.

### Chạy

```bash
python scripts/fetch_source3_sdc.py              # nguồn 3 (Excel)
python scripts/fetch_source1_mix.py              # nguồn 1 (SQL Server)
python scripts/fetch_source2_production.py --discover   # nguồn 2: lần đầu, dò bảng QM3
python scripts/fetch_source2_production.py              # nguồn 2: lấy dữ liệu
python scripts/fetch_all_sources.py              # hoặc chạy cả 3
```

**Nguồn 2 lấy dữ liệu thế nào:** query các bảng giao tiếp SAP QM trong QM3
(`QAISE` = từng giá trị đo, `QAIPP` = mẫu + CHARGE, `QAIMV` = tên đặc tính),
lọc `MATNR` = mã FB và `VORNR` = 4020. Mỗi FB ra 1 file Excel 3 sheet:

- `production`: 1 dòng / mẫu — `MEETMOMENT`, `CHARGE`, rồi mỗi đặc tính 1 cột
  (trung bình các chi tiết trong mẫu), giống `productiondata.xlsx` cũ.
- `characteristics`: danh mục đặc tính đo ở operation này (MERKNR, KURZTEXT,
  số giá trị, min/max, dung sai) — dùng để kiểm tra cột nào là Eis 1/2/4/5.
- `long_values`: từng giá trị đo gốc.

"Eis" (tiếng Hà Lan) = Requirement. QM3 đặt tên đặc tính kiểu
`Requirement 1; 24/6` → script đổi thành cột `Eis 1`. Mặc định chỉ lấy
**Requirement 1–5** (`requirements: [1, 2, 3, 4, 5]` trong
`config/data_sources.yaml`), nên file của mọi loại hàng đều có đúng các cột
`Eis 1` … `Eis 5`; loại nào không đo Requirement đó ở op 4020 (vd 24/6 không
có Requirement 5) thì cột để trống và script in cảnh báo. Sheet
`characteristics` vẫn liệt kê mọi đặc tính có trong QM3, cột `selected` cho
biết cái nào được lấy. Đặt `requirements: []` để lấy tất cả.
Nên chạy thử 1 FB, 1 tuần trước:
`python scripts/fetch_source2_production.py --fb 0320800353 --date-from 2026-09-21`.
`--discover` vẫn dùng được để dò lại schema QM3 khi cần. Nếu Oracle báo lỗi
`DPY-3015`, đặt `thick_mode: true` + `instant_client_dir` trong
`config/data_sources.yaml`.

## Chạy thử ngay với dữ liệu mẫu (không cần file thật)

```bash
python scripts/generate_sample_data.py   # sinh 3 file Excel mẫu trong sample_data/
python main.py --demo
```

Báo cáo sẽ nằm ở `output/EIS_Report.pptx`, ảnh chart từng cái ở
`output/charts/`.

## Chạy với dữ liệu thật của bạn

1. Copy file config mẫu:

   ```bash
   cp config/settings.example.yaml config/settings.yaml
   ```

2. Mở `config/settings.yaml`, sửa:
   - `task1_production_data.file`, `task2_mix_result.file`,
     `task3_timeseries.file`: đường dẫn tới 3 file Excel thật của bạn (đặt
     trong thư mục `data/` cho gọn, thư mục này đã được `.gitignore` nên
     không bị đẩy lên GitHub).
   - `columns.*`: tên cột thật trong file của bạn nếu khác với mặc định
     (`Eis1`, `Eis2`, `MEETMOMENT`, `MixNo`, `WtAvgEis2`, `Group`, ...).
   - `template.pptx_path`: đường dẫn tới file PPTX template chuẩn của công
     ty (đặt vào `assets/template.pptx` chẳng hạn). Để trống `""` nếu chưa
     có, công cụ sẽ tự tạo 1 template trắng 16:9.
   - `milestone`: CW mốc (mặc định 37), tên mốc, màu sắc. Với Task 3
     (dữ liệu nhiều năm 2022–2026), CW37 lặp lại mỗi năm nên **bạn nên khai
     báo rõ `milestone.year` hoặc `milestone.date`** để chỉ đúng thời điểm
     4M được triển khai — nếu không, công cụ sẽ tự tìm nhãn trùng tên
     milestone trong cột `Group`, và nếu vẫn không có, sẽ mặc định lấy CW37
     của năm gần nhất trong dữ liệu (có thể sai nếu 4M được áp dụng ở năm
     khác).

3. Chạy:

   ```bash
   python main.py --config config/settings.yaml
   ```

Mỗi lần có dữ liệu mới, chỉ cần thay file Excel (giữ nguyên tên cột hoặc cập
nhật lại `settings.yaml`) rồi chạy lại lệnh trên — không cần đợi ai duyệt gì
cả vì mọi thứ chạy hoàn toàn trên máy bạn.

## Lấy dữ liệu Mix_result.xlsx trực tiếp từ SQL Server (tuỳ chọn)

Task 2 có thể tự query thẳng từ SQL Server nội bộ
(`DB_DATAMART_SQL.MSE.MSE1_MixResult_Info`) thay vì phải tự export
`Mix_result.xlsx` thủ công — chạy `python main.py` là tool tự query, cache
kết quả ra `data/Mix_result.xlsx`, rồi build report luôn trong 1 lệnh.

1. Cài thêm dependency (chỉ cần trên máy có quyền truy cập SQL Server nội bộ;
   không cần nếu chỉ đọc từ file Excel có sẵn):

   ```bash
   pip install -r requirements-db.txt
   ```

   Máy cần có sẵn **ODBC Driver 17 for SQL Server** (cài ở hệ điều hành,
   không qua pip được).

2. Copy file config mẫu và điền thông tin server thật:

   ```bash
   cp config/db.example.json config/db.json
   ```

   Sửa `server`/`database` trong `config/db.json` (file này đã có trong
   `.gitignore`, sẽ không bị đẩy lên GitHub).

3. Trong `config/settings.yaml`, đặt `task2_mix_result.source: "sql"` (mặc
   định trong file settings.yaml hiện tại đã bật sẵn):

   ```yaml
   task2_mix_result:
     file: "data/Mix_result.xlsx"   # vẫn được dùng để cache kết quả query
     source: "sql"
     sql:
       db_config: "config/db.json"
   ```

4. Chạy report như bình thường — bước query SQL diễn ra tự động trước khi vẽ
   chart:

   ```bash
   python main.py --config config/settings.yaml
   ```

Muốn chỉ lấy dữ liệu mà chưa cần build report (ví dụ để xem trước file
Excel), dùng script độc lập:

```bash
python scripts/fetch_mix_result.py
```

Câu SQL trong `sql/mixresult_query.sql` hiện đang lọc cứng
`MatNo = '0320800451'` và các `MixNo` bắt đầu bằng C2–C9 — sửa trực tiếp file
này nếu cần lấy vật liệu/mix khác. Muốn quay lại đọc từ file Excel có sẵn
(không query SQL nữa), đặt `task2_mix_result.source: "excel"`.

## Cấu trúc project

```
eis-report/
├── main.py                      # entry point
├── eis_report/
│   ├── config.py                 # load + merge YAML config với default
│   ├── cw.py                     # tính CW từ MEETMOMENT hoặc MixNo
│   ├── data_loader.py            # đọc Excel/SQL, tính CW, tính Eis14 nếu thiếu
│   ├── db.py                     # query Mix Result từ SQL Server (Task 2)
│   ├── charts.py                 # vẽ boxplot + timeseries (matplotlib)
│   ├── pptx_builder.py           # ghép chart vào PPTX theo template
│   ├── pipeline.py               # điều phối Task 1/2/3
│   └── cli.py                    # xử lý --config / --demo
├── config/settings.example.yaml  # config mẫu, copy thành settings.yaml
├── config/db.example.json        # config mẫu cho SQL Server, copy thành db.json
├── sql/mixresult_query.sql       # câu query dùng cho Task 2 (source: "sql")
├── scripts/
│   ├── generate_sample_data.py
│   └── fetch_mix_result.py       # lấy dữ liệu SQL độc lập, không build report
├── sample_data/                  # dữ liệu Excel mẫu (đã có sẵn trong repo)
└── output/                       # PPTX + PNG sinh ra (không commit)
```

## Tuỳ biến thêm

- Đổi màu/kích thước chart: mục `style` trong config.
- Muốn tắt hẳn 1 task (ví dụ chưa có file Mix_result): set
  `task2_mix_result.enabled: false`.
- Đổi độ rộng cửa sổ moving average: `task3_timeseries.moving_average_window`.
- Task 2 (`task2_mix_result.year_filter`, mặc định `"current"`): MixNo (vd
  `C636-501`) chứa cả năm (ký tự 2) lẫn CW (ký tự 3-4), nên nếu không lọc,
  boxplot theo CW sẽ gộp lẫn nhiều năm vào chung 1 box. Đặt số cụ thể (vd
  `2025`) để xem 1 năm khác, hoặc `null` để tắt lọc (giữ mọi năm).
- Task 3 (`task3_timeseries.stretch_after_milestone`, mặc định `false`): khi
  bật `true`, chart tách thành 2 panel before/after CW37 và giãn rộng panel
  "after" nếu nó có ít điểm hơn hẳn — hữu ích khi cần zoom sâu vào giai đoạn
  ngay sau mốc 4M, nhưng mặc định để `false` để có 1 timeline liên tục.
- Logic tính toán nằm gọn trong `eis_report/`, dễ chỉnh nếu công thức hoặc
  cách tính CW thay đổi.

## Troubleshooting

- **`KeyError: column X not found`**: tên cột trong config không khớp với
  file Excel thật — mở file, xem tên cột chính xác, sửa lại trong
  `settings.yaml`.
- **`KeyError ... Available columns: ['Unnamed: 0', 'Unnamed: 1', ...]`**:
  toàn bộ cột hiện ra là `Unnamed: N` nghĩa là pandas không đọc đúng dòng
  tiêu đề thật (thường do file có 1 dòng title hoặc merged cell phía trên
  dòng tiêu đề thật). Từ bản này, tool sẽ tự động dò dòng tiêu đề thật dựa
  trên tên cột khai báo trong `columns`/`mixno_column`/`datetime_column` và
  in ra dòng nó tìm được (kèm gợi ý set cứng `header: <số dòng, 0-based>`
  cho task đó trong `settings.yaml` để bỏ qua việc dò mỗi lần chạy). Nếu vẫn
  báo lỗi, mở file Excel thật, đếm xem dòng tiêu đề thật là dòng số mấy
  (dòng 1 = header 0, dòng 2 = header 1, ...) rồi khai báo `header:` đó cho
  task tương ứng.
- **CW ra `NaN`/thiếu tuần**: kiểm tra định dạng `MEETMOMENT` (phải là ngày
  giờ hợp lệ) hoặc định dạng `MixNo` (ký tự 3–4 phải là số, ví dụ `C636-501`).
- **Timeseries chia sai before/after**: set rõ `milestone.year` hoặc
  `milestone.date` trong config thay vì để tool tự đoán.
