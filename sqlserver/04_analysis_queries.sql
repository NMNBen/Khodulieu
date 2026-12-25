-- CÂU HỎI NGHIỆP VỤ (SQL Server)
-- AVG trên cột INT trả về số nguyên trong SQL Server, nên các tỷ lệ đều nhân 100.0 trước khi tính AVG.
USE CzechBankDW;
GO

-- [A1] Tăng trưởng theo năm và so với năm trước.
SELECT nam, so_giao_dich, CAST(tien_vao AS DECIMAL(12,1)) AS tien_vao_trieu,
       CAST(100.0*(tien_vao/LAG(tien_vao) OVER (ORDER BY nam)-1) AS DECIMAL(9,1)) AS tang_truong_pct
FROM (SELECT d.year AS nam, COUNT(*) AS so_giao_dich, SUM(f.credit_cents)/1e8 AS tien_vao
      FROM fact_transaction f JOIN dim_date d ON d.date_key=f.date_key GROUP BY d.year) t
ORDER BY nam;

-- [A2] Tính mùa vụ: tiền vào bình quân theo tháng trong năm, 1996-1998.
SELECT month AS thang, CAST(AVG(v) AS DECIMAL(12,1)) AS tien_vao_bq_trieu
FROM (SELECT d.year, d.month, SUM(f.credit_cents)/1e8 AS v
      FROM fact_transaction f JOIN dim_date d ON d.date_key=f.date_key
      WHERE d.year>=1996 GROUP BY d.year, d.month) t
GROUP BY month ORDER BY month;

-- [A3] Phép đo bán cộng: tổng số dư cuối mỗi năm. Chỉ lấy tháng 12, không cộng 12 tháng.
SELECT d.year AS nam, COUNT(*) AS so_tai_khoan,
       CAST(SUM(m.closing_balance_cents)/1e8 AS DECIMAL(12,1)) AS tong_so_du_trieu,
       CAST(AVG(m.closing_balance_cents/100.0) AS DECIMAL(12,0)) AS so_du_bq_czk
FROM fact_account_month m JOIN dim_date d ON d.date_key=m.month_end_key
WHERE d.month=12 GROUP BY d.year ORDER BY d.year;

-- [A4] Tỷ lệ nợ xấu theo vùng.
SELECT g.region_name AS vung, COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       CAST(AVG(100.0*s.is_bad) AS DECIMAL(5,1)) AS ty_le_no_xau_pct
FROM fact_loan l
JOIN dim_loan_status s ON s.loan_status_key=l.loan_status_key
JOIN dim_district g ON g.district_key=l.branch_district_key
GROUP BY g.region_name ORDER BY ty_le_no_xau_pct DESC;

-- [A5] Tín hiệu cảnh báo sớm: số dư âm trước ngày vay (nối hai fact qua chiều tài khoản dùng chung).
SELECT x.tin_hieu, COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       CAST(AVG(100.0*s.is_bad) AS DECIMAL(5,1)) AS ty_le_no_xau_pct
FROM fact_loan l
JOIN dim_loan_status s ON s.loan_status_key=l.loan_status_key
JOIN fact_account_journey j ON j.account_key=l.account_key
CROSS APPLY (SELECT CASE WHEN j.first_negative_date_key < l.date_key
                         THEN N'Có số dư âm trước khi vay' ELSE N'Không' END AS tin_hieu) x
GROUP BY x.tin_hieu ORDER BY ty_le_no_xau_pct DESC;

-- [A6] Mức sở hữu sản phẩm theo phân khúc số dư.
SELECT value_segment AS phan_khuc, COUNT(*) AS tai_khoan,
       CAST(AVG(avg_balance_cents/100.0) AS DECIMAL(12,0)) AS so_du_bq_czk,
       CAST(AVG(100.0*has_card) AS DECIMAL(5,1)) AS co_the_pct,
       CAST(AVG(100.0*has_loan) AS DECIMAL(5,1)) AS co_vay_pct,
       CAST(AVG(100.0*has_order) AS DECIMAL(5,1)) AS co_lenh_dinh_ky_pct
