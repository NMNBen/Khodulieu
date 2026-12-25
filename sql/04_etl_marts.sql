-- Dựng lại các bảng dẫn xuất từ fact chi tiết sau mỗi lần nạp.
-- Kết quả học máy cũ không còn khớp với dữ liệu mới nên cũng bị xóa; chạy lại ml/train.py để tạo.
DELETE FROM ml_model_metric; DELETE FROM ml_feature_importance; DELETE FROM ml_loan_score;
DELETE FROM ml_cluster_choice; DELETE FROM ml_customer_segment; DELETE FROM mart_loan_features;
DELETE FROM mart_customer_360; DELETE FROM agg_month_district_category;
DELETE FROM fact_account_journey; DELETE FROM fact_account_month;

-- Periodic snapshot. trans_id không theo thứ tự thời gian trong ngày, nên số dư cuối ngày
-- là số dư (trong các giao dịch của ngày đó) gần nhất với lũy kế tiền vào - tiền ra.
CREATE TEMP TABLE t_day AS
SELECT account_key, date_key, date_key/100 AS ym, n, cr, dr,
       SUM(cr-dr) OVER w AS cum
FROM (SELECT account_key, date_key, COUNT(*) n, SUM(credit_cents) cr, SUM(debit_cents) dr
      FROM fact_transaction GROUP BY account_key, date_key)
WINDOW w AS (PARTITION BY account_key ORDER BY date_key);

CREATE TEMP TABLE t_month AS
SELECT account_key, ym, SUM(n) n, SUM(cr) cr, SUM(dr) dr, MAX(date_key) last_day
FROM t_day GROUP BY account_key, ym;

CREATE TEMP TABLE t_close AS
SELECT account_key, ym, balance_after_cents AS closing FROM (
  SELECT m.account_key, m.ym, f.balance_after_cents,
         ROW_NUMBER() OVER (PARTITION BY m.account_key, m.ym
                            ORDER BY ABS(f.balance_after_cents-d.cum), f.trans_id DESC) rn
  FROM t_month m
  JOIN t_day d ON d.account_key=m.account_key AND d.date_key=m.last_day
  JOIN fact_transaction f ON f.account_key=m.account_key AND f.date_key=m.last_day)
WHERE rn=1;
CREATE UNIQUE INDEX temp.ix_month ON t_month(account_key, ym);
CREATE UNIQUE INDEX temp.ix_close ON t_close(account_key, ym);

INSERT INTO fact_account_month
WITH grid AS (
  SELECT a.account_key, a.owner_client_key, a.branch_district_id, dd.date_key month_end_key, dd.year_month ym
  FROM dim_account a JOIN dim_date dd ON dd.is_month_end=1 AND dd.date_key>=a.open_date_key
  WHERE dd.year_month <= (SELECT to_key/100 FROM etl_window)
), filled AS (
  SELECT g.*, m.n, m.cr, m.dr, c.closing,
         COUNT(c.closing) OVER (PARTITION BY g.account_key ORDER BY g.ym) grp
  FROM grid g
  LEFT JOIN t_month m ON m.account_key=g.account_key AND m.ym=g.ym
  LEFT JOIN t_close c ON c.account_key=g.account_key AND c.ym=g.ym
)
SELECT f.month_end_key, f.account_key, f.owner_client_key, d.district_key,
       COALESCE(f.n,0), COALESCE(f.cr,0), COALESCE(f.dr,0),
       COALESCE(MAX(f.closing) OVER (PARTITION BY f.account_key, f.grp), 0)
FROM filled f
JOIN dim_district d ON d.district_id=f.branch_district_id
 AND f.month_end_key BETWEEN d.valid_from_key AND d.valid_to_key;
DROP TABLE t_day; DROP TABLE t_month; DROP TABLE t_close;

-- Accumulating snapshot: vòng đời tài khoản.
INSERT INTO fact_account_journey
SELECT a.account_key, a.owner_client_key, g.district_key, a.open_date_key,
       l.k, c.k, t.neg, t.last_tx,
       CAST(julianday(dl.full_date)-julianday(o.full_date) AS INTEGER),
       CAST(julianday(dc.full_date)-julianday(o.full_date) AS INTEGER)
FROM dim_account a
JOIN dim_date o ON o.date_key=a.open_date_key
JOIN dim_district g ON g.district_id=a.branch_district_id AND a.open_date_key BETWEEN g.valid_from_key AND g.valid_to_key
LEFT JOIN (SELECT account_key, MIN(date_key) k FROM fact_loan GROUP BY 1) l USING(account_key)
LEFT JOIN (SELECT account_key, MIN(date_key) k FROM fact_card_issue GROUP BY 1) c USING(account_key)
LEFT JOIN (SELECT account_key, MIN(CASE WHEN balance_after_cents<0 THEN date_key END) neg, MAX(date_key) last_tx
           FROM fact_transaction GROUP BY 1) t USING(account_key)
