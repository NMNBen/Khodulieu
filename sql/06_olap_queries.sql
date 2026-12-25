-- CÁC PHÉP TOÁN OLAP TRÊN KHO (chạy trên warehouse/bank_dw.sqlite)
-- SQLite không có ROLLUP/CUBE nên tổng phụ được ghép bằng UNION ALL.

-- [O1] ROLL-UP: cuộn từ quý lên năm và tổng toàn kỳ.
WITH q AS (
  SELECT d.year, d.quarter, COUNT(*) n, SUM(f.credit_cents)/1e8 cr, SUM(f.debit_cents)/1e8 dr
  FROM fact_transaction f JOIN dim_date d USING(date_key) GROUP BY d.year, d.quarter
)
SELECT nam, quy, so_giao_dich, ROUND(tien_vao,2) AS tien_vao_trieu, ROUND(tien_ra,2) AS tien_ra_trieu FROM (
  SELECT year AS nam, 'Q'||quarter AS quy, n AS so_giao_dich, cr AS tien_vao, dr AS tien_ra FROM q
  UNION ALL SELECT year, 'Cả năm', SUM(n), SUM(cr), SUM(dr) FROM q GROUP BY year
  UNION ALL SELECT 9999, 'Toàn kỳ', SUM(n), SUM(cr), SUM(dr) FROM q
) ORDER BY nam, quy='Cả năm', quy;

-- [O2] DRILL-DOWN: khoan từ vùng Bắc Moravia xuống từng quận/huyện, năm 1998.
SELECT g.district_name AS quan_huyen, COUNT(*) AS so_giao_dich,
       ROUND(SUM(f.credit_cents)/1e8,2) AS tien_vao_trieu
FROM fact_transaction f
JOIN dim_date d USING(date_key)
JOIN dim_district g ON g.district_key=f.branch_district_key
WHERE g.region_name='Bắc Moravia' AND d.year=1998
GROUP BY g.district_name ORDER BY so_giao_dich DESC;

-- [O3] SLICE: cố định một giá trị của một chiều (hình thức = Rút bằng thẻ).
SELECT d.year AS nam, COUNT(*) AS so_giao_dich, ROUND(SUM(f.amount_cents)/1e8,2) AS gia_tri_trieu
FROM fact_transaction f
JOIN dim_date d USING(date_key)
JOIN dim_transaction_category c USING(category_key)
WHERE c.operation_name='Rút bằng thẻ'
GROUP BY d.year ORDER BY d.year;

-- [O4] DICE: giới hạn đồng thời ba chiều (hai năm, hai vùng, hai mục đích).
SELECT d.year AS nam, g.region_name AS vung, c.purpose_name AS muc_dich,
       COUNT(*) AS so_giao_dich, ROUND(SUM(f.amount_cents)/1e8,2) AS gia_tri_trieu
FROM fact_transaction f
JOIN dim_date d USING(date_key)
JOIN dim_district g ON g.district_key=f.branch_district_key
JOIN dim_transaction_category c USING(category_key)
WHERE d.year IN (1997,1998) AND g.region_name IN ('Praha','Nam Moravia')
  AND c.purpose_name IN ('Trả nợ vay','Bảo hiểm')
GROUP BY 1,2,3 ORDER BY 1,2,3;

-- [O5] PIVOT: xoay năm thành cột, vùng thành dòng (triệu CZK tiền vào).
SELECT g.region_name AS vung,
       ROUND(SUM(CASE WHEN a.year_month/100=1996 THEN a.amount_cents END)/1e8,1) AS nam_1996,
       ROUND(SUM(CASE WHEN a.year_month/100=1997 THEN a.amount_cents END)/1e8,1) AS nam_1997,
       ROUND(SUM(CASE WHEN a.year_month/100=1998 THEN a.amount_cents END)/1e8,1) AS nam_1998
FROM agg_month_district_category a
JOIN dim_district g ON g.district_id=a.district_id AND g.is_current=1
JOIN dim_transaction_category c USING(category_key)
WHERE c.direction='Tiền vào'
GROUP BY g.region_name ORDER BY nam_1998 DESC;

-- [O6] DRILL-THROUGH: từ một ô tổng hợp về giao dịch gốc trong fact.
SELECT f.trans_id, d.full_date AS ngay, a.account_id, c.purpose_name AS muc_dich, f.amount_cents/100.0 AS so_tien_czk
FROM fact_transaction f
JOIN dim_date d USING(date_key) JOIN dim_account a USING(account_key)
JOIN dim_transaction_category c USING(category_key)
JOIN dim_district g ON g.district_key=f.branch_district_key
WHERE d.year_month=199812 AND g.district_name='Hl.m. Praha' AND c.purpose_name='Trả nợ vay'
ORDER BY f.amount_cents DESC LIMIT 10;
