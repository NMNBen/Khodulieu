-- =====================================================================
-- LƯỢC ĐỒ KHO DỮ LIỆU NGÂN HÀNG (PKDD'99 Financial) - mô hình chòm sao sự kiện
-- BẢN SQL SERVER 2019 TRỞ LÊN. Khóa ngoại và chỉ mục nằm ở 02_constraints.sql, tạo sau khi nạp.
-- Lớp: metadata -> staging (stg_) -> dimension/bridge -> fact -> data mart (agg_, mart_)
-- Quy ước: *_key = khóa thay thế; *_id = khóa tự nhiên của nguồn;
--          *_cents = tiền, đơn vị cent CZK, chia 100 khi hiển thị.
-- Mô tả cột xem trong bảng meta_column hoặc thuộc tính Description của cột trong SSMS.
-- =====================================================================

-- ---------- LỚP METADATA ----------
CREATE TABLE source_registry (
    file_name VARCHAR(100) PRIMARY KEY,          -- Tên tệp nguồn
    row_count INT NOT NULL,          -- Số dòng dữ liệu, không tính tiêu đề
    sha256 CHAR(64) NOT NULL,                -- Mã băm để xác định đúng phiên bản tệp
    source_url VARCHAR(200) NOT NULL             -- Nơi lấy tệp
);
CREATE TABLE etl_batch (
    batch_id INT PRIMARY KEY,        -- Số thứ tự lần nạp
    load_mode VARCHAR(20) NOT NULL CHECK (load_mode IN ('FULL','INCREMENTAL')), -- Kiểu nạp
    from_date_key INT NOT NULL,      -- Ngày đầu của cửa sổ nạp
    to_date_key INT NOT NULL,        -- Ngày cuối của cửa sổ nạp, là watermark cho lần sau
    started_at DATETIME2(0) NOT NULL,            -- Thời điểm bắt đầu
    finished_at DATETIME2(0),                    -- Thời điểm kết thúc
    seconds DECIMAL(9,2),                        -- Thời gian chạy (giây)
    status VARCHAR(20) NOT NULL                 -- RUNNING hoặc SUCCESS
);
CREATE TABLE etl_step_log (
    batch_id INT NOT NULL, -- Lần nạp
    step_no INT NOT NULL,            -- Thứ tự bước
    step_name NVARCHAR(100) NOT NULL,             -- Tên bước
    rows_affected INT,               -- Số dòng xử lý
    seconds DECIMAL(9,2) NOT NULL,               -- Thời gian của bước (giây)
    PRIMARY KEY (batch_id, step_no)
);
CREATE TABLE dq_result (
    batch_id INT NOT NULL, -- Lần nạp
    rule_id VARCHAR(10) NOT NULL,               -- Mã quy tắc
    dimension NVARCHAR(50) NOT NULL,             -- Khía cạnh chất lượng
    rule_name NVARCHAR(200) NOT NULL,             -- Nội dung kiểm tra
    severity VARCHAR(10) NOT NULL CHECK (severity IN ('ERROR','INFO')), -- ERROR: vi phạm thì dừng; INFO: chỉ ghi nhận
    failed_rows INT NOT NULL,        -- Số dòng vi phạm hoặc được ghi nhận
    status VARCHAR(20) NOT NULL CHECK (status IN ('PASS','NOTE','FAIL')), -- Kết quả
    note NVARCHAR(200),                           -- Cách xử lý
    PRIMARY KEY (batch_id, rule_id)
);
CREATE TABLE meta_column (
    table_name VARCHAR(128) NOT NULL,            -- Tên bảng
    column_name VARCHAR(128) NOT NULL,           -- Tên cột
    data_type VARCHAR(30) NOT NULL,             -- Kiểu dữ liệu
    description NVARCHAR(300) NOT NULL,           -- Ý nghĩa
    PRIMARY KEY (table_name, column_name)
);

-- ---------- LỚP STAGING: giữ nguyên chuỗi gốc ----------
CREATE TABLE stg_account (account_id NVARCHAR(50), district_id NVARCHAR(50), frequency NVARCHAR(50), date_raw NVARCHAR(50));
CREATE TABLE stg_card (card_id NVARCHAR(50), disp_id NVARCHAR(50), card_type NVARCHAR(50), issued_raw NVARCHAR(50));
CREATE TABLE stg_client (client_id NVARCHAR(50), birth_number NVARCHAR(50), district_id NVARCHAR(50));
CREATE TABLE stg_disp (disp_id NVARCHAR(50), client_id NVARCHAR(50), account_id NVARCHAR(50), disposition_type NVARCHAR(50));
CREATE TABLE stg_district (
    a1 NVARCHAR(50), a2 NVARCHAR(50), a3 NVARCHAR(50), a4 NVARCHAR(50), a5 NVARCHAR(50), a6 NVARCHAR(50), a7 NVARCHAR(50), a8 NVARCHAR(50),
    a9 NVARCHAR(50), a10 NVARCHAR(50), a11 NVARCHAR(50), a12 NVARCHAR(50), a13 NVARCHAR(50), a14 NVARCHAR(50), a15 NVARCHAR(50), a16 NVARCHAR(50)
);
CREATE TABLE stg_loan (
    loan_id NVARCHAR(50), account_id NVARCHAR(50), date_raw NVARCHAR(50), amount NVARCHAR(50),
    duration NVARCHAR(50), payments NVARCHAR(50), status NVARCHAR(50)
);
CREATE TABLE stg_order (
    order_id NVARCHAR(50), account_id NVARCHAR(50), bank_to NVARCHAR(50), account_to NVARCHAR(50), amount NVARCHAR(50), k_symbol NVARCHAR(50)
);
CREATE TABLE stg_trans (
    trans_id NVARCHAR(50), account_id NVARCHAR(50), date_raw NVARCHAR(50), tx_type NVARCHAR(50),
    operation NVARCHAR(50), amount NVARCHAR(50), balance NVARCHAR(50), k_symbol NVARCHAR(50),
    bank NVARCHAR(50), counterparty_account NVARCHAR(50)
) WITH (DATA_COMPRESSION = PAGE);

-- ---------- LỚP DIMENSION ----------
-- Phân cấp: năm > nửa năm > quý > tháng > ngày.
CREATE TABLE dim_date (
    date_key INT PRIMARY KEY,        -- Khóa ngày dạng YYYYMMDD
    full_date DATE NOT NULL UNIQUE,      -- Ngày dạng YYYY-MM-DD
    year INT NOT NULL,               -- Năm
    half_year INT NOT NULL,          -- Nửa năm (1-2)
    quarter INT NOT NULL,            -- Quý (1-4)
    month INT NOT NULL,              -- Tháng (1-12)
    year_month INT NOT NULL,         -- Tháng dạng YYYYMM
    day INT NOT NULL,                -- Ngày trong tháng
    weekday INT NOT NULL,            -- Thứ trong tuần, 1 = thứ Hai ... 7 = Chủ nhật
    weekday_name NVARCHAR(50) NOT NULL,          -- Tên thứ
    is_weekend INT NOT NULL,         -- 1 nếu là thứ Bảy hoặc Chủ nhật
    is_month_end INT NOT NULL        -- 1 nếu là ngày cuối tháng
);
-- Phân cấp: vùng > quận/huyện. SCD Type 2 theo số liệu 1995 và 1996 của nguồn.
CREATE TABLE dim_district (
    district_key INT PRIMARY KEY,    -- Khóa thay thế, mỗi phiên bản một khóa
    district_id INT NOT NULL,        -- Khóa tự nhiên (A1)
    district_name NVARCHAR(50) NOT NULL,         -- Tên quận/huyện (A2)
    region NVARCHAR(50) NOT NULL,                -- Vùng, nguyên văn nguồn (A3)
    region_name NVARCHAR(50) NOT NULL,           -- Vùng, tên hiển thị tiếng Việt
    population INT,                  -- Dân số (A4)
    urban_ratio DECIMAL(9,2),                    -- Tỷ lệ dân đô thị, % (A10)
    average_salary_czk INT,          -- Lương bình quân, CZK (A11)
    entrepreneurs_per_1000 INT,      -- Số chủ doanh nghiệp trên 1.000 dân (A14)
    unemployment_rate DECIMAL(9,2),              -- Tỷ lệ thất nghiệp, %; SCD2: A12 (1995), A13 (1996)
    crime_count INT,                 -- Số vụ phạm tội; SCD2: A15 (1995), A16 (1996)
    valid_from_key INT NOT NULL,     -- Ngày bắt đầu hiệu lực của phiên bản
    valid_to_key INT NOT NULL,       -- Ngày hết hiệu lực; 99991231 nếu còn hiệu lực
    is_current INT NOT NULL CHECK (is_current IN (0,1)), -- 1 nếu là phiên bản hiện hành
    UNIQUE (district_id, valid_from_key)
);
CREATE TABLE dim_client (
    client_key INT PRIMARY KEY,      -- Khóa thay thế
    client_id INT NOT NULL UNIQUE,   -- Khóa tự nhiên
    birth_date DATE NOT NULL,            -- Ngày sinh, giải mã từ birth_number
    birth_year INT NOT NULL,         -- Năm sinh
    age_1998 INT NOT NULL,           -- Tuổi tại 31/12/1998
    age_group NVARCHAR(50) NOT NULL,             -- Nhóm tuổi tại 31/12/1998
    gender NVARCHAR(5) NOT NULL CHECK (gender IN (N'Nam',N'Nữ')), -- Giới tính, giải mã từ birth_number
    home_district_id INT NOT NULL    -- Quận/huyện cư trú (khóa tự nhiên)
);
CREATE TABLE dim_account (
    account_key INT PRIMARY KEY,     -- Khóa thay thế
    account_id INT NOT NULL UNIQUE,  -- Khóa tự nhiên
    open_date_key INT NOT NULL, -- Ngày mở tài khoản
    owner_client_key INT NOT NULL, -- Chủ sở hữu (OWNER)
    branch_district_id INT NOT NULL, -- Quận/huyện chi nhánh (khóa tự nhiên)
    frequency_code VARCHAR(20) NOT NULL,        -- Mã chu kỳ sao kê của nguồn
    frequency_name NVARCHAR(50) NOT NULL         -- Chu kỳ sao kê, tiếng Việt
);
-- Quan hệ nhiều-nhiều giữa tài khoản và khách hàng.
CREATE TABLE bridge_account_client (
    disposition_id INT PRIMARY KEY,  -- Khóa tự nhiên (disp_id)
    account_key INT NOT NULL, -- Tài khoản
    client_key INT NOT NULL,    -- Khách hàng
    disposition_type VARCHAR(10) NOT NULL CHECK (disposition_type IN ('OWNER','DISPONENT')) -- Chủ sở hữu hoặc người được ủy quyền
);
-- Phân cấp: chiều tiền > hình thức > mục đích.
CREATE TABLE dim_transaction_category (
    category_key INT PRIMARY KEY,    -- Khóa thay thế
    tx_type VARCHAR(20) NOT NULL,               -- Mã loại của nguồn
    operation VARCHAR(20) NOT NULL,             -- Mã hình thức của nguồn
    k_symbol VARCHAR(20) NOT NULL,              -- Mã mục đích của nguồn
    direction NVARCHAR(50) NOT NULL CHECK (direction IN (N'Tiền vào',N'Tiền ra')), -- Chiều dòng tiền
    operation_name NVARCHAR(50) NOT NULL,        -- Hình thức, tiếng Việt
    purpose_name NVARCHAR(50) NOT NULL           -- Mục đích, tiếng Việt
    -- Không đặt UNIQUE (tx_type, operation, k_symbol): SQL Server coi '' và ' ' là bằng nhau.
);
CREATE TABLE dim_loan_status (
    loan_status_key INT PRIMARY KEY, -- Khóa thay thế
    status_code CHAR(1) NOT NULL UNIQUE,    -- Mã trạng thái của nguồn (A-D)
    status_name NVARCHAR(50) NOT NULL,           -- Diễn giải
    contract_state NVARCHAR(50) NOT NULL,        -- Đã kết thúc hoặc Đang trả
    is_bad INT NOT NULL CHECK (is_bad IN (0,1)) -- 1 nếu có nợ quá hạn (B, D)
);

-- ---------- LỚP FACT ----------
-- [Transaction fact] Hạt: một giao dịch nguồn.
-- Lưu theo cột (clustered columnstore): nén tốt, quét và tổng hợp nhanh. Khóa chính nằm ở 02_constraints.sql.
CREATE TABLE fact_transaction (
    trans_id INT NOT NULL,        -- Mã giao dịch nguồn (degenerate dimension)
    date_key INT NOT NULL, -- Ngày giao dịch
    account_key INT NOT NULL, -- Tài khoản
    owner_client_key INT NOT NULL, -- Chủ tài khoản
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh, đúng phiên bản tại ngày giao dịch
    category_key INT NOT NULL, -- Loại giao dịch
    amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0), -- Giá trị; cộng được
    credit_cents BIGINT NOT NULL CHECK (credit_cents >= 0), -- Tiền vào; cộng được
    debit_cents BIGINT NOT NULL CHECK (debit_cents >= 0),   -- Tiền ra; cộng được
    balance_after_cents BIGINT NOT NULL, -- Số dư sau giao dịch; không cộng được
    counterparty_bank VARCHAR(10),              -- Mã ngân hàng đối ứng
    counterparty_account VARCHAR(20),           -- Tài khoản đối ứng
    INDEX cci_fact_transaction CLUSTERED COLUMNSTORE
);
-- [Periodic snapshot] Hạt: một tài khoản trong một tháng, kể cả tháng không có giao dịch.
CREATE TABLE fact_account_month (
    month_end_key INT NOT NULL, -- Ngày cuối tháng
    account_key INT NOT NULL, -- Tài khoản
    owner_client_key INT NOT NULL, -- Chủ tài khoản
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh
    tx_count INT NOT NULL,           -- Số giao dịch trong tháng; cộng được
    credit_cents BIGINT NOT NULL,       -- Tiền vào trong tháng; cộng được
    debit_cents BIGINT NOT NULL,        -- Tiền ra trong tháng; cộng được
    closing_balance_cents BIGINT NOT NULL, -- Số dư cuối tháng; bán cộng (không cộng theo thời gian)
    PRIMARY KEY (account_key, month_end_key)
);
-- [Accumulating snapshot] Hạt: một tài khoản, các mốc vòng đời. NULL = mốc chưa xảy ra.
CREATE TABLE fact_account_journey (
    account_key INT PRIMARY KEY, -- Tài khoản
    owner_client_key INT NOT NULL, -- Chủ tài khoản
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh khi mở
    open_date_key INT NOT NULL, -- Mốc mở tài khoản
    first_loan_date_key INT,    -- Mốc vay lần đầu
    first_card_date_key INT,    -- Mốc có thẻ lần đầu
    first_negative_date_key INT, -- Mốc số dư âm lần đầu
    last_tx_date_key INT,       -- Giao dịch gần nhất
    days_to_loan INT,                -- Số ngày từ khi mở đến khi vay
    days_to_card INT                 -- Số ngày từ khi mở đến khi có thẻ
);
-- [Transaction fact] Hạt: một hợp đồng vay.
CREATE TABLE fact_loan (
    loan_id INT PRIMARY KEY,         -- Mã khoản vay nguồn (degenerate dimension)
    date_key INT NOT NULL, -- Ngày cấp vay
    account_key INT NOT NULL, -- Tài khoản
    owner_client_key INT NOT NULL, -- Chủ tài khoản
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh khi vay
    loan_status_key INT NOT NULL, -- Trạng thái
    principal_cents BIGINT NOT NULL CHECK (principal_cents > 0), -- Tiền gốc; cộng được
    duration_months INT NOT NULL CHECK (duration_months > 0), -- Kỳ hạn (tháng)
    monthly_payment_cents BIGINT NOT NULL CHECK (monthly_payment_cents > 0) -- Trả hằng tháng
);
-- [Factless về thời gian] Hạt: một lệnh thanh toán định kỳ; nguồn không có ngày.
CREATE TABLE fact_standing_order (
    order_id INT PRIMARY KEY,        -- Mã lệnh nguồn (degenerate dimension)
    account_key INT NOT NULL, -- Tài khoản
    owner_client_key INT NOT NULL, -- Chủ tài khoản
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh hiện hành
    amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0), -- Giá trị mỗi kỳ; cộng được
    purpose_name NVARCHAR(50) NOT NULL,          -- Mục đích, tiếng Việt
    destination_bank VARCHAR(10),               -- Ngân hàng nhận
    destination_account VARCHAR(20)             -- Tài khoản nhận
);
-- [Factless fact] Hạt: một thẻ được phát hành.
CREATE TABLE fact_card_issue (
    card_id INT PRIMARY KEY,         -- Mã thẻ nguồn (degenerate dimension)
    date_key INT NOT NULL, -- Ngày phát hành
    account_key INT NOT NULL, -- Tài khoản
    client_key INT NOT NULL, -- Khách hàng được cấp thẻ
    branch_district_key INT NOT NULL, -- Địa bàn chi nhánh khi phát hành
    card_type VARCHAR(10) NOT NULL              -- Hạng thẻ: classic, junior, gold
);

