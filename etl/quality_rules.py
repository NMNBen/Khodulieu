"""Quy tắc chất lượng dữ liệu, chạy sau mỗi lần nạp và ghi vào bảng dq_result.

Mỗi quy tắc: (mã, khía cạnh, nội dung, mức độ, câu SQL đếm số dòng vi phạm, cách xử lý).
ERROR: có vi phạm thì hủy lần nạp. INFO: hiện tượng của nguồn, giữ nguyên và ghi nhận.
"""

WINDOW_KEY = "19000000+CAST({col} AS INTEGER) <= (SELECT to_key FROM etl_window)"

RULES = [
    # Đầy đủ: không mất dòng khi nối bảng
    ("C1", "Đầy đủ", "Mọi giao dịch trong staging đều có trong fact_transaction", "ERROR",
     f"SELECT ABS((SELECT COUNT(*) FROM stg_trans WHERE {WINDOW_KEY.format(col='date_raw')})-(SELECT COUNT(*) FROM fact_transaction))",
     "Đối chiếu số dòng nguồn và đích"),
    ("C2", "Đầy đủ", "Mọi khoản vay đều có trong fact_loan", "ERROR",
     f"SELECT ABS((SELECT COUNT(*) FROM stg_loan WHERE {WINDOW_KEY.format(col='date_raw')})-(SELECT COUNT(*) FROM fact_loan))",
     "Đối chiếu số dòng nguồn và đích"),
    ("C3", "Đầy đủ", "Mọi thẻ đều có trong fact_card_issue", "ERROR",
     f"SELECT ABS((SELECT COUNT(*) FROM stg_card WHERE {WINDOW_KEY.format(col='substr(issued_raw,1,6)')})-(SELECT COUNT(*) FROM fact_card_issue))",
     "Đối chiếu số dòng nguồn và đích"),
    ("C4", "Đầy đủ", "Mọi tài khoản đã mở đều có trong dim_account", "ERROR",
     f"SELECT ABS((SELECT COUNT(*) FROM stg_account WHERE {WINDOW_KEY.format(col='date_raw')})-(SELECT COUNT(*) FROM dim_account))",
     "Đối chiếu số dòng nguồn và đích"),
    ("C5", "Đầy đủ", "Lịch dim_date liên tục, không thiếu ngày", "ERROR",
     "SELECT ABS(2191-(SELECT COUNT(*) FROM dim_date))", "6 năm 1993–1998 có 2.191 ngày"),
    # Duy nhất
    ("U1", "Duy nhất", "Mỗi tài khoản có đúng một chủ sở hữu", "ERROR",
     "SELECT COUNT(*) FROM (SELECT account_key FROM bridge_account_client GROUP BY 1 HAVING SUM(disposition_type='OWNER')<>1)",
     "Bảo đảm phép nối chủ sở hữu không nhân bản fact"),
    ("U2", "Duy nhất", "Mỗi quận/huyện có đúng một phiên bản hiện hành", "ERROR",
     "SELECT COUNT(*) FROM (SELECT district_id FROM dim_district GROUP BY 1 HAVING SUM(is_current)<>1)", "Ràng buộc SCD Type 2"),
    # Hợp lệ
    ("V1", "Hợp lệ", "Ngày sinh giải mã được thành ngày có thật", "ERROR",
     "SELECT COUNT(*) FROM dim_client WHERE date(birth_date,'+0 day') IS NOT birth_date", "Giải mã tháng + 50 cho nữ"),
    ("V2", "Hợp lệ", "Mọi mã giao dịch, chu kỳ, vùng đều có nhãn tiếng Việt", "ERROR",
     "SELECT (SELECT COUNT(*) FROM dim_transaction_category WHERE operation_name IS NULL OR purpose_name IS NULL)"
     "+(SELECT COUNT(*) FROM dim_account WHERE frequency_name IS NULL)+(SELECT COUNT(*) FROM dim_district WHERE region_name IS NULL)",
     "Phát hiện mã mới chưa được ánh xạ"),
    # Toàn vẹn tham chiếu
    ("R1", "Toàn vẹn", "Không có khóa ngoại mồ côi", "ERROR",
     "SELECT COUNT(*) FROM pragma_foreign_key_check", "PRAGMA foreign_key_check trên toàn kho"),
    ("R2", "Toàn vẹn", "Fact trỏ đúng phiên bản SCD2 theo ngày giao dịch", "ERROR",
     "SELECT COUNT(*) FROM fact_transaction f JOIN dim_district g ON g.district_key=f.branch_district_key "
     "WHERE f.date_key NOT BETWEEN g.valid_from_key AND g.valid_to_key", "Đối chiếu ngày với khoảng hiệu lực"),
    # Nhất quán
    ("N1", "Nhất quán", "Tiền vào + tiền ra = giá trị ở từng giao dịch", "ERROR",
     "SELECT COUNT(*) FROM fact_transaction WHERE credit_cents+debit_cents<>amount_cents", "Phát hiện phân loại sai chiều tiền"),
    ("N2", "Nhất quán", "Tổng của snapshot tháng khớp tổng của fact chi tiết", "ERROR",
     "SELECT ABS((SELECT SUM(credit_cents-debit_cents) FROM fact_account_month)-(SELECT SUM(credit_cents-debit_cents) FROM fact_transaction))"
     "+ABS((SELECT SUM(tx_count) FROM fact_account_month)-(SELECT COUNT(*) FROM fact_transaction))", "Đối chiếu chéo hai fact"),
    ("N3", "Nhất quán", "Tổng của bảng tổng hợp khớp tổng của fact chi tiết", "ERROR",
     "SELECT ABS((SELECT SUM(amount_cents) FROM agg_month_district_category)-(SELECT SUM(amount_cents) FROM fact_transaction))"
     "+ABS((SELECT SUM(tx_count) FROM agg_month_district_category)-(SELECT COUNT(*) FROM fact_transaction))", "Đối chiếu bảng tổng hợp"),
    ("N4", "Nhất quán", "Số dư cuối tháng lệch lũy kế dòng tiền không quá 5 CZK", "ERROR",
     "SELECT COUNT(*) FROM (SELECT closing_balance_cents-SUM(credit_cents-debit_cents) OVER "
     "(PARTITION BY account_key ORDER BY month_end_key) d FROM fact_account_month) WHERE ABS(d)>500",
     "Sai lệch nhỏ do nguồn làm tròn tiền lãi"),
    ("N5", "Nhất quán", "Tiền gốc vay = trả hằng tháng × kỳ hạn", "ERROR",
     "SELECT COUNT(*) FROM fact_loan WHERE ABS(principal_cents-monthly_payment_cents*duration_months)>duration_months*100",
     "Cho phép làm tròn 1 CZK mỗi kỳ"),
    ("N6", "Nhất quán", "Không có giao dịch, khoản vay, thẻ trước ngày mở tài khoản", "ERROR",
     "SELECT (SELECT COUNT(*) FROM fact_transaction f JOIN dim_account a USING(account_key) WHERE f.date_key<a.open_date_key)"
     "+(SELECT COUNT(*) FROM fact_loan f JOIN dim_account a USING(account_key) WHERE f.date_key<a.open_date_key)"
     "+(SELECT COUNT(*) FROM fact_card_issue f JOIN dim_account a USING(account_key) WHERE f.date_key<a.open_date_key)",
     "Kiểm tra trình tự thời gian"),
    # Ghi nhận hiện tượng của nguồn
    ("I1", "Ghi nhận", "Giao dịch có số dư âm", "INFO",
     "SELECT COUNT(*) FROM fact_transaction WHERE balance_after_cents<0", "Giữ nguyên; là tín hiệu rủi ro tín dụng"),
    ("I2", "Ghi nhận", "Giao dịch có giá trị bằng 0", "INFO",
     "SELECT COUNT(*) FROM fact_transaction WHERE amount_cents=0", "Giữ nguyên để không lệch số dòng"),
    ("I3", "Ghi nhận", "Giao dịch không có ngân hàng đối ứng", "INFO",
     "SELECT COUNT(*) FROM fact_transaction WHERE counterparty_bank IS NULL", "Bình thường với tiền mặt, phí, lãi; lưu NULL"),
    ("I4", "Ghi nhận", "Quận/huyện thiếu số liệu 1995 (nguồn ghi '?')", "INFO",
     "SELECT COUNT(*) FROM dim_district WHERE unemployment_rate IS NULL OR crime_count IS NULL", "Lưu NULL, không thay bằng 0"),
    ("I5", "Ghi nhận", "Giao dịch mang mã loại VYBER ở cột type", "INFO",
     "SELECT COUNT(*) FROM fact_transaction JOIN dim_transaction_category USING(category_key) WHERE tx_type='VYBER'",
     "Nguồn dùng lẫn VYBER với VYDAJ; đều tính là tiền ra"),
]
