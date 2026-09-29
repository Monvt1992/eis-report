-- Dò schema QM3: liệt kê các bảng/view mà user QM3R đọc được có cột liên quan
-- tới dữ liệu đo sản xuất. Chỉ đọc metadata, không đụng tới dữ liệu.
SELECT owner, table_name, column_name, data_type, column_id
FROM all_tab_columns
WHERE owner NOT IN ('SYS', 'SYSTEM', 'XDB', 'MDSYS', 'CTXSYS', 'ORDSYS',
                    'OLAPSYS', 'WMSYS', 'DBSNMP', 'APPQOSSYS', 'OUTLN',
                    'GSMADMIN_INTERNAL', 'LBACSYS', 'DVSYS', 'AUDSYS',
                    'OJVMSYS', 'ORDDATA')
  AND (   column_name LIKE '%MEETMOMENT%'
       OR column_name LIKE '%CHARGE%'
       OR column_name LIKE '%OPERA%'
       OR column_name LIKE '%BEWERK%'
       OR column_name LIKE '%EIS%'
       OR column_name LIKE '%MATERI%'
       OR column_name LIKE '%ARTIKEL%'
       OR column_name LIKE '%SACHNR%'
       OR column_name LIKE '%PARTNO%')
ORDER BY owner, table_name, column_id