LEFT JOIN dim_date dl ON dl.date_key=l.k
LEFT JOIN dim_date dc ON dc.date_key=c.k;

INSERT INTO agg_month_district_category
SELECT f.date_key/100, g.district_id, f.category_key, COUNT(*), SUM(f.amount_cents)
FROM fact_transaction f JOIN dim_district g ON g.district_key=f.branch_district_key
GROUP BY 1,2,3;

INSERT INTO mart_customer_360
WITH s AS (
  SELECT account_key, COUNT(*) months, SUM(tx_count) n, SUM(credit_cents)/COUNT(*) avg_cr,
         SUM(closing_balance_cents)/COUNT(*) avg_bal
  FROM fact_account_month GROUP BY 1
), z AS (
  SELECT account_key, closing_balance_cents closing FROM fact_account_month
  WHERE month_end_key=(SELECT MAX(month_end_key) FROM fact_account_month)
), q AS (SELECT account_key, NTILE(4) OVER (ORDER BY avg_bal, account_key) t FROM s)
SELECT a.account_key, a.owner_client_key, c.gender, c.age_group, g.region_name, a.open_date_key/10000,
       s.months, s.n, s.avg_cr, s.avg_bal, z.closing, j.first_negative_date_key IS NOT NULL,
       j.first_card_date_key IS NOT NULL, j.first_loan_date_key IS NOT NULL,
       EXISTS(SELECT 1 FROM fact_standing_order o WHERE o.account_key=a.account_key),
       CASE q.t WHEN 4 THEN 'Cao' WHEN 3 THEN 'Khá' WHEN 2 THEN 'Trung bình' ELSE 'Thấp' END
FROM dim_account a
JOIN dim_client c ON c.client_key=a.owner_client_key
JOIN dim_district g ON g.district_id=a.branch_district_id AND g.is_current=1
JOIN fact_account_journey j USING(account_key)
JOIN s USING(account_key) JOIN z USING(account_key) JOIN q USING(account_key);

-- Đặc trưng dự báo nợ xấu tại thời điểm vay (point-in-time): mọi phép nối đều có điều kiện
-- "trước ngày vay". Không dùng quyền DISPONENT và lệnh định kỳ vì nguồn không ghi ngày phát sinh.
INSERT INTO mart_loan_features
WITH tx AS (
  SELECT l.loan_id, COUNT(*) n, SUM(f.credit_cents) cr, SUM(f.debit_cents) dr,
         MIN(f.balance_after_cents) low, SUM(f.balance_after_cents<0) neg
  FROM fact_loan l JOIN fact_transaction f ON f.account_key=l.account_key AND f.date_key<l.date_key
  GROUP BY l.loan_id
), bal AS (
  SELECT l.loan_id, SUM(m.closing_balance_cents)/COUNT(*) avg_bal
  FROM fact_loan l JOIN fact_account_month m ON m.account_key=l.account_key AND m.month_end_key<l.date_key
  GROUP BY l.loan_id
), base AS (
  SELECT l.*, julianday(dl.full_date)-julianday(o.full_date) days, l.date_key/10000-c.birth_year age
  FROM fact_loan l JOIN dim_date dl USING(date_key) JOIN dim_account a USING(account_key)
  JOIN dim_date o ON o.date_key=a.open_date_key JOIN dim_client c ON c.client_key=l.owner_client_key
)
SELECT b.loan_id, b.account_key, b.date_key, b.principal_cents, b.duration_months, b.monthly_payment_cents,
       CAST(b.days AS INTEGER), b.age, ROUND(tx.n*30.4375/b.days,4),
       CAST(ROUND(tx.cr*30.4375/b.days) AS INTEGER), CAST(ROUND(tx.dr*30.4375/b.days) AS INTEGER),
       tx.cr-tx.dr, tx.low, bal.avg_bal, tx.neg,
       ROUND(b.monthly_payment_cents/(tx.cr*30.4375/b.days),4),
       EXISTS(SELECT 1 FROM fact_card_issue k WHERE k.account_key=b.account_key AND k.date_key<b.date_key),
       g.unemployment_rate, g.average_salary_czk, s.is_bad
FROM base b JOIN tx USING(loan_id) JOIN bal USING(loan_id)
JOIN dim_district g ON g.district_key=b.branch_district_key
JOIN dim_loan_status s USING(loan_status_key);
