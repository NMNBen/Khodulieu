-- CÁC PHÉP TOÁN OLAP TRÊN KHO (SQL Server)
-- Tiền lưu bằng cent: chia 1e8 để ra triệu CZK, chia 100 để ra CZK.
USE CzechBankDW;
GO

-- [O1] ROLL-UP: cuộn từ quý lên năm và tổng toàn kỳ.
SELECT d.year AS nam,
       CASE GROUPING_ID(d.year, d.quarter) WHEN 0 THEN CONCAT(N'Q', d.quarter)
            WHEN 1 THEN N'Cả năm' ELSE N'Toàn kỳ' END AS quy,
       COUNT(*) AS so_giao_dich,
       CAST(SUM(f.credit_cents)/1e8 AS DECIMAL(12,2)) AS tien_vao_trieu,
       CAST(SUM(f.debit_cents)/1e8 AS DECIMAL(12,2)) AS tien_ra_trieu
FROM fact_transaction f JOIN dim_date d ON d.date_key=f.date_key
GROUP BY ROLLUP(d.year, d.quarter)
ORDER BY GROUPING(d.year), d.year, GROUPING(d.quarter), d.quarter;

-- [O2] DRILL-DOWN: khoan từ vùng Bắc Moravia xuống từng quận/huyện, năm 1998.
SELECT g.district_name AS quan_huyen, COUNT(*) AS so_giao_dich,
       CAST(SUM(f.credit_cents)/1e8 AS DECIMAL(12,2)) AS tien_vao_trieu
FROM fact_transaction f
JOIN dim_date d ON d.date_key=f.date_key
JOIN dim_district g ON g.district_key=f.branch_district_key
WHERE g.region_name=N'Bắc Moravia' AND d.year=1998
GROUP BY g.district_name ORDER BY so_giao_dich DESC;

-- [O3] SLICE: cố định một giá trị của một chiều (hình thức = Rút bằng thẻ).
SELECT d.year AS nam, COUNT(*) AS so_giao_dich,
       CAST(SUM(f.amount_cents)/1e8 AS DECIMAL(12,2)) AS gia_tri_trieu
FROM fact_transaction f
JOIN dim_date d ON d.date_key=f.date_key
JOIN dim_transaction_category c ON c.category_key=f.category_key
WHERE c.operation_name=N'Rút bằng thẻ'
GROUP BY d.year ORDER BY d.year;

-- [O4] DICE: giới hạn đồng thời ba chiều (hai năm, hai vùng, hai mục đích).
SELECT d.year AS nam, g.region_name AS vung, c.purpose_name AS muc_dich,
       COUNT(*) AS so_giao_dich, CAST(SUM(f.amount_cents)/1e8 AS DECIMAL(12,2)) AS gia_tri_trieu
FROM fact_transaction f
JOIN dim_date d ON d.date_key=f.date_key
JOIN dim_district g ON g.district_key=f.branch_district_key
JOIN dim_transaction_category c ON c.category_key=f.category_key
WHERE d.year IN (1997,1998) AND g.region_name IN (N'Praha',N'Nam Moravia')
  AND c.purpose_name IN (N'Trả nợ vay',N'Bảo hiểm')
GROUP BY d.year, g.region_name, c.purpose_name ORDER BY nam, vung, muc_dich;

-- [O5] PIVOT: xoay năm thành cột, vùng thành dòng (triệu CZK tiền vào).
SELECT vung, CAST([1996]/1e8 AS DECIMAL(12,1)) AS nam_1996,
       CAST([1997]/1e8 AS DECIMAL(12,1)) AS nam_1997,
       CAST([1998]/1e8 AS DECIMAL(12,1)) AS nam_1998
FROM (SELECT g.region_name AS vung, a.year_month/100 AS nam, a.amount_cents
      FROM agg_month_district_category a
      JOIN dim_district g ON g.district_id=a.district_id AND g.is_current=1
      JOIN dim_transaction_category c ON c.category_key=a.category_key
      WHERE c.direction=N'Tiền vào') s
PIVOT (SUM(amount_cents) FOR nam IN ([1996],[1997],[1998])) p
ORDER BY nam_1998 DESC;

-- [O6] DRILL-THROUGH: từ một ô tổng hợp về giao dịch gốc trong fact.
SELECT TOP (10) f.trans_id, d.full_date AS ngay, a.account_id, c.purpose_name AS muc_dich,
       CAST(f.amount_cents/100.0 AS DECIMAL(12,2)) AS so_tien_czk
FROM fact_transaction f
JOIN dim_date d ON d.date_key=f.date_key
JOIN dim_account a ON a.account_key=f.account_key
JOIN dim_transaction_category c ON c.category_key=f.category_key
JOIN dim_district g ON g.district_key=f.branch_district_key
WHERE d.year_month=199812 AND g.district_name=N'Hl.m. Praha' AND c.purpose_name=N'Trả nợ vay'
ORDER BY f.amount_cents DESC;
