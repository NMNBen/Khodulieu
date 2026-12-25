-- =====================================================================
-- LƯỢC ĐỒ KHO DỮ LIỆU NGÂN HÀNG (PKDD'99 Financial) - mô hình chòm sao sự kiện
-- Lớp: metadata -> staging (stg_) -> dimension/bridge -> fact -> data mart (agg_, mart_)
-- Quy ước: *_key = khóa thay thế; *_id = khóa tự nhiên của nguồn;
--          *_cents = tiền, đơn vị cent CZK, chia 100 khi hiển thị.
-- Chú thích "--" cuối mỗi cột được ETL nạp vào meta_column làm từ điển dữ liệu.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------- LỚP METADATA ----------
CREATE TABLE source_registry (
    file_name TEXT PRIMARY KEY,          -- Tên tệp nguồn
    row_count INTEGER NOT NULL,          -- Số dòng dữ liệu, không tính tiêu đề
    sha256 TEXT NOT NULL,                -- Mã băm để xác định đúng phiên bản tệp
    source_url TEXT NOT NULL             -- Nơi lấy tệp
);
CREATE TABLE etl_batch (
    batch_id INTEGER PRIMARY KEY,        -- Số thứ tự lần nạp
    load_mode TEXT NOT NULL CHECK (load_mode IN ('FULL','INCREMENTAL')), -- Kiểu nạp
    from_date_key INTEGER NOT NULL,      -- Ngày đầu của cửa sổ nạp
    to_date_key INTEGER NOT NULL,        -- Ngày cuối của cửa sổ nạp, là watermark cho lần sau
    started_at TEXT NOT NULL,            -- Thời điểm bắt đầu
    finished_at TEXT,                    -- Thời điểm kết thúc
    seconds REAL,                        -- Thời gian chạy (giây)
    status TEXT NOT NULL                 -- RUNNING hoặc SUCCESS
);
CREATE TABLE etl_step_log (
    batch_id INTEGER NOT NULL REFERENCES etl_batch(batch_id), -- Lần nạp
    step_no INTEGER NOT NULL,            -- Thứ tự bước
    step_name TEXT NOT NULL,             -- Tên bước
    rows_affected INTEGER,               -- Số dòng xử lý
    seconds REAL NOT NULL,               -- Thời gian của bước (giây)
    PRIMARY KEY (batch_id, step_no)
);
CREATE TABLE dq_result (
    batch_id INTEGER NOT NULL REFERENCES etl_batch(batch_id), -- Lần nạp
    rule_id TEXT NOT NULL,               -- Mã quy tắc
    dimension TEXT NOT NULL,             -- Khía cạnh chất lượng
    rule_name TEXT NOT NULL,             -- Nội dung kiểm tra
    severity TEXT NOT NULL CHECK (severity IN ('ERROR','INFO')), -- ERROR: vi phạm thì dừng; INFO: chỉ ghi nhận
    failed_rows INTEGER NOT NULL,        -- Số dòng vi phạm hoặc được ghi nhận
    status TEXT NOT NULL CHECK (status IN ('PASS','NOTE','FAIL')), -- Kết quả
    note TEXT,                           -- Cách xử lý
    PRIMARY KEY (batch_id, rule_id)
);
CREATE TABLE meta_column (
    table_name TEXT NOT NULL,            -- Tên bảng
    column_name TEXT NOT NULL,           -- Tên cột
    data_type TEXT NOT NULL,             -- Kiểu dữ liệu
    description TEXT NOT NULL,           -- Ý nghĩa
    PRIMARY KEY (table_name, column_name)
);

-- ---------- LỚP STAGING: giữ nguyên chuỗi gốc ----------
CREATE TABLE stg_account (account_id TEXT, district_id TEXT, frequency TEXT, date_raw TEXT);
CREATE TABLE stg_card (card_id TEXT, disp_id TEXT, card_type TEXT, issued_raw TEXT);
CREATE TABLE stg_client (client_id TEXT, birth_number TEXT, district_id TEXT);
CREATE TABLE stg_disp (disp_id TEXT, client_id TEXT, account_id TEXT, disposition_type TEXT);
CREATE TABLE stg_district (
    a1 TEXT, a2 TEXT, a3 TEXT, a4 TEXT, a5 TEXT, a6 TEXT, a7 TEXT, a8 TEXT,
    a9 TEXT, a10 TEXT, a11 TEXT, a12 TEXT, a13 TEXT, a14 TEXT, a15 TEXT, a16 TEXT
);
CREATE TABLE stg_loan (
    loan_id TEXT, account_id TEXT, date_raw TEXT, amount TEXT,
    duration TEXT, payments TEXT, status TEXT
);
CREATE TABLE stg_order (
    order_id TEXT, account_id TEXT, bank_to TEXT, account_to TEXT, amount TEXT, k_symbol TEXT
);
CREATE TABLE stg_trans (
    trans_id TEXT, account_id TEXT, date_raw TEXT, tx_type TEXT,
    operation TEXT, amount TEXT, balance TEXT, k_symbol TEXT,
    bank TEXT, counterparty_account TEXT
);

-- ---------- LỚP DIMENSION ----------
-- Phân cấp: năm > nửa năm > quý > tháng > ngày.
CREATE TABLE dim_date (
    date_key INTEGER PRIMARY KEY,        -- Khóa ngày dạng YYYYMMDD
    full_date TEXT NOT NULL UNIQUE,      -- Ngày dạng YYYY-MM-DD
    year INTEGER NOT NULL,               -- Năm
    half_year INTEGER NOT NULL,          -- Nửa năm (1-2)
    quarter INTEGER NOT NULL,            -- Quý (1-4)
    month INTEGER NOT NULL,              -- Tháng (1-12)
    year_month INTEGER NOT NULL,         -- Tháng dạng YYYYMM
    day INTEGER NOT NULL,                -- Ngày trong tháng
    weekday INTEGER NOT NULL,            -- Thứ trong tuần, 1 = thứ Hai ... 7 = Chủ nhật
    weekday_name TEXT NOT NULL,          -- Tên thứ
    is_weekend INTEGER NOT NULL,         -- 1 nếu là thứ Bảy hoặc Chủ nhật
    is_month_end INTEGER NOT NULL        -- 1 nếu là ngày cuối tháng
);
-- Phân cấp: vùng > quận/huyện. SCD Type 2 theo số liệu 1995 và 1996 của nguồn.
CREATE TABLE dim_district (
    district_key INTEGER PRIMARY KEY,    -- Khóa thay thế, mỗi phiên bản một khóa
    district_id INTEGER NOT NULL,        -- Khóa tự nhiên (A1)
    district_name TEXT NOT NULL,         -- Tên quận/huyện (A2)
    region TEXT NOT NULL,                -- Vùng, nguyên văn nguồn (A3)
    region_name TEXT NOT NULL,           -- Vùng, tên hiển thị tiếng Việt
    population INTEGER,                  -- Dân số (A4)
    urban_ratio REAL,                    -- Tỷ lệ dân đô thị, % (A10)
    average_salary_czk INTEGER,          -- Lương bình quân, CZK (A11)
    entrepreneurs_per_1000 INTEGER,      -- Số chủ doanh nghiệp trên 1.000 dân (A14)
    unemployment_rate REAL,              -- Tỷ lệ thất nghiệp, %; SCD2: A12 (1995), A13 (1996)
    crime_count INTEGER,                 -- Số vụ phạm tội; SCD2: A15 (1995), A16 (1996)
    valid_from_key INTEGER NOT NULL,     -- Ngày bắt đầu hiệu lực của phiên bản
    valid_to_key INTEGER NOT NULL,       -- Ngày hết hiệu lực; 99991231 nếu còn hiệu lực
    is_current INTEGER NOT NULL CHECK (is_current IN (0,1)), -- 1 nếu là phiên bản hiện hành
    UNIQUE (district_id, valid_from_key)
);
CREATE TABLE dim_client (
    client_key INTEGER PRIMARY KEY,      -- Khóa thay thế
    client_id INTEGER NOT NULL UNIQUE,   -- Khóa tự nhiên
    birth_date TEXT NOT NULL,            -- Ngày sinh, giải mã từ birth_number
    birth_year INTEGER NOT NULL,         -- Năm sinh
    age_1998 INTEGER NOT NULL,           -- Tuổi tại 31/12/1998
    age_group TEXT NOT NULL,             -- Nhóm tuổi tại 31/12/1998
    gender TEXT NOT NULL CHECK (gender IN ('Nam','Nữ')), -- Giới tính, giải mã từ birth_number
    home_district_id INTEGER NOT NULL    -- Quận/huyện cư trú (khóa tự nhiên)
);
CREATE TABLE dim_account (
    account_key INTEGER PRIMARY KEY,     -- Khóa thay thế
    account_id INTEGER NOT NULL UNIQUE,  -- Khóa tự nhiên
    open_date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày mở tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ sở hữu (OWNER)
    branch_district_id INTEGER NOT NULL, -- Quận/huyện chi nhánh (khóa tự nhiên)
    frequency_code TEXT NOT NULL,        -- Mã chu kỳ sao kê của nguồn
    frequency_name TEXT NOT NULL         -- Chu kỳ sao kê, tiếng Việt
);
-- Quan hệ nhiều-nhiều giữa tài khoản và khách hàng.
CREATE TABLE bridge_account_client (
    disposition_id INTEGER PRIMARY KEY,  -- Khóa tự nhiên (disp_id)
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    client_key INTEGER NOT NULL REFERENCES dim_client(client_key),    -- Khách hàng
    disposition_type TEXT NOT NULL CHECK (disposition_type IN ('OWNER','DISPONENT')) -- Chủ sở hữu hoặc người được ủy quyền
);
-- Phân cấp: chiều tiền > hình thức > mục đích.
CREATE TABLE dim_transaction_category (
    category_key INTEGER PRIMARY KEY,    -- Khóa thay thế
    tx_type TEXT NOT NULL,               -- Mã loại của nguồn
    operation TEXT NOT NULL,             -- Mã hình thức của nguồn
    k_symbol TEXT NOT NULL,              -- Mã mục đích của nguồn
    direction TEXT NOT NULL CHECK (direction IN ('Tiền vào','Tiền ra')), -- Chiều dòng tiền
    operation_name TEXT NOT NULL,        -- Hình thức, tiếng Việt
    purpose_name TEXT NOT NULL,          -- Mục đích, tiếng Việt
    UNIQUE (tx_type, operation, k_symbol)
);
CREATE TABLE dim_loan_status (
    loan_status_key INTEGER PRIMARY KEY, -- Khóa thay thế
    status_code TEXT NOT NULL UNIQUE,    -- Mã trạng thái của nguồn (A-D)
    status_name TEXT NOT NULL,           -- Diễn giải
    contract_state TEXT NOT NULL,        -- Đã kết thúc hoặc Đang trả
    is_bad INTEGER NOT NULL CHECK (is_bad IN (0,1)) -- 1 nếu có nợ quá hạn (B, D)
);

-- ---------- LỚP FACT ----------
-- [Transaction fact] Hạt: một giao dịch nguồn.
CREATE TABLE fact_transaction (
    trans_id INTEGER PRIMARY KEY,        -- Mã giao dịch nguồn (degenerate dimension)
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày giao dịch
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ tài khoản
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh, đúng phiên bản tại ngày giao dịch
    category_key INTEGER NOT NULL REFERENCES dim_transaction_category(category_key), -- Loại giao dịch
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0), -- Giá trị; cộng được
    credit_cents INTEGER NOT NULL CHECK (credit_cents >= 0), -- Tiền vào; cộng được
    debit_cents INTEGER NOT NULL CHECK (debit_cents >= 0),   -- Tiền ra; cộng được
    balance_after_cents INTEGER NOT NULL, -- Số dư sau giao dịch; không cộng được
    counterparty_bank TEXT,              -- Mã ngân hàng đối ứng
    counterparty_account TEXT            -- Tài khoản đối ứng
);
-- [Periodic snapshot] Hạt: một tài khoản trong một tháng, kể cả tháng không có giao dịch.
CREATE TABLE fact_account_month (
    month_end_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày cuối tháng
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ tài khoản
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh
    tx_count INTEGER NOT NULL,           -- Số giao dịch trong tháng; cộng được
    credit_cents INTEGER NOT NULL,       -- Tiền vào trong tháng; cộng được
    debit_cents INTEGER NOT NULL,        -- Tiền ra trong tháng; cộng được
    closing_balance_cents INTEGER NOT NULL, -- Số dư cuối tháng; bán cộng (không cộng theo thời gian)
    PRIMARY KEY (account_key, month_end_key)
) WITHOUT ROWID;
-- [Accumulating snapshot] Hạt: một tài khoản, các mốc vòng đời. NULL = mốc chưa xảy ra.
CREATE TABLE fact_account_journey (
    account_key INTEGER PRIMARY KEY REFERENCES dim_account(account_key), -- Tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ tài khoản
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh khi mở
    open_date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Mốc mở tài khoản
    first_loan_date_key INTEGER REFERENCES dim_date(date_key),    -- Mốc vay lần đầu
    first_card_date_key INTEGER REFERENCES dim_date(date_key),    -- Mốc có thẻ lần đầu
    first_negative_date_key INTEGER REFERENCES dim_date(date_key), -- Mốc số dư âm lần đầu
    last_tx_date_key INTEGER REFERENCES dim_date(date_key),       -- Giao dịch gần nhất
    days_to_loan INTEGER,                -- Số ngày từ khi mở đến khi vay
    days_to_card INTEGER                 -- Số ngày từ khi mở đến khi có thẻ
);
-- [Transaction fact] Hạt: một hợp đồng vay.
CREATE TABLE fact_loan (
    loan_id INTEGER PRIMARY KEY,         -- Mã khoản vay nguồn (degenerate dimension)
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày cấp vay
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ tài khoản
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh khi vay
    loan_status_key INTEGER NOT NULL REFERENCES dim_loan_status(loan_status_key), -- Trạng thái
    principal_cents INTEGER NOT NULL CHECK (principal_cents > 0), -- Tiền gốc; cộng được
    duration_months INTEGER NOT NULL CHECK (duration_months > 0), -- Kỳ hạn (tháng)
    monthly_payment_cents INTEGER NOT NULL CHECK (monthly_payment_cents > 0) -- Trả hằng tháng
);
-- [Factless về thời gian] Hạt: một lệnh thanh toán định kỳ; nguồn không có ngày.
CREATE TABLE fact_standing_order (
    order_id INTEGER PRIMARY KEY,        -- Mã lệnh nguồn (degenerate dimension)
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    owner_client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ tài khoản
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh hiện hành
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0), -- Giá trị mỗi kỳ; cộng được
    purpose_name TEXT NOT NULL,          -- Mục đích, tiếng Việt
    destination_bank TEXT,               -- Ngân hàng nhận
    destination_account TEXT             -- Tài khoản nhận
);
-- [Factless fact] Hạt: một thẻ được phát hành.
CREATE TABLE fact_card_issue (
    card_id INTEGER PRIMARY KEY,         -- Mã thẻ nguồn (degenerate dimension)
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày phát hành
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Khách hàng được cấp thẻ
    branch_district_key INTEGER NOT NULL REFERENCES dim_district(district_key), -- Địa bàn chi nhánh khi phát hành
    card_type TEXT NOT NULL              -- Hạng thẻ: classic, junior, gold
);

