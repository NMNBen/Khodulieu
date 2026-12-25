-- Chạy sau khi nạp dữ liệu. WITH CHECK buộc SQL Server kiểm tra mọi dòng đã nạp.

ALTER TABLE fact_transaction ADD CONSTRAINT pk_fact_transaction PRIMARY KEY NONCLUSTERED (trans_id);
GO

-- Khóa ngoại
ALTER TABLE etl_step_log WITH CHECK ADD CONSTRAINT fk_etl_step_log_batch_id FOREIGN KEY (batch_id) REFERENCES etl_batch(batch_id);
ALTER TABLE dq_result WITH CHECK ADD CONSTRAINT fk_dq_result_batch_id FOREIGN KEY (batch_id) REFERENCES etl_batch(batch_id);
ALTER TABLE dim_account WITH CHECK ADD CONSTRAINT fk_dim_account_open_date_key FOREIGN KEY (open_date_key) REFERENCES dim_date(date_key);
ALTER TABLE dim_account WITH CHECK ADD CONSTRAINT fk_dim_account_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE bridge_account_client WITH CHECK ADD CONSTRAINT fk_bridge_account_client_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE bridge_account_client WITH CHECK ADD CONSTRAINT fk_bridge_account_client_client_key FOREIGN KEY (client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_transaction WITH CHECK ADD CONSTRAINT fk_fact_transaction_date_key FOREIGN KEY (date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_transaction WITH CHECK ADD CONSTRAINT fk_fact_transaction_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_transaction WITH CHECK ADD CONSTRAINT fk_fact_transaction_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_transaction WITH CHECK ADD CONSTRAINT fk_fact_transaction_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE fact_transaction WITH CHECK ADD CONSTRAINT fk_fact_transaction_category_key FOREIGN KEY (category_key) REFERENCES dim_transaction_category(category_key);
ALTER TABLE fact_account_month WITH CHECK ADD CONSTRAINT fk_fact_account_month_month_end_key FOREIGN KEY (month_end_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_account_month WITH CHECK ADD CONSTRAINT fk_fact_account_month_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_account_month WITH CHECK ADD CONSTRAINT fk_fact_account_month_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_account_month WITH CHECK ADD CONSTRAINT fk_fact_account_month_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_open_date_key FOREIGN KEY (open_date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_first_loan_date_key FOREIGN KEY (first_loan_date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_first_card_date_key FOREIGN KEY (first_card_date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_first_negative_date_key FOREIGN KEY (first_negative_date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_account_journey WITH CHECK ADD CONSTRAINT fk_fact_account_journey_last_tx_date_key FOREIGN KEY (last_tx_date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_loan WITH CHECK ADD CONSTRAINT fk_fact_loan_date_key FOREIGN KEY (date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_loan WITH CHECK ADD CONSTRAINT fk_fact_loan_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_loan WITH CHECK ADD CONSTRAINT fk_fact_loan_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_loan WITH CHECK ADD CONSTRAINT fk_fact_loan_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE fact_loan WITH CHECK ADD CONSTRAINT fk_fact_loan_loan_status_key FOREIGN KEY (loan_status_key) REFERENCES dim_loan_status(loan_status_key);
ALTER TABLE fact_standing_order WITH CHECK ADD CONSTRAINT fk_fact_standing_order_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_standing_order WITH CHECK ADD CONSTRAINT fk_fact_standing_order_owner_client_key FOREIGN KEY (owner_client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_standing_order WITH CHECK ADD CONSTRAINT fk_fact_standing_order_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE fact_card_issue WITH CHECK ADD CONSTRAINT fk_fact_card_issue_date_key FOREIGN KEY (date_key) REFERENCES dim_date(date_key);
ALTER TABLE fact_card_issue WITH CHECK ADD CONSTRAINT fk_fact_card_issue_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE fact_card_issue WITH CHECK ADD CONSTRAINT fk_fact_card_issue_client_key FOREIGN KEY (client_key) REFERENCES dim_client(client_key);
ALTER TABLE fact_card_issue WITH CHECK ADD CONSTRAINT fk_fact_card_issue_branch_district_key FOREIGN KEY (branch_district_key) REFERENCES dim_district(district_key);
ALTER TABLE agg_month_district_category WITH CHECK ADD CONSTRAINT fk_agg_month_district_category_category_key FOREIGN KEY (category_key) REFERENCES dim_transaction_category(category_key);
ALTER TABLE mart_customer_360 WITH CHECK ADD CONSTRAINT fk_mart_customer_360_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE mart_customer_360 WITH CHECK ADD CONSTRAINT fk_mart_customer_360_client_key FOREIGN KEY (client_key) REFERENCES dim_client(client_key);
ALTER TABLE mart_loan_features WITH CHECK ADD CONSTRAINT fk_mart_loan_features_loan_id FOREIGN KEY (loan_id) REFERENCES fact_loan(loan_id);
ALTER TABLE mart_loan_features WITH CHECK ADD CONSTRAINT fk_mart_loan_features_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
ALTER TABLE mart_loan_features WITH CHECK ADD CONSTRAINT fk_mart_loan_features_date_key FOREIGN KEY (date_key) REFERENCES dim_date(date_key);
ALTER TABLE ml_loan_score WITH CHECK ADD CONSTRAINT fk_ml_loan_score_loan_id FOREIGN KEY (loan_id) REFERENCES fact_loan(loan_id);
ALTER TABLE ml_customer_segment WITH CHECK ADD CONSTRAINT fk_ml_customer_segment_account_key FOREIGN KEY (account_key) REFERENCES dim_account(account_key);
GO

-- Chỉ mục hỗ trợ tra cứu theo tài khoản và theo tháng
CREATE INDEX ix_ftx_account_date ON fact_transaction(account_key, date_key);
CREATE INDEX ix_fam_month ON fact_account_month(month_end_key) INCLUDE (closing_balance_cents);
CREATE INDEX ix_loan_account ON fact_loan(account_key);
CREATE INDEX ix_card_account ON fact_card_issue(account_key);
CREATE INDEX ix_order_account ON fact_standing_order(account_key);
CREATE INDEX ix_bridge_account ON bridge_account_client(account_key);
GO

-- meta_column ghi kiểu dữ liệu của SQL Server, và mô tả cột hiện trong SSMS (Extended Properties)
UPDATE m SET data_type = UPPER(c.DATA_TYPE) + CASE WHEN c.CHARACTER_MAXIMUM_LENGTH IS NOT NULL THEN CONCAT('(', c.CHARACTER_MAXIMUM_LENGTH, ')') ELSE '' END
FROM meta_column m JOIN INFORMATION_SCHEMA.COLUMNS c ON c.TABLE_NAME = m.table_name AND c.COLUMN_NAME = m.column_name;
DECLARE @t SYSNAME, @c SYSNAME, @d NVARCHAR(300);
DECLARE cur CURSOR LOCAL FAST_FORWARD FOR SELECT table_name, column_name, description FROM meta_column;
OPEN cur; FETCH NEXT FROM cur INTO @t, @c, @d;
WHILE @@FETCH_STATUS = 0
BEGIN
    EXEC sp_addextendedproperty N'MS_Description', @d, N'SCHEMA', N'dbo', N'TABLE', @t, N'COLUMN', @c;
    FETCH NEXT FROM cur INTO @t, @c, @d;
END
CLOSE cur; DEALLOCATE cur;
GO
