-- Nạp dimension từ staging. Cửa sổ nạp nằm trong bảng tạm etl_window(from_key, to_key).
-- Mọi lệnh đều chạy lại được: khóa tự nhiên đã có thì cập nhật (SCD1) hoặc bỏ qua.

-- dim_date: sinh lịch liên tục 1993-1998, không phụ thuộc ngày có giao dịch.
WITH RECURSIVE cal(d) AS (
  SELECT '1993-01-01' UNION ALL SELECT date(d,'+1 day') FROM cal WHERE d < '1998-12-31'
), p AS (
  SELECT d, CAST(strftime('%Y',d) AS INTEGER) y, CAST(strftime('%m',d) AS INTEGER) m,
         CAST(strftime('%d',d) AS INTEGER) dd, (CAST(strftime('%w',d) AS INTEGER)+6)%7+1 w
  FROM cal
)
INSERT OR IGNORE INTO dim_date
SELECT y*10000+m*100+dd, d, y, (m+5)/6, (m+2)/3, m, y*100+m, dd, w,
       CASE w WHEN 1 THEN 'Thứ Hai' WHEN 2 THEN 'Thứ Ba' WHEN 3 THEN 'Thứ Tư' WHEN 4 THEN 'Thứ Năm'
              WHEN 5 THEN 'Thứ Sáu' WHEN 6 THEN 'Thứ Bảy' ELSE 'Chủ nhật' END,
       w>=6, date(d,'+1 day')=date(d,'start of month','+1 month')
FROM p;

-- dim_district: SCD Type 2. Phiên bản 1 mang số liệu 1995 (áp dụng đến 31/12/1995),
-- phiên bản 2 mang số liệu 1996 (áp dụng từ 01/01/1996). '?' của nguồn thành NULL.
WITH base AS (
  SELECT CAST(a1 AS INTEGER) id, a2, a3,
    CASE a3 WHEN 'Prague' THEN 'Praha' WHEN 'central Bohemia' THEN 'Trung Bohemia'
      WHEN 'north Bohemia' THEN 'Bắc Bohemia' WHEN 'south Bohemia' THEN 'Nam Bohemia'
      WHEN 'east Bohemia' THEN 'Đông Bohemia' WHEN 'west Bohemia' THEN 'Tây Bohemia'
      WHEN 'north Moravia' THEN 'Bắc Moravia' WHEN 'south Moravia' THEN 'Nam Moravia' END rn,
    CAST(NULLIF(a4,'?') AS INTEGER) pop, CAST(NULLIF(a10,'?') AS REAL) urban,
    CAST(NULLIF(a11,'?') AS INTEGER) sal, CAST(NULLIF(a14,'?') AS INTEGER) ent,
    CAST(NULLIF(a12,'?') AS REAL) u95, CAST(NULLIF(a13,'?') AS REAL) u96,
    CAST(NULLIF(a15,'?') AS INTEGER) c95, CAST(NULLIF(a16,'?') AS INTEGER) c96
  FROM stg_district
), v AS (
  SELECT id,a2,a3,rn,pop,urban,sal,ent,u95 u,c95 c,19930101 f,19951231 t,0 cur FROM base
  UNION ALL
  SELECT id,a2,a3,rn,pop,urban,sal,ent,u96,c96,19960101,99991231,1 FROM base
)
INSERT OR IGNORE INTO dim_district(district_id,district_name,region,region_name,population,urban_ratio,
  average_salary_czk,entrepreneurs_per_1000,unemployment_rate,crime_count,valid_from_key,valid_to_key,is_current)
SELECT id,a2,a3,rn,pop,urban,sal,ent,u,c,f,t,cur FROM v ORDER BY id,f;