-- ---------- LỚP DATA MART ----------
-- Bảng tổng hợp phục vụ OLAP: tháng x quận/huyện x loại giao dịch.
CREATE TABLE agg_month_district_category (
    year_month INTEGER NOT NULL,         -- Tháng dạng YYYYMM
    district_id INTEGER NOT NULL,        -- Quận/huyện chi nhánh
    category_key INTEGER NOT NULL REFERENCES dim_transaction_category(category_key), -- Loại giao dịch
    tx_count INTEGER NOT NULL,           -- Số giao dịch
    amount_cents INTEGER NOT NULL,       -- Tổng giá trị
    PRIMARY KEY (year_month, district_id, category_key)
) WITHOUT ROWID;
-- Data mart khách hàng: mỗi tài khoản và chủ sở hữu một dòng.
CREATE TABLE mart_customer_360 (
    account_key INTEGER PRIMARY KEY REFERENCES dim_account(account_key), -- Tài khoản
    client_key INTEGER NOT NULL REFERENCES dim_client(client_key), -- Chủ sở hữu
    gender TEXT NOT NULL,                -- Giới tính
    age_group TEXT NOT NULL,             -- Nhóm tuổi
    region_name TEXT NOT NULL,           -- Vùng chi nhánh
    open_year INTEGER NOT NULL,          -- Năm mở tài khoản
    active_months INTEGER NOT NULL,      -- Số tháng từ khi mở
    tx_count INTEGER NOT NULL,           -- Tổng số giao dịch
    avg_monthly_credit_cents INTEGER NOT NULL, -- Tiền vào bình quân tháng
    avg_balance_cents INTEGER NOT NULL,  -- Số dư cuối tháng bình quân
    closing_balance_cents INTEGER NOT NULL, -- Số dư cuối kỳ
    ever_negative INTEGER NOT NULL,      -- 1 nếu từng có số dư âm
    has_card INTEGER NOT NULL,           -- 1 nếu tài khoản có thẻ
    has_loan INTEGER NOT NULL,           -- 1 nếu tài khoản có khoản vay
    has_order INTEGER NOT NULL,          -- 1 nếu tài khoản có lệnh định kỳ
    value_segment TEXT NOT NULL          -- Phân khúc theo tứ phân vị số dư bình quân
);

