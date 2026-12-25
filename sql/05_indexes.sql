-- Tạo sau khi nạp khối lớn để không phải cập nhật chỉ mục theo từng dòng.
-- Chỉ đánh chỉ mục cột có độ chọn lọc cao (tài khoản). Đã đo: chỉ mục trên ngày, địa bàn, loại
-- giao dịch khiến SQLite đọc ngẫu nhiên hơn một triệu dòng, chậm hơn quét tuần tự, nên không tạo.
CREATE INDEX IF NOT EXISTS ix_ftx_account_date ON fact_transaction(account_key, date_key);
CREATE INDEX IF NOT EXISTS ix_loan_account ON fact_loan(account_key);
CREATE INDEX IF NOT EXISTS ix_card_account ON fact_card_issue(account_key);
CREATE INDEX IF NOT EXISTS ix_order_account ON fact_standing_order(account_key);
CREATE INDEX IF NOT EXISTS ix_bridge_account ON bridge_account_client(account_key);