-- ---------- LỚP DATA MART ----------
-- Bảng tổng hợp phục vụ OLAP: tháng x quận/huyện x loại giao dịch.
CREATE TABLE agg_month_district_category (
    year_month INT NOT NULL,         -- Tháng dạng YYYYMM
    district_id INT NOT NULL,        -- Quận/huyện chi nhánh
    category_key INT NOT NULL, -- Loại giao dịch
    tx_count INT NOT NULL,           -- Số giao dịch
    amount_cents BIGINT NOT NULL,       -- Tổng giá trị
    PRIMARY KEY (year_month, district_id, category_key)
);
-- Data mart khách hàng: mỗi tài khoản và chủ sở hữu một dòng.
CREATE TABLE mart_customer_360 (
    account_key INT PRIMARY KEY, -- Tài khoản
    client_key INT NOT NULL, -- Chủ sở hữu
    gender NVARCHAR(5) NOT NULL,                -- Giới tính
    age_group NVARCHAR(50) NOT NULL,             -- Nhóm tuổi
    region_name NVARCHAR(50) NOT NULL,           -- Vùng chi nhánh
    open_year INT NOT NULL,          -- Năm mở tài khoản
    active_months INT NOT NULL,      -- Số tháng từ khi mở
    tx_count INT NOT NULL,           -- Tổng số giao dịch
    avg_monthly_credit_cents BIGINT NOT NULL, -- Tiền vào bình quân tháng
    avg_balance_cents BIGINT NOT NULL,  -- Số dư cuối tháng bình quân
    closing_balance_cents BIGINT NOT NULL, -- Số dư cuối kỳ
    ever_negative INT NOT NULL,      -- 1 nếu từng có số dư âm
    has_card INT NOT NULL,           -- 1 nếu tài khoản có thẻ
    has_loan INT NOT NULL,           -- 1 nếu tài khoản có khoản vay
    has_order INT NOT NULL,          -- 1 nếu tài khoản có lệnh định kỳ
    value_segment NVARCHAR(50) NOT NULL          -- Phân khúc theo tứ phân vị số dư bình quân
);

