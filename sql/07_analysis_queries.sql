-- CÂU HỎI NGHIỆP VỤ (chạy trên warehouse/bank_dw.sqlite)

-- [A1] Tăng trưởng theo năm và so với năm trước.
SELECT nam, so_giao_dich, ROUND(tien_vao,1) AS tien_vao_trieu,
       ROUND(100.0*(tien_vao/LAG(tien_vao) OVER (ORDER BY nam)-1),1) AS tang_truong_pct
FROM (SELECT d.year AS nam, COUNT(*) AS so_giao_dich, SUM(f.credit_cents)/1e8 AS tien_vao
      FROM fact_transaction f JOIN dim_date d USING(date_key) GROUP BY d.year)
ORDER BY nam;

-- [A2] Tính mùa vụ: tiền vào bình quân theo tháng trong năm, 1996-1998.
SELECT month AS thang, ROUND(AVG(v),1) AS tien_vao_bq_trieu
FROM (SELECT d.year, d.month, SUM(f.credit_cents)/1e8 v
      FROM fact_transaction f JOIN dim_date d USING(date_key) WHERE d.year>=1996 GROUP BY 1,2)
GROUP BY month ORDER BY month;

-- [A3] Phép đo bán cộng: tổng số dư cuối mỗi năm. Chỉ lấy tháng 12, không cộng 12 tháng.
SELECT d.year AS nam, COUNT(*) AS so_tai_khoan, ROUND(SUM(m.closing_balance_cents)/1e8,1) AS tong_so_du_trieu,
       ROUND(AVG(m.closing_balance_cents)/100.0) AS so_du_bq_czk
FROM fact_account_month m JOIN dim_date d ON d.date_key=m.month_end_key
WHERE d.month=12 GROUP BY d.year ORDER BY d.year;

-- [A4] Tỷ lệ nợ xấu theo vùng.
SELECT g.region_name AS vung, COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       ROUND(100.0*AVG(s.is_bad),1) AS ty_le_no_xau_pct
FROM fact_loan l JOIN dim_loan_status s USING(loan_status_key)
JOIN dim_district g ON g.district_key=l.branch_district_key
GROUP BY g.region_name ORDER BY ty_le_no_xau_pct DESC;

-- [A5] Tín hiệu cảnh báo sớm: số dư âm trước ngày vay (nối hai fact qua chiều tài khoản dùng chung).
SELECT CASE WHEN j.first_negative_date_key < l.date_key
            THEN 'Có số dư âm trước khi vay' ELSE 'Không' END AS tin_hieu,
       COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       ROUND(100.0*AVG(s.is_bad),1) AS ty_le_no_xau_pct
FROM fact_loan l JOIN dim_loan_status s USING(loan_status_key)
JOIN fact_account_journey j USING(account_key)
GROUP BY 1 ORDER BY 4 DESC;

-- [A6] Mức sở hữu sản phẩm theo phân khúc số dư.
SELECT value_segment AS phan_khuc, COUNT(*) AS tai_khoan,
       ROUND(AVG(avg_balance_cents)/100.0) AS so_du_bq_czk,
       ROUND(100.0*AVG(has_card),1) AS co_the_pct, ROUND(100.0*AVG(has_loan),1) AS co_vay_pct,
       ROUND(100.0*AVG(has_order),1) AS co_lenh_dinh_ky_pct
FROM mart_customer_360 GROUP BY 1 ORDER BY 3 DESC;

-- [A7] Khách hàng tiềm năng phát hành thẻ: phân khúc Cao, chưa có thẻ, chưa từng âm.
SELECT region_name AS vung, COUNT(*) AS so_khach_hang, ROUND(AVG(avg_balance_cents)/100.0) AS so_du_bq_czk
FROM mart_customer_360
WHERE value_segment='Cao' AND has_card=0 AND ever_negative=0
GROUP BY 1 ORDER BY 2 DESC;

-- [A8] Vòng đời tài khoản: thời gian đến thẻ và khoản vay đầu tiên (accumulating snapshot).
SELECT d.year AS nam_mo, COUNT(*) AS tai_khoan, ROUND(AVG(j.days_to_card)) AS ngay_den_the,
       ROUND(AVG(j.days_to_loan)) AS ngay_den_vay
FROM fact_account_journey j JOIN dim_date d ON d.date_key=j.open_date_key
GROUP BY d.year ORDER BY d.year;

-- [A9] SCD Type 2: số vụ phạm tội đúng theo phiên bản có hiệu lực tại thời điểm giao dịch.
SELECT g.region_name AS vung, CASE g.is_current WHEN 1 THEN '1996' ELSE '1995' END AS phien_ban,
       ROUND(1000.0*SUM(g.crime_count)/SUM(CASE WHEN g.crime_count IS NOT NULL THEN g.population END),1) AS toi_pham_tren_1000_dan,
       ROUND(AVG(g.unemployment_rate),2) AS that_nghiep_bq_pct
FROM dim_district g GROUP BY 1,2 ORDER BY 1,2;

-- [A10] Học máy: tỷ lệ nợ xấu thực tế theo nhóm điểm rủi ro của mô hình.
SELECT r.risk_band AS nhom_rui_ro, COUNT(*) AS khoan_vay, SUM(s.is_bad) AS no_xau,
       ROUND(100.0*AVG(s.is_bad),1) AS ty_le_no_xau_pct, ROUND(SUM(l.principal_cents)/1e8,1) AS tien_goc_trieu
FROM ml_loan_score r JOIN fact_loan l USING(loan_id) JOIN dim_loan_status s USING(loan_status_key)
GROUP BY r.risk_band ORDER BY ty_le_no_xau_pct DESC;

-- [A11] Học máy: hồ sơ của từng cụm khách hàng. Tuổi, thẻ và khoản vay không tham gia phân cụm.
SELECT c.cluster_name AS cum, COUNT(*) AS tai_khoan,
       ROUND(AVG(m.avg_monthly_credit_cents)/100.0) AS tien_vao_thang_czk, ROUND(AVG(m.avg_balance_cents)/100.0) AS so_du_bq_czk,
       ROUND(AVG(c.tx_per_month),1) AS giao_dich_thang, ROUND(100.0*AVG(c.cash_share),1) AS tien_mat_pct,
       ROUND(AVG(1998-k.birth_year),1) AS tuoi_bq, ROUND(100.0*AVG(m.has_card),1) AS co_the_pct,
       ROUND(100.0*AVG(m.has_loan),1) AS co_vay_pct, ROUND(100.0*AVG(m.has_order),1) AS co_lenh_dinh_ky_pct
FROM ml_customer_segment c JOIN mart_customer_360 m USING(account_key) JOIN dim_client k ON k.client_key=m.client_key
GROUP BY c.cluster_id, c.cluster_name ORDER BY c.cluster_id;
