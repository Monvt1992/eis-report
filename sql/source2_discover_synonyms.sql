-- Synonym mà QM3R dùng được, trỏ tới bảng ở schema khác (dữ liệu đo có thể
-- nằm ở schema khác và chỉ được cấp quyền qua synonym).
SELECT owner, synonym_name, table_owner, table_name, db_link
FROM all_synonyms
WHERE table_owner NOT IN ('SYS', 'SYSTEM', 'XDB', 'MDSYS', 'CTXSYS', 'ORDSYS',
                          'OLAPSYS', 'WMSYS', 'DBSNMP', 'APPQOSSYS', 'OUTLN',
                          'GSMADMIN_INTERNAL', 'LBACSYS', 'DVSYS', 'AUDSYS',
                          'OJVMSYS', 'ORDDATA', 'EXFSYS', 'ORDPLUGINS', 'MDDATA',
                          'SYSMAN', 'SI_INFORMTN_SCHEMA')
  AND table_owner NOT LIKE 'APEX\_%' ESCAPE '\'
ORDER BY table_owner, table_name