-- ---------- LỚP HỌC MÁY ----------
-- Đặc trưng dự báo nợ xấu, do ETL dựng. Hạt: một khoản vay.
-- Chỉ dùng dữ liệu phát sinh TRƯỚC ngày vay để mô hình không "nhìn thấy tương lai".
CREATE TABLE mart_loan_features (
    loan_id INT PRIMARY KEY, -- Khoản vay
    account_key INT NOT NULL, -- Tài khoản
    date_key INT NOT NULL, -- Ngày vay, cũng là mốc chốt đặc trưng
    principal_cents BIGINT NOT NULL,    -- Tiền gốc
    duration_months INT NOT NULL,    -- Kỳ hạn (tháng)
    monthly_payment_cents BIGINT NOT NULL, -- Tiền trả hằng tháng
    account_age_days INT NOT NULL,   -- Số ngày từ khi mở tài khoản đến ngày vay
    owner_age INT NOT NULL,          -- Tuổi chủ tài khoản trong năm vay
    tx_per_month DECIMAL(9,4) NOT NULL,          -- Số giao dịch bình quân tháng trước ngày vay
    avg_monthly_credit_cents BIGINT NOT NULL, -- Tiền vào bình quân tháng trước ngày vay
    avg_monthly_debit_cents BIGINT NOT NULL, -- Tiền ra bình quân tháng trước ngày vay
    balance_cents BIGINT NOT NULL,      -- Số dư ngay trước ngày vay, bằng lũy kế tiền vào trừ tiền ra
    min_balance_cents BIGINT NOT NULL,  -- Số dư thấp nhất trước ngày vay
    avg_balance_cents BIGINT NOT NULL,  -- Số dư cuối tháng bình quân trước ngày vay
    negative_tx_count INT NOT NULL,  -- Số giao dịch để lại số dư âm trước ngày vay
    payment_to_income DECIMAL(9,4) NOT NULL,     -- Tiền trả hằng tháng chia cho tiền vào bình quân tháng
    has_card INT NOT NULL,           -- 1 nếu đã có thẻ trước ngày vay
    unemployment_rate DECIMAL(9,4),              -- Tỷ lệ thất nghiệp của địa bàn, đúng phiên bản SCD2 tại ngày vay
    average_salary_czk INT,          -- Lương bình quân của địa bàn
    is_bad INT NOT NULL CHECK (is_bad IN (0,1)) -- Nhãn cần dự báo: 1 nếu trạng thái B hoặc D
);
-- Năm bảng dưới đây do ml/train.py ghi; ETL chỉ tạo bảng trống.
CREATE TABLE ml_model_metric (
    model_name NVARCHAR(50) NOT NULL,            -- Mô hình
    evaluation NVARCHAR(30) NOT NULL,            -- Cách đánh giá: Kiểm định chéo hoặc Theo thời gian
    roc_auc DECIMAL(9,4) NOT NULL,               -- ROC-AUC, bình quân các lần chia nếu là kiểm định chéo
    roc_auc_std DECIMAL(9,4),                    -- Độ lệch chuẩn của ROC-AUC giữa các lần chia
    pr_auc DECIMAL(9,4) NOT NULL,                -- PR-AUC (average precision)
    pr_auc_std DECIMAL(9,4),                     -- Độ lệch chuẩn của PR-AUC giữa các lần chia
    is_selected INT NOT NULL,        -- 1 nếu là mô hình được chọn để chấm điểm
    PRIMARY KEY (model_name, evaluation)
);
CREATE TABLE ml_feature_importance (
    feature_name VARCHAR(128) PRIMARY KEY,       -- Tên cột đặc trưng trong mart_loan_features
    feature_label NVARCHAR(50) NOT NULL,         -- Tên hiển thị tiếng Việt
    importance DECIMAL(9,4) NOT NULL,            -- Mức giảm PR-AUC khi xáo trộn đặc trưng trên tập kiểm tra
    importance_std DECIMAL(9,4) NOT NULL         -- Độ lệch chuẩn giữa các lần chia
);
CREATE TABLE ml_loan_score (
    loan_id INT PRIMARY KEY, -- Khoản vay
    risk_score DECIMAL(9,4) NOT NULL,            -- Điểm rủi ro 0-1, do các mô hình chưa từng thấy khoản vay này chấm; dùng để xếp hạng, không phải xác suất
    risk_rank INT NOT NULL UNIQUE,   -- Thứ hạng, 1 là rủi ro nhất
    risk_band NVARCHAR(20) NOT NULL CHECK (risk_band IN (N'Cao',N'Trung bình',N'Thấp')) -- Cao: 20% đầu; Trung bình: 30% tiếp theo; Thấp: còn lại
);
CREATE TABLE ml_cluster_choice (
    cluster_count INT PRIMARY KEY,   -- Số cụm thử nghiệm
    silhouette DECIMAL(9,4) NOT NULL,            -- Hệ số silhouette, càng cao các cụm càng tách biệt
    stability DECIMAL(9,4) NOT NULL,             -- Độ ổn định: ARI bình quân khi học lại trên 80% dữ liệu
    is_selected INT NOT NULL         -- 1 nếu là số cụm được chọn
);
CREATE TABLE ml_customer_segment (
    account_key INT PRIMARY KEY, -- Tài khoản
    cluster_id INT NOT NULL,         -- Số thứ tự cụm
    cluster_name NVARCHAR(50) NOT NULL,          -- Tên cụm
    tx_per_month DECIMAL(9,4) NOT NULL,          -- Số giao dịch bình quân tháng
    cash_share DECIMAL(9,4) NOT NULL             -- Tỷ trọng tiền mặt và rút thẻ trong tổng tiền ra
);
