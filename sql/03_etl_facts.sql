-- Nạp fact chi tiết trong cửa sổ (from_key, to_key). Tra khóa thay thế ở từng dimension;
-- riêng dim_district chọn đúng phiên bản SCD2 có hiệu lực tại ngày phát sinh.
INSERT INTO fact_transaction
SELECT CAST(t.trans_id AS INTEGER), 19000000+CAST(t.date_raw AS INTEGER), a.account_key, a.owner_client_key,
       g.district_key, c.category_key,
       CAST(ROUND(t.amount*100) AS INTEGER),
       CASE c.direction WHEN 'Tiền vào' THEN CAST(ROUND(t.amount*100) AS INTEGER) ELSE 0 END,
       CASE c.direction WHEN 'Tiền ra' THEN CAST(ROUND(t.amount*100) AS INTEGER) ELSE 0 END,
       CAST(ROUND(t.balance*100) AS INTEGER), NULLIF(t.bank,''), NULLIF(t.counterparty_account,'')
FROM stg_trans t
JOIN dim_account a ON a.account_id=CAST(t.account_id AS INTEGER)
JOIN dim_transaction_category c ON c.tx_type=t.tx_type AND c.operation=t.operation AND c.k_symbol=t.k_symbol
JOIN dim_district g ON g.district_id=a.branch_district_id
 AND 19000000+CAST(t.date_raw AS INTEGER) BETWEEN g.valid_from_key AND g.valid_to_key
WHERE 19000000+CAST(t.date_raw AS INTEGER) BETWEEN (SELECT from_key FROM etl_window) AND (SELECT to_key FROM etl_window);

INSERT INTO fact_loan
SELECT CAST(l.loan_id AS INTEGER), 19000000+CAST(l.date_raw AS INTEGER), a.account_key, a.owner_client_key,
       g.district_key, s.loan_status_key, CAST(ROUND(l.amount*100) AS INTEGER),
       CAST(l.duration AS INTEGER), CAST(ROUND(l.payments*100) AS INTEGER)
FROM stg_loan l
JOIN dim_account a ON a.account_id=CAST(l.account_id AS INTEGER)
JOIN dim_loan_status s ON s.status_code=l.status
JOIN dim_district g ON g.district_id=a.branch_district_id
 AND 19000000+CAST(l.date_raw AS INTEGER) BETWEEN g.valid_from_key AND g.valid_to_key
WHERE 19000000+CAST(l.date_raw AS INTEGER) BETWEEN (SELECT from_key FROM etl_window) AND (SELECT to_key FROM etl_window);

INSERT INTO fact_card_issue
SELECT CAST(k.card_id AS INTEGER), 19000000+CAST(substr(k.issued_raw,1,6) AS INTEGER), b.account_key, b.client_key,
       g.district_key, k.card_type
FROM stg_card k
JOIN bridge_account_client b ON b.disposition_id=CAST(k.disp_id AS INTEGER)
JOIN dim_account a USING(account_key)
JOIN dim_district g ON g.district_id=a.branch_district_id
 AND 19000000+CAST(substr(k.issued_raw,1,6) AS INTEGER) BETWEEN g.valid_from_key AND g.valid_to_key
WHERE 19000000+CAST(substr(k.issued_raw,1,6) AS INTEGER) BETWEEN (SELECT from_key FROM etl_window) AND (SELECT to_key FROM etl_window);

-- Lệnh định kỳ không có ngày: nạp khi tài khoản tương ứng đã vào kho.
INSERT OR IGNORE INTO fact_standing_order
SELECT CAST(o.order_id AS INTEGER), a.account_key, a.owner_client_key, g.district_key,
       CAST(ROUND(o.amount*100) AS INTEGER),
       CASE trim(o.k_symbol) WHEN 'SIPO' THEN 'Chi phí hộ gia đình' WHEN 'UVER' THEN 'Trả nợ vay'
         WHEN 'POJISTNE' THEN 'Bảo hiểm' WHEN 'LEASING' THEN 'Thuê tài chính' ELSE 'Không ghi rõ' END,
       NULLIF(o.bank_to,''), NULLIF(o.account_to,'')
FROM stg_order o
JOIN dim_account a ON a.account_id=CAST(o.account_id AS INTEGER)
JOIN dim_district g ON g.district_id=a.branch_district_id AND g.is_current=1;
