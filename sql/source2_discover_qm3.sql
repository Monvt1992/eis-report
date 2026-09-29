-- Dò schema QM3: liệt kê TẤT CẢ cột của mọi bảng/view mà user QM3R đọc được
-- (trừ schema hệ thống Oracle). Chỉ đọc metadata, không đụng dữ liệu.
-- Script sẽ tự chấm điểm bảng theo từ khoá và lấy 20 dòng mẫu của các bảng
-- điểm cao nhất.
SELECT owner, table_name, column_name, data_type, column_id
FROM all_tab_columns
WHERE owner NOT IN ('SYS', 'SYSTEM', 'XDB', 'MDSYS', 'CTXSYS', 'ORDSYS',
                    'OLAPSYS', 'WMSYS', 'DBSNMP', 'APPQOSSYS', 'OUTLN',
                    'GSMADMIN_INTERNAL', 'LBACSYS', 'DVSYS', 'AUDSYS',
                    'OJVMSYS', 'ORDDATA', 'EXFSYS', 'ORACLE_OCM', 'DVF',
                    'SI_INFORMTN_SCHEMA', 'ORDPLUGINS', 'MDDATA', 'SYSMAN',
                    'FLOWS_FILES', 'APEX_PUBLIC_USER', 'DIP', 'OWBSYS')
  AND owner NOT LIKE 'APEX\_%' ESCAPE '\'
  AND table_name NOT LIKE 'BIN$%'
ORDER BY owner, table_name, column_id