FROM mart_customer_360 GROUP BY value_segment ORDER BY so_du_bq_czk DESC;

-- [A7] Khách hàng tiềm năng phát hành thẻ: phân khúc Cao, chưa có thẻ, chưa từng âm.
SELECT region_name AS vung, COUNT(*) AS so_khach_hang,
       CAST(AVG(avg_balance_cents/100.0) AS DECIMAL(12,0)) AS so_du_bq_czk
FROM mart_customer_360
WHERE value_segment=N'Cao' AND has_card=0 AND ever_negative=0
GROUP BY region_name ORDER BY so_khach_hang DESC;

-- [A8] Vòng đời tài khoản: thời gian đến thẻ và khoản vay đầu tiên (accumulating snapshot).
SELECT d.year AS nam_mo, COUNT(*) AS tai_khoan,
       CAST(AVG(1.0*j.days_to_card) AS DECIMAL(9,0)) AS ngay_den_the,
       CAST(AVG(1.0*j.days_to_loan) AS DECIMAL(9,0)) AS ngay_den_vay
FROM fact_account_journey j JOIN dim_date d ON d.date_key=j.open_date_key
GROUP BY d.year ORDER BY d.year;

-- [A9] SCD Type 2: số vụ phạm tội đúng theo phiên bản có hiệu lực tại thời điểm giao dịch.
SELECT g.region_name AS vung, CASE g.is_current WHEN 1 THEN '1996' ELSE '1995' END AS phien_ban,
       CAST(1000.0*SUM(g.crime_count)/SUM(CASE WHEN g.crime_count IS NOT NULL THEN g.population END) AS DECIMAL(9,1)) AS toi_pham_tren_1000_dan,
       CAST(AVG(g.unemployment_rate) AS DECIMAL(9,2)) AS that_nghiep_bq_pct
FROM dim_district g GROUP BY g.region_name, g.is_current ORDER BY vung, phien_ban;

-- [A10] Học máy: tỷ lệ nợ xấu thực tế theo nhóm điểm rủi ro của mô hình.
SELECT r.risk_band AS nhom_rui_ro, COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       CAST(AVG(100.0*s.is_bad) AS DECIMAL(5,1)) AS ty_le_no_xau_pct,
       CAST(SUM(l.principal_cents)/1e8 AS DECIMAL(12,1)) AS tien_goc_trieu
FROM ml_loan_score r
JOIN fact_loan l ON l.loan_id=r.loan_id
JOIN dim_loan_status s ON s.loan_status_key=l.loan_status_key
GROUP BY r.risk_band ORDER BY ty_le_no_xau_pct DESC;

-- [A11] Học máy: hồ sơ của từng cụm khách hàng. Tuổi, thẻ và khoản vay không tham gia phân cụm.
SELECT c.cluster_name AS cum, COUNT(*) AS tai_khoan,
       CAST(AVG(m.avg_monthly_credit_cents/100.0) AS DECIMAL(12,0)) AS tien_vao_thang_czk,
       CAST(AVG(m.avg_balance_cents/100.0) AS DECIMAL(12,0)) AS so_du_bq_czk,
       CAST(AVG(c.tx_per_month) AS DECIMAL(9,1)) AS giao_dich_thang,
       CAST(AVG(100.0*c.cash_share) AS DECIMAL(5,1)) AS tien_mat_pct,
       CAST(AVG(1.0*(1998-k.birth_year)) AS DECIMAL(5,1)) AS tuoi_bq,
       CAST(AVG(100.0*m.has_card) AS DECIMAL(5,1)) AS co_the_pct,
       CAST(AVG(100.0*m.has_loan) AS DECIMAL(5,1)) AS co_vay_pct,
       CAST(AVG(100.0*m.has_order) AS DECIMAL(5,1)) AS co_lenh_dinh_ky_pct
FROM ml_customer_segment c
JOIN mart_customer_360 m ON m.account_key=c.account_key
JOIN dim_client k ON k.client_key=m.client_key
GROUP BY c.cluster_id, c.cluster_name ORDER BY c.cluster_id;
