-- Nguồn 2: dữ liệu đo sản xuất từ Oracle QM3 — chỉ lấy operation 4020.
--
-- !!! CẦN ĐIỀN: tên bảng/view và tên cột thật trong schema QM3 !!!
-- Mọi chỗ dạng <...> bên dưới phải được thay trước khi chạy; script sẽ từ chối
-- chạy nếu còn sót dấu <...>.
-- Chưa biết tên bảng/cột?  Chạy:
--     python scripts/fetch_source2_production.py --discover
-- -> ra file data/raw/source2_production/_qm3_schema_discovery.xlsx liệt kê
--    các bảng/view có cột kiểu MEETMOMENT / CHARGE / OPERATION / EIS / MATERIAL.
--
-- Tham số (script tự truyền vào, không sửa tay):
--   :date_from   datetime, bao gồm
--   :date_to     datetime, không bao gồm
--   :material    1 mã FB (script chạy lần lượt từng FB trong material_mapping)
--   :operation   4020
-- Giữ nguyên alias cột đầu ra (MEETMOMENT, CHARGE, "Eis 1"...) để khớp với
-- phần tạo report hiện có (Task 1 đọc đúng các tên này).
SELECT
    m.<MEETMOMENT_COL>  AS MEETMOMENT,
    m.<CHARGE_COL>      AS CHARGE,
    m.<MATERIAL_COL>    AS MATERIAL,
    m.<OPERATION_COL>   AS OPERATION,
    m.<EIS1_COL>        AS "Eis 1",
    m.<EIS2_COL>        AS "Eis 2",
    m.<EIS4_COL>        AS "Eis 4",
    m.<EIS5_COL>        AS "Eis 5"
FROM <SCHEMA>.<TABLE_OR_VIEW> m
WHERE m.<MEETMOMENT_COL> >= :date_from
  AND m.<MEETMOMENT_COL> <  :date_to
  AND m.<MATERIAL_COL>    = :material
  AND m.<OPERATION_COL>   = :operation
ORDER BY m.<MEETMOMENT_COL>
