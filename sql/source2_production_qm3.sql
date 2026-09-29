-- Nguồn 2: giá trị đo đơn lẻ từ QM3 (bảng giao tiếp SAP QM), 1 mã FB, 1 operation.
--   QAISE = từng giá trị đo (MESSWERT) theo lô kiểm (PRUEFLOS), operation
--           (VORNR), đặc tính (MERKNR), mẫu (PROBENR), chi tiết (STUECKNR)
--   QAIPP = điểm lấy mẫu: CHARGE (cột USERC1, dạng 260102A991) + thời điểm
--   QAIMV = tên đặc tính (KURZTEXT, vd Eis 1) + dung sai
-- Các cột CHAR có khoảng trắng đuôi nên phải TRIM khi so sánh. Thêm điều kiện
-- MATNR LIKE 'mã%' để Oracle dùng được index trên MATNR (TRIM thì không).
-- QAIPP có 2 dòng cho mỗi mẫu (Q83/Q84) và dữ liệu có thể bị gửi lại nhiều lần
-- -> gom nhóm / lấy bản mới nhất.
-- Tham số script tự truyền vào: date_from, date_to, material (mã FB), operation.
-- Kết quả dạng "dài" (1 dòng = 1 giá trị đo); script tự xoay thành 1 dòng / mẫu.
WITH se AS (
    SELECT
        TRIM(s.PRUEFLOS)  AS PRUEFLOS,
        TRIM(s.PLNFL)     AS PLNFL,
        TRIM(s.VORNR)     AS VORNR,
        TRIM(s.MERKNR)    AS MERKNR,
        TRIM(s.PROBENR)   AS PROBENR,
        s.STUECKNR        AS STUECKNR,
        s.MESSWERT        AS MESSWERT,
        TRIM(s.BEWERTUNG) AS BEWERTUNG,
        TRIM(s.MASCHINE)  AS MASCHINE,
        s.PRUEFDATUV + (s.PRUEFZEITV - TRUNC(s.PRUEFZEITV)) AS MEASURE_TIME,
        ROW_NUMBER() OVER (
            PARTITION BY s.PRUEFLOS, s.PLNFL, s.VORNR, s.MERKNR, s.PROBENR, s.STUECKNR
            ORDER BY s.LAST_DATE DESC NULLS LAST, s.UP_LFNR DESC
        ) AS RN
    FROM QM3.QAISE s
    WHERE s.PRUEFDATUV >= TRUNC(:date_from)
      AND s.PRUEFDATUV <  :date_to
      AND s.MATNR LIKE :material || '%'
      AND TRIM(s.MATNR) = :material
      AND TRIM(s.VORNR) = :operation
      AND s.MESSWERT IS NOT NULL
),
pp AS (
    SELECT
        TRIM(p.PRUEFLOS) AS PRUEFLOS,
        TRIM(p.PLNFL)    AS PLNFL,
        TRIM(p.VORNR)    AS VORNR,
        TRIM(p.PROBENR)  AS PROBENR,
        MAX(TRIM(p.USERC1)) AS CHARGE,
        MAX(TRIM(p.CHARG))  AS CHARG,
        MIN(p.PRUEFDATUM)   AS SAMPLE_TIME
    FROM QM3.QAIPP p
    WHERE p.MATNR LIKE :material || '%'
      AND TRIM(p.MATNR) = :material
      AND TRIM(p.VORNR) = :operation
      AND p.PRUEFDATUM >= TRUNC(:date_from) - 1
      AND p.PRUEFDATUM <  :date_to + 1
    GROUP BY TRIM(p.PRUEFLOS), TRIM(p.PLNFL), TRIM(p.VORNR), TRIM(p.PROBENR)
),
mv AS (
    SELECT
        TRIM(m.PRUEFLOS) AS PRUEFLOS,
        TRIM(m.PLNFL)    AS PLNFL,
        TRIM(m.VORNR)    AS VORNR,
        TRIM(m.MERKNR)   AS MERKNR,
        MAX(TRIM(m.KURZTEXT))   AS KURZTEXT,
        MAX(TRIM(m.VERWMERKM))  AS VERWMERKM,
        MAX(TRIM(m.SOLLWERT))   AS SOLLWERT,
        MAX(TRIM(m.TOLERANZUN)) AS TOL_LOW,
        MAX(TRIM(m.TOLERANZOB)) AS TOL_HIGH,
        MAX(TRIM(m.MASSEINHSW)) AS UNIT
    FROM QM3.QAIMV m
    WHERE TRIM(m.VORNR) = :operation
      AND TRIM(m.PRUEFLOS) IN (SELECT DISTINCT PRUEFLOS FROM se)
    GROUP BY TRIM(m.PRUEFLOS), TRIM(m.PLNFL), TRIM(m.VORNR), TRIM(m.MERKNR)
)
SELECT
    se.PRUEFLOS, se.VORNR AS OPERATION, se.MERKNR, mv.KURZTEXT, mv.VERWMERKM,
    se.PROBENR, se.STUECKNR, se.MESSWERT, se.BEWERTUNG, se.MASCHINE,
    se.MEASURE_TIME, pp.SAMPLE_TIME, pp.CHARGE, pp.CHARG,
    mv.SOLLWERT, mv.TOL_LOW, mv.TOL_HIGH, mv.UNIT
FROM se
LEFT JOIN pp
       ON pp.PRUEFLOS = se.PRUEFLOS AND pp.PLNFL = se.PLNFL
      AND pp.VORNR = se.VORNR AND pp.PROBENR = se.PROBENR
LEFT JOIN mv
       ON mv.PRUEFLOS = se.PRUEFLOS AND mv.PLNFL = se.PLNFL
      AND mv.VORNR = se.VORNR AND mv.MERKNR = se.MERKNR
WHERE se.RN = 1
ORDER BY se.MEASURE_TIME, se.PRUEFLOS, se.PROBENR, se.MERKNR, se.STUECKNR
