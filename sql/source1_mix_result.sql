-- Nguồn 1: Mix Result từ SQL Server (DB_DATAMART_SQL)
-- Tham số script tự truyền vào (không sửa tay):
--   date_from = ngày bắt đầu (bao gồm), date_to = ngày kết thúc (không bao gồm),
--   materials = danh sách mã Mix lấy từ config/material_mapping.xlsx
-- (Script tự bỏ comment trước khi chạy.)
-- Cột trả về MatNo được script dùng để chia file theo từng Mix.
WITH mix_data AS (
    SELECT DISTINCT
        [ElementNEBatch],
        [MIXNO],
        [SH],
        [WtAvgEis1],
        [WtAvgEis2],
        [WtAvgEis3],
        [WtAvgEis4],
        ISNULL([WtAvgEis5], 0) AS WtAvgEis5,
        ISNULL([WtAvgEis6], 0) AS WtAvgEis6,
        [ElementNEMaterialNumber],
        [MIXCreatime]
    FROM [DB_DATAMART_SQL].[MSE].[MSE1_MixResult_Info]
    WHERE [MIXCreatime] >= :date_from
      AND [MIXCreatime] <  :date_to
      AND [ElementNEMaterialNumber] IN :materials
)
SELECT
    ElementNEMaterialNumber AS MatNo,
    MIXNO                   AS MixNo,
    MIXCreatime             AS MixCreateTime,
    COUNT(*)                AS NoOfBatches,
    AVG(SH)                 AS SaddleHeight,
    SUM(WtAvgEis1)          AS WtAvgEis1,
    SUM(WtAvgEis2)          AS WtAvgEis2,
    SUM(WtAvgEis3)          AS WtAvgEis3,
    SUM(WtAvgEis4)          AS WtAvgEis4,
    SUM(WtAvgEis5)          AS WtAvgEis5,
    SUM(WtAvgEis6)          AS WtAvgEis6,
    SUM(WtAvgEis4 + ABS(WtAvgEis1) - ABS(WtAvgEis2)) AS WtAvgEis14
FROM mix_data
GROUP BY ElementNEMaterialNumber, MIXNO, MIXCreatime
ORDER BY MatNo, MixNo
