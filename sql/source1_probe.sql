-- Dò mã vật liệu có trong bảng Mix result (chỉ đếm, không lấy dữ liệu chi tiết).
-- Dùng khi query nguồn 1 ra 0 dòng: xem mã trong mapping có đúng cột
-- ElementNEMaterialNumber không. Tham số script tự truyền: date_from.
SELECT
    ElementNEMaterialNumber AS MatNo,
    COUNT(DISTINCT MIXNO)   AS n_mix,
    MIN(MIXCreatime)        AS first_mix,
    MAX(MIXCreatime)        AS last_mix,
    MIN(MIXNO)              AS example_mixno
FROM [DB_DATAMART_SQL].[MSE].[MSE1_MixResult_Info]
WHERE MIXCreatime >= :date_from
GROUP BY ElementNEMaterialNumber
ORDER BY n_mix DESC