-- dim_client: SCD Type 1. Tháng sinh cộng 50 nghĩa là nữ.
WITH p AS (
  SELECT CAST(client_id AS INTEGER) id, 1900+CAST(substr(birth_number,1,2) AS INTEGER) y,
         CAST(substr(birth_number,3,2) AS INTEGER) mm, substr(birth_number,5,2) dd,
         CAST(district_id AS INTEGER) dist
  FROM stg_client
  WHERE client_id IN (SELECT d.client_id FROM stg_disp d JOIN stg_account a USING(account_id)
                      WHERE 19000000+CAST(a.date_raw AS INTEGER) <= (SELECT to_key FROM etl_window))
)
INSERT INTO dim_client(client_id,birth_date,birth_year,age_1998,age_group,gender,home_district_id)
SELECT id, printf('%04d-%02d-%s', y, mm%50, dd), y, 1998-y,
       CASE WHEN 1998-y<18 THEN 'Dưới 18' WHEN 1998-y<30 THEN '18–29' WHEN 1998-y<45 THEN '30–44'
            WHEN 1998-y<60 THEN '45–59' ELSE 'Từ 60' END,
       CASE WHEN mm>50 THEN 'Nữ' ELSE 'Nam' END, dist
FROM p WHERE true ORDER BY id
ON CONFLICT(client_id) DO UPDATE SET home_district_id=excluded.home_district_id;

-- dim_account: SCD Type 1. Chỉ nối dòng OWNER để không nhân bản tài khoản.
INSERT INTO dim_account(account_id,open_date_key,owner_client_key,branch_district_id,frequency_code,frequency_name)
SELECT CAST(a.account_id AS INTEGER), 19000000+CAST(a.date_raw AS INTEGER), c.client_key,
       CAST(a.district_id AS INTEGER), a.frequency,
       CASE a.frequency WHEN 'POPLATEK MESICNE' THEN 'Hằng tháng' WHEN 'POPLATEK TYDNE' THEN 'Hằng tuần'
            WHEN 'POPLATEK PO OBRATU' THEN 'Sau mỗi giao dịch' END
FROM stg_account a
JOIN stg_disp d ON d.account_id=a.account_id AND d.disposition_type='OWNER'
JOIN dim_client c ON c.client_id=CAST(d.client_id AS INTEGER)
WHERE 19000000+CAST(a.date_raw AS INTEGER) <= (SELECT to_key FROM etl_window)
ORDER BY 1
ON CONFLICT(account_id) DO UPDATE SET frequency_code=excluded.frequency_code, frequency_name=excluded.frequency_name;

INSERT OR IGNORE INTO bridge_account_client
SELECT CAST(d.disp_id AS INTEGER), a.account_key, c.client_key, d.disposition_type
FROM stg_disp d
JOIN dim_account a ON a.account_id=CAST(d.account_id AS INTEGER)
JOIN dim_client c ON c.client_id=CAST(d.client_id AS INTEGER);

INSERT OR IGNORE INTO dim_transaction_category(tx_type,operation,k_symbol,direction,operation_name,purpose_name)
SELECT DISTINCT tx_type, operation, k_symbol,
  CASE tx_type WHEN 'PRIJEM' THEN 'Tiền vào' ELSE 'Tiền ra' END,
  CASE operation WHEN 'VKLAD' THEN 'Nộp tiền mặt' WHEN 'VYBER' THEN 'Rút tiền mặt'
    WHEN 'VYBER KARTOU' THEN 'Rút bằng thẻ' WHEN 'PREVOD Z UCTU' THEN 'Nhận chuyển khoản'
    WHEN 'PREVOD NA UCET' THEN 'Chuyển khoản đi' WHEN '' THEN 'Ngân hàng ghi nhận' END,
  CASE trim(k_symbol) WHEN 'UROK' THEN 'Lãi tiền gửi' WHEN 'DUCHOD' THEN 'Lương hưu'
    WHEN 'POJISTNE' THEN 'Bảo hiểm' WHEN 'SIPO' THEN 'Chi phí hộ gia đình' WHEN 'UVER' THEN 'Trả nợ vay'
    WHEN 'SLUZBY' THEN 'Phí sao kê' WHEN 'SANKC. UROK' THEN 'Lãi phạt số dư âm' WHEN '' THEN 'Không ghi rõ' END
FROM stg_trans ORDER BY 1,2,3;

INSERT OR IGNORE INTO dim_loan_status(status_code,status_name,contract_state,is_bad) VALUES
 ('A','Đã kết thúc, trả đủ','Đã kết thúc',0),
 ('B','Đã kết thúc, còn nợ','Đã kết thúc',1),
 ('C','Đang trả, đúng hạn','Đang trả',0),
 ('D','Đang trả, có nợ','Đang trả',1);