-- ---------- LỚP HỌC MÁY ----------
-- Đặc trưng dự báo nợ xấu, do ETL dựng. Hạt: một khoản vay.
-- Chỉ dùng dữ liệu phát sinh TRƯỚC ngày vay để mô hình không "nhìn thấy tương lai".
CREATE TABLE mart_loan_features (
    loan_id INTEGER PRIMARY KEY REFERENCES fact_loan(loan_id), -- Khoản vay
    account_key INTEGER NOT NULL REFERENCES dim_account(account_key), -- Tài khoản
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key), -- Ngày vay, cũng là mốc chốt đặc trưng
    principal_cents INTEGER NOT NULL,    -- Tiền gốc
    duration_months INTEGER NOT NULL,    -- Kỳ hạn (tháng)
    monthly_payment_cents INTEGER NOT NULL, -- Tiền trả hằng tháng
    account_age_days INTEGER NOT NULL,   -- Số ngày từ khi mở tài khoản đến ngày vay
    owner_age INTEGER NOT NULL,          -- Tuổi chủ tài khoản trong năm vay
    tx_per_month REAL NOT NULL,          -- Số giao dịch bình quân tháng trước ngày vay
    avg_monthly_credit_cents INTEGER NOT NULL, -- Tiền vào bình quân tháng trước ngày vay
    avg_monthly_debit_cents INTEGER NOT NULL, -- Tiền ra bình quân tháng trước ngày vay
    balance_cents INTEGER NOT NULL,      -- Số dư ngay trước ngày vay, bằng lũy kế tiền vào trừ tiền ra
    min_balance_cents INTEGER NOT NULL,  -- Số dư thấp nhất trước ngày vay
    avg_balance_cents INTEGER NOT NULL,  -- Số dư cuối tháng bình quân trước ngày vay
    negative_tx_count INTEGER NOT NULL,  -- Số giao dịch để lại số dư âm trước ngày vay
    payment_to_income REAL NOT NULL,     -- Tiền trả hằng tháng chia cho tiền vào bình quân tháng
    has_card INTEGER NOT NULL,           -- 1 nếu đã có thẻ trước ngày vay
    unemployment_rate REAL,              -- Tỷ lệ thất nghiệp của địa bàn, đúng phiên bản SCD2 tại ngày vay
    average_salary_czk INTEGER,          -- Lương bình quân của địa bàn
    is_bad INTEGER NOT NULL CHECK (is_bad IN (0,1)) -- Nhãn cần dự báo: 1 nếu trạng thái B hoặc D
);
-- Năm bảng dưới đây do ml/train.py ghi; ETL chỉ tạo bảng trống.
CREATE TABLE ml_model_metric (
    model_name TEXT NOT NULL,            -- Mô hình
    evaluation TEXT NOT NULL,            -- Cách đánh giá: Kiểm định chéo hoặc Theo thời gian
    roc_auc REAL NOT NULL,               -- ROC-AUC, bình quân các lần chia nếu là kiểm định chéo
    roc_auc_std REAL,                    -- Độ lệch chuẩn của ROC-AUC giữa các lần chia
    pr_auc REAL NOT NULL,                -- PR-AUC (average precision)
    pr_auc_std REAL,                     -- Độ lệch chuẩn của PR-AUC giữa các lần chia
    is_selected INTEGER NOT NULL,        -- 1 nếu là mô hình được chọn để chấm điểm
    PRIMARY KEY (model_name, evaluation)
);
CREATE TABLE ml_feature_importance (
    feature_name TEXT PRIMARY KEY,       -- Tên cột đặc trưng trong mart_loan_features
    feature_label TEXT NOT NULL,         -- Tên hiển thị tiếng Việt
    importance REAL NOT NULL,            -- Mức giảm PR-AUC khi xáo trộn đặc trưng trên tập kiểm tra
    importance_std REAL NOT NULL         -- Độ lệch chuẩn giữa các lần chia
);
CREATE TABLE ml_loan_score (
    loan_id INTEGER PRIMARY KEY REFERENCES fact_loan(loan_id), -- Khoản vay
    risk_score REAL NOT NULL,            -- Điểm rủi ro 0-1, do các mô hình chưa từng thấy khoản vay này chấm; dùng để xếp hạng, không phải xác suất
    risk_rank INTEGER NOT NULL UNIQUE,   -- Thứ hạng, 1 là rủi ro nhất
    risk_band TEXT NOT NULL CHECK (risk_band IN ('Cao','Trung bình','Thấp')) -- Cao: 20% đầu; Trung bình: 30% tiếp theo; Thấp: còn lại
);
CREATE TABLE ml_cluster_choice (
    cluster_count INTEGER PRIMARY KEY,   -- Số cụm thử nghiệm
    silhouette REAL NOT NULL,            -- Hệ số silhouette, càng cao các cụm càng tách biệt
    stability REAL NOT NULL,             -- Độ ổn định: ARI bình quân khi học lại trên 80% dữ liệu
    is_selected INTEGER NOT NULL         -- 1 nếu là số cụm được chọn
);
CREATE TABLE ml_customer_segment (
    account_key INTEGER PRIMARY KEY REFERENCES dim_account(account_key), -- Tài khoản
    cluster_id INTEGER NOT NULL,         -- Số thứ tự cụm
    cluster_name TEXT NOT NULL,          -- Tên cụm
    tx_per_month REAL NOT NULL,          -- Số giao dịch bình quân tháng
    cash_share REAL NOT NULL             -- Tỷ trọng tiền mặt và rút thẻ trong tổng tiền ra
);
