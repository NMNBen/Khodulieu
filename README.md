# Kho dữ liệu phân tích giao dịch và khách hàng ngân hàng

Đồ án học phần Kho dữ liệu. Kho được xây từ bộ **PKDD’99 Financial**: 1.079.680 dòng dữ liệu thật, đã ẩn danh, của một ngân hàng tại Cộng hòa Séc giai đoạn 1993–1998.

## Xem nhanh

- **Dashboard:** mở `dashboard/dist/index.html` bằng trình duyệt, không cần mạng.
- **Báo cáo:** `Bao_cao_hoc_phan_Kho_du_lieu_ngan_hang_du_lieu_thuc.docx` và bản `.pdf`.
- **Kho trên SQL Server:** cơ sở dữ liệu `CzechBankDW`, mở bằng SSMS, chạy các truy vấn trong `sqlserver/`.
- **Kho SQLite:** mở `warehouse/bank_dw.sqlite` bằng DB Browser for SQLite, chạy các truy vấn trong `sql/`.

**Nếu tải dự án từ GitHub:** tệp kho và báo cáo Word, PDF không có trong kho mã. Chạy `python etl/build_warehouse.py` rồi `python ml/train.py` để tạo `warehouse/bank_dw.sqlite` trước khi dùng các lệnh khác. Muốn tạo lại báo cáo cần thêm tệp bìa `report/mau_bia.docx`.

## Kiến trúc

CSV → staging → dimension và fact → data mart → học máy, OLAP, dashboard, báo cáo.

ETL và kiểm tra chất lượng chạy trên SQLite. Kho hoàn chỉnh sau đó được chuyển sang SQL Server; dashboard đọc từ bản SQLite.

| Thành phần | Nội dung |
| --- | --- |
| Dimension (6) | ngày, địa bàn (SCD Type 2), khách hàng, tài khoản, loại giao dịch, trạng thái vay |
| Bridge (1) | tài khoản – khách hàng |
| Fact (6) | giao dịch, snapshot tháng, vòng đời tài khoản, khoản vay, lệnh định kỳ, phát hành thẻ |
| Data mart (3) | tổng hợp tháng × quận/huyện × loại; hồ sơ khách hàng 360; đặc trưng khoản vay tại thời điểm vay |
| Học máy (5) | chất lượng mô hình, mức quan trọng của đặc trưng, điểm rủi ro khoản vay, lựa chọn số cụm, cụm khách hàng |
| Metadata (5) | nguồn, lần nạp, nhật ký bước, kết quả chất lượng, từ điển cột |

## Chạy lại

Cần Python 3.10 trở lên. ETL và dashboard chỉ dùng thư viện chuẩn; phần học máy cần `pip install scikit-learn`.

```powershell
python etl/build_warehouse.py          # nạp toàn bộ, khoảng 20–30 giây
python ml/train.py                     # học máy, khoảng một phút; chạy lại sau mỗi lần nạp
python etl/benchmark.py                # đo hiệu năng, ghi qa/benchmark.json
python dashboard/build_dashboard.py    # xuất dashboard
python tests/test_warehouse.py         # đối chiếu kho với CSV
python tests/test_incremental.py       # kiểm thử nạp tăng dần
python tests/test_ml.py                # kiểm thử học máy
```

### Chuyển sang SQL Server

Cần SQL Server 2019 trở lên (bản Express là đủ), `sqlcmd` và `bcp`, đăng nhập bằng Windows Authentication.

```powershell
python etl/load_sqlserver.py                    # nạp vào localhost\SQLEXPRESS, khoảng 1–2 phút
python etl/load_sqlserver.py --server TEN_MAY   # nạp vào máy chủ khác
python tests/test_sqlserver.py                  # so từng dòng và 17 truy vấn giữa hai kho
```

Mỗi lần chạy, `CzechBankDW` được xóa và dựng lại từ kho SQLite, nên đừng lưu bảng riêng trong đó. Chạy lại lệnh này sau mỗi lần chạy ETL và học máy.

Trong SSMS: Server name `localhost\SQLEXPRESS`, Windows Authentication, chọn **Trust server certificate**.

### Nạp tăng dần trên một kho thử

```powershell
python etl/build_warehouse.py --until 1997-12-31 --db warehouse/thu.sqlite
python etl/build_warehouse.py --incremental --until 1998-06-30 --db warehouse/thu.sqlite
python etl/build_warehouse.py --incremental --db warehouse/thu.sqlite
```

### Tạo lại báo cáo

Cần `pip install python-docx matplotlib`; Node 22+ và Chrome hoặc Edge để chụp dashboard; Word để cập nhật mục lục và xuất PDF:

```powershell
python report/diagrams.py
node report/capture.mjs
python report/build_report.py
```

Báo cáo được ghi đè mỗi lần chạy. Nếu sửa tay trong Word, hãy lưu sang tên khác. Bìa và lời cảm ơn nằm trong `report/mau_bia.docx`.

## Học máy

- **Dự báo nợ xấu:** so sánh hồi quy logistic, rừng ngẫu nhiên và gradient boosting. Mô hình chỉ dùng dữ liệu trước ngày vay (`mart_loan_features`). Điểm từng khoản vay nằm trong `ml_loan_score`.
- **Phân cụm khách hàng:** K-means, bốn cụm theo dòng tiền, số dư, tần suất và tỷ trọng tiền mặt, nằm trong `ml_customer_segment`.

Kết quả và giới hạn của hai mô hình trình bày ở Chương 6 của báo cáo và trang Học máy trên dashboard.

## Cấu trúc

| Thư mục | Nội dung |
| --- | --- |
| `data/raw/` | 8 CSV gốc và `Data dictionary.pdf` |
| `sql/` | `01` lược đồ, `02`–`05` ETL và chỉ mục, `06` truy vấn OLAP, `07` câu hỏi nghiệp vụ |
| `sqlserver/` | bản T-SQL: `01` lược đồ, `02` khóa ngoại và chỉ mục, `03` truy vấn OLAP, `04` câu hỏi nghiệp vụ |
| `etl/` | chương trình ETL, quy tắc chất lượng, đo hiệu năng, chuyển sang SQL Server |
| `ml/` | huấn luyện và đánh giá mô hình, ghi kết quả vào các bảng `ml_*` |
| `dashboard/` | `app.js`, `style.css`, `template.html`, bản dựng trong `dist/` |
| `tests/`, `qa/` | kiểm thử tự động và kết quả kiểm chứng |
| `report/` | mã tạo báo cáo, sơ đồ, hình chụp |

## Lưu ý khi đọc số liệu

- Tiền lưu bằng cent CZK, chia 100 khi hiển thị.
- Số dư chỉ cộng được giữa các tài khoản trong cùng một tháng, không cộng qua nhiều tháng.
- Vùng là nơi đặt chi nhánh của tài khoản, không phải nơi cư trú của khách hàng.
- "Nợ xấu" là khoản vay có trạng thái B hoặc D của nguồn.
- Số liệu địa bàn năm 1995 được áp dụng cho cả 1993–1995 vì nguồn không có số liệu sớm hơn.

## Nguồn

[Bản CSV của Kusainov](https://github.com/Kusainov/czech-banking-fin-analysis), [trang Financial của CTU](https://relational.fel.cvut.cz/dataset/Financial). CTU liệt kê 1.090.086 dòng, khác bản CSV này; mã SHA-256 của tệp đã dùng nằm trong bảng `source_registry`. Giấy phép MIT của kho GitHub áp dụng cho mã nguồn của họ, không mặc nhiên áp dụng cho dữ liệu.
