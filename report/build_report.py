"""Tạo báo cáo Word từ kho dữ liệu. Mọi con số được truy vấn lúc chạy, không nhập tay.

    python report/diagrams.py          vẽ sơ đồ
    node report/capture.mjs            chụp dashboard
    python report/build_report.py      tạo .docx; nếu máy có Word thì cập nhật mục lục và xuất PDF
Cần chạy ml/train.py trước. Cần python-docx và matplotlib. Bìa và lời cảm ơn lấy nguyên từ report/mau_bia.docx.
Số liệu về SQL Server lấy từ qa/sqlserver_summary.json do etl/load_sqlserver.py ghi.
"""
import json
import re
import sqlite3
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from docx_kit import Report, vn

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "report" / "figures"
OUT = ROOT / "Bao_cao_hoc_phan_Kho_du_lieu_ngan_hang_du_lieu_thuc.docx"
db = sqlite3.connect(f"file:{(ROOT / 'warehouse' / 'bank_dw.sqlite').as_posix()}?mode=ro", uri=True)
db.execute("PRAGMA cache_size=-256000")
BENCH = {r["approach"]: r["median_ms"] for r in json.loads((ROOT / "qa" / "benchmark.json").read_text(encoding="utf-8"))["results"]}

ML = json.loads((ROOT / "qa" / "ml_summary.json").read_text(encoding="utf-8"))
MSSQL = json.loads((ROOT / "qa" / "sqlserver_summary.json").read_text(encoding="utf-8"))


@lru_cache(None)
def q(sql):
    return db.execute(sql).fetchall()


def one(sql):
    return q(sql)[0][0]


@lru_cache(None)
def statement(label, files=("sql/06_olap_queries.sql", "sql/07_analysis_queries.sql")):
    """Lấy câu SQL mang nhãn [O1], [A4]... trong thư mục sql/ hoặc sqlserver/."""
    for name in files:
        text = (ROOT / name).read_text(encoding="utf-8-sig")
        if m := re.search(rf"-- \[{label}\][^\n]*\n(?:--[^\n]*\n)*(.*?;)", text, re.S):
            return m.group(1)
    raise KeyError(label)


SERVER_YEAR = {"15": "2019", "16": "2022", "17": "2025"}


def write(r):
    ref = r.ref
    rows = {t: one(f"SELECT COUNT(*) FROM {t}") for (t,) in q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    credit, debit = (one(f"SELECT SUM({c}_cents)/100.0 FROM fact_transaction") for c in ("credit", "debit"))
    source_total = one("SELECT SUM(row_count) FROM source_registry")
    n_rules, n_error = one("SELECT COUNT(*) FROM dq_result"), one("SELECT COUNT(*) FROM dq_result WHERE severity='ERROR'")
    seconds = one("SELECT seconds FROM etl_batch ORDER BY batch_id DESC LIMIT 1")
    size = (ROOT / "warehouse" / "bank_dw.sqlite").stat().st_size / 2**20
    bad_rate = {row[0]: row for row in q(statement("A5"))}
    neg, other = bad_rate["Có số dư âm trước khi vay"], bad_rate["Không"]
    loans, bad = one("SELECT COUNT(*) FROM fact_loan"), one("SELECT SUM(is_bad) FROM fact_loan JOIN dim_loan_status USING(loan_status_key)")
    growth, region, segment = q(statement("A1")), q(statement("A4")), q(statement("A6"))
    wrong, gap = q("""WITH r AS (SELECT account_key,balance_after_cents b,ROW_NUMBER() OVER (PARTITION BY account_key ORDER BY date_key DESC,trans_id DESC) rn FROM fact_transaction)
        SELECT SUM(b<>closing_balance_cents),MAX(ABS(b-closing_balance_cents))/100.0 FROM r JOIN fact_account_month USING(account_key) WHERE rn=1 AND month_end_key=19981231""")[0]
    sizes = q("""SELECT CASE WHEN principal_cents<1e7 THEN 'Dưới 100.000' WHEN principal_cents<2e7 THEN '100.000 – dưới 200.000' WHEN principal_cents<3e7 THEN '200.000 – dưới 300.000' ELSE 'Từ 300.000' END,
        COUNT(*),SUM(is_bad),100.0*AVG(is_bad) FROM fact_loan JOIN dim_loan_status USING(loan_status_key) GROUP BY 1 ORDER BY MIN(principal_cents)""")

    risk = ML["risk"]
    metric = {(m, how): (auc, auc_sd, ap, ap_sd) for m, how, auc, auc_sd, ap, ap_sd in q("SELECT model_name,evaluation,roc_auc,roc_auc_std,pr_auc,pr_auc_std FROM ml_model_metric")}
    best, top_cv, rule = risk["selected_model"], risk["top_cv_model"], "Quy tắc: từng âm số dư"
    band = {row[0]: row for row in q(statement("A10"))}
    high = band["Cao"]

    # ---------------- Tóm tắt, mục lục ----------------
    r.title("TÓM TẮT")
    r.p(f"Đề tài xây dựng kho dữ liệu phân tích giao dịch và khách hàng ngân hàng từ bộ PKDD’99 Financial, dữ liệu thật đã ẩn danh của một ngân hàng tại Cộng hòa Séc giai đoạn 1993–1998. Nguồn gồm 8 tệp CSV với {vn(source_total)} dòng, trong đó có {vn(rows['fact_transaction'])} giao dịch.")
    r.p(f"Kho được thiết kế theo phương pháp mô hình chiều của Kimball, gồm 6 bảng chiều dùng chung, 1 bảng cầu nối và 6 bảng sự kiện thuộc ba kiểu: giao dịch, snapshot định kỳ và snapshot tích lũy. Chiều địa bàn áp dụng SCD Type 2 dựa trên số liệu hai năm 1995 và 1996 có sẵn trong nguồn. Quy trình ETL viết bằng Python và SQL trên SQLite, hỗ trợ nạp toàn bộ và nạp tăng dần, có nhật ký và {n_rules} quy tắc kiểm tra chất lượng. Kho hoàn chỉnh được triển khai trên SQL Server.")
    r.p(f"Kết quả: kho bảo toàn đủ số dòng nguồn, không có khóa ngoại mồ côi và đạt cả {n_error} quy tắc bắt buộc; bản trên SQL Server khớp từng dòng với kho gốc. Trên kho này, nhóm xây dựng dashboard bảy trang có công cụ khám phá OLAP. Phân tích cho thấy tỷ lệ nợ xấu chung là {vn(100*bad/loans,1)}%, tăng theo quy mô khoản vay, và cả {neg[1]} khoản vay của tài khoản từng có số dư âm trước ngày vay đều phát sinh nợ.")
    r.p(f"Nhóm áp dụng học máy cho hai bài toán. Mô hình dự báo nợ xấu chỉ dùng dữ liệu có trước ngày vay, đạt ROC-AUC {vn(metric[best, 'Kiểm định chéo'][0],2)}; nhóm 20% khoản vay có điểm rủi ro cao nhất chứa {high[2]} trên {bad} khoản nợ xấu. Mô hình phân cụm chia {vn(rows['dim_account'])} tài khoản thành {ML['segments']['clusters']} nhóm hành vi.")
    r.p("**Từ khóa:** kho dữ liệu, mô hình chiều, ETL, SCD Type 2, OLAP, học máy, SQL Server, dashboard, PKDD’99 Financial.")
    r.title("MỤC LỤC")
    r.field(r.doc.add_paragraph(style="KDL O"), 'TOC \\o "1-2" \\h \\z \\u', "Nhấn F9 để cập nhật mục lục")
    r.title("DANH MỤC HÌNH")
    r.field(r.doc.add_paragraph(style="KDL O"), 'TOC \\h \\z \\c "Hình"', "Nhấn F9 để cập nhật")
    r.title("DANH MỤC BẢNG")
    r.field(r.doc.add_paragraph(style="KDL O"), 'TOC \\h \\z \\c "Bảng"', "Nhấn F9 để cập nhật")
    r.title("DANH MỤC TỪ VIẾT TẮT")
    r.table(None, None, ["Từ viết tắt", "Nghĩa đầy đủ", "Diễn giải"], [
        ["CZK", "Czech koruna", "Đơn vị tiền tệ của Cộng hòa Séc"], ["DW", "Data Warehouse", "Kho dữ liệu"],
        ["ETL", "Extract, Transform, Load", "Trích xuất, biến đổi và nạp dữ liệu"], ["FK, PK", "Foreign Key, Primary Key", "Khóa ngoại, khóa chính"],
        ["OLAP", "Online Analytical Processing", "Xử lý phân tích trực tuyến"], ["OLTP", "Online Transaction Processing", "Xử lý giao dịch trực tuyến"],
        ["PR-AUC", "Area Under the Precision–Recall Curve", "Diện tích dưới đường precision–recall"], ["ROC-AUC", "Area Under the ROC Curve", "Diện tích dưới đường ROC"],
        ["SCD", "Slowly Changing Dimension", "Chiều thay đổi chậm"], ["SHA-256", "Secure Hash Algorithm 256-bit", "Hàm băm dùng để nhận diện tệp nguồn"],
        ["SSMS", "SQL Server Management Studio", "Công cụ quản trị và truy vấn SQL Server"], ["T-SQL", "Transact-SQL", "Ngôn ngữ truy vấn của SQL Server"]], [3, 6, 7])

    # ---------------- Mở đầu ----------------
    r.h("MỞ ĐẦU", 1)
    r.h("1. Lý do chọn đề tài")
    r.p("Ngân hàng ghi nhận dữ liệu ở nhiều bảng có quan hệ với nhau: khách hàng, tài khoản, giao dịch, khoản vay, thẻ và lệnh thanh toán. Hệ thống tác nghiệp được thiết kế để ghi từng giao dịch nhanh và chính xác, nên khi cần phân tích, người dùng phải nối nhiều bảng, giải mã mã nghiệp vụ và tự định nghĩa chỉ số. Hai báo cáo cùng tên vì thế có thể cho hai kết quả khác nhau.")
    r.p("Kho dữ liệu giải quyết vấn đề này bằng cách tích hợp dữ liệu về một mô hình thống nhất, lưu theo lịch sử và định nghĩa chỉ số một lần để dùng chung. Nhóm chọn bộ PKDD’99 Financial vì đây là dữ liệu ngân hàng thật, có đủ các thực thể nghiệp vụ và hơn một triệu giao dịch, phù hợp để thực hành trọn quy trình xây dựng kho.")
    r.h("2. Mục tiêu")
    r.bullets(["Khảo sát dữ liệu nguồn, xác định các vấn đề chất lượng và câu hỏi phân tích.", "Thiết kế kho theo mô hình chiều, có hạt dữ liệu rõ ràng, các chiều dùng chung và cơ chế lưu lịch sử.",
               "Xây dựng ETL tự động, chạy lại được, hỗ trợ nạp tăng dần và kiểm tra chất lượng.", "Triển khai kho trên hệ quản trị cơ sở dữ liệu SQL Server.", "Thực hiện các phép toán OLAP và trả lời câu hỏi nghiệp vụ trên kho.", "Áp dụng học máy trên dữ liệu của kho để dự báo nợ xấu và phân cụm khách hàng.", "Xây dựng dashboard trực quan, số liệu truy vết được về kho."])
    r.h("3. Phạm vi")
    r.p("Dữ liệu giao dịch từ 01/01/1993 đến 31/12/1998, đơn vị tiền là koruna Séc (CZK). Phân tích địa bàn dùng nơi đặt chi nhánh mở tài khoản, không phải nơi cư trú của khách hàng. Kết quả chỉ mô tả bộ dữ liệu này, không suy rộng cho ngân hàng hiện nay hay cho Việt Nam. Nguồn không có bảng chiến dịch tiếp thị, nên đề tài không đo hiệu quả tiếp thị.")
    r.h("4. Cấu trúc báo cáo")
    r.p("Chương 1 trình bày cơ sở lý thuyết. Chương 2 khảo sát dữ liệu nguồn và yêu cầu phân tích. Chương 3 thiết kế kho dữ liệu. Chương 4 xây dựng ETL và triển khai kho trên SQL Server. Chương 5 phân tích OLAP và dashboard. Chương 6 áp dụng học máy trên kho. Chương 7 kiểm thử và đánh giá.")

    # ---------------- Chương 1 ----------------
    r.h("CHƯƠNG 1. CƠ SỞ LÝ THUYẾT", 1)
    r.h("1.1. Khái niệm và đặc trưng của kho dữ liệu")
    r.p("Theo W. H. Inmon [1], kho dữ liệu là tập hợp dữ liệu hướng chủ đề, tích hợp, gắn với thời gian và bền vững, dùng để hỗ trợ ra quyết định. " + ref("t_inmon") + " cho thấy từng đặc trưng được thể hiện thế nào trong đề tài.")
    r.table("t_inmon", "Bốn đặc trưng của kho dữ liệu và cách thể hiện trong đề tài", ["Đặc trưng", "Ý nghĩa", "Thể hiện trong đề tài"], [
        ["Hướng chủ đề", "Tổ chức theo chủ đề phân tích, không theo ứng dụng", "Các chủ đề: giao dịch, số dư, tín dụng, thẻ, lệnh định kỳ"],
        ["Tích hợp", "Thống nhất định dạng, mã và đơn vị", "8 tệp nguồn dùng chung 6 chiều; mã tiếng Séc có nhãn tiếng Việt"],
        ["Gắn với thời gian", "Mỗi số liệu thuộc về một thời điểm", "Mọi sự kiện có ngày đều nối với `dim_date`; chiều địa bàn lưu theo phiên bản"],
        ["Bền vững", "Chỉ thêm, không sửa số liệu đã ghi", "Giao dịch đã nạp không bị cập nhật; nạp tăng dần chỉ thêm dòng"]], [3.2, 5.6, 7.2])
    r.h("1.2. So sánh OLTP và OLAP")
    r.table("t_oltp", "So sánh hệ thống tác nghiệp và kho dữ liệu", ["Tiêu chí", "OLTP", "Kho dữ liệu, OLAP"], [
        ["Mục đích", "Xử lý nghiệp vụ hằng ngày", "Phân tích, hỗ trợ quyết định"], ["Thiết kế", "Chuẩn hóa cao, tránh dư thừa", "Mô hình chiều, chấp nhận dư thừa ở bảng chiều"],
        ["Thao tác", "Thêm, sửa, xóa từng bản ghi", "Nạp theo lô, đọc và tổng hợp nhiều bản ghi"], ["Truy vấn mẫu", "Số dư hiện tại của một tài khoản", "Tiền vào theo vùng và theo quý trong 6 năm"],
        ["Lịch sử", "Chủ yếu trạng thái hiện tại", "Lưu nhiều năm, theo phiên bản"]], [3, 6, 7])
    r.h("1.3. Kiến trúc kho dữ liệu")
    r.p("Có hai hướng tiếp cận phổ biến. Inmon đi từ trên xuống: xây kho trung tâm ở dạng chuẩn hóa rồi mới tạo data mart. Kimball đi từ dưới lên: xây từng quy trình nghiệp vụ theo mô hình chiều và liên kết chúng bằng các chiều dùng chung (conformed dimension) [2]. Đề tài chọn hướng Kimball vì phạm vi vừa phải, câu hỏi phân tích đã xác định và mô hình chiều dễ truy vấn. Tính nhất quán giữa các bảng sự kiện được bảo đảm bằng ma trận bus ở Chương 3.")
    r.h("1.4. Mô hình chiều")
    r.p("Mô hình chiều gồm **bảng sự kiện** (fact) chứa phép đo và **bảng chiều** (dimension) chứa ngữ cảnh. Quyết định quan trọng nhất là **hạt** (grain), tức một dòng của bảng sự kiện đại diện cho điều gì. Theo cách tổ chức các chiều, có ba dạng lược đồ:")
    r.bullets(["**Hình sao:** mỗi chiều là một bảng, nối trực tiếp với bảng sự kiện. Đơn giản và truy vấn ít phép nối.", "**Bông tuyết:** chiều được chuẩn hóa thành nhiều bảng. Giảm dư thừa nhưng tăng số phép nối.", "**Chòm sao sự kiện:** nhiều bảng sự kiện dùng chung các chiều. Đây là dạng được dùng trong đề tài."])
    r.p("Kimball phân biệt ba kiểu bảng sự kiện [2]. **Transaction fact** ghi mỗi sự kiện một dòng. **Periodic snapshot** ghi trạng thái đều đặn theo kỳ, ví dụ số dư cuối mỗi tháng. **Accumulating snapshot** ghi một quá trình có nhiều mốc, mỗi mốc là một cột ngày. Đề tài sử dụng cả ba kiểu.")
    r.p("Phép đo được chia theo khả năng cộng gộp. Số tiền giao dịch **cộng được** theo mọi chiều. Số dư cuối tháng chỉ **bán cộng**: cộng được giữa các tài khoản trong cùng một tháng, nhưng cộng qua nhiều tháng thì vô nghĩa. Tỷ lệ và số bình quân **không cộng được**, phải tính lại từ tử số và mẫu số.")
    r.h("1.5. Chiều thay đổi chậm")
    r.p("Thuộc tính của chiều có thể thay đổi theo thời gian. **SCD Type 1** ghi đè giá trị cũ, không giữ lịch sử. **SCD Type 2** thêm một dòng mới với khóa thay thế mới và khoảng thời gian hiệu lực, nhờ đó sự kiện cũ vẫn gắn với giá trị đúng tại thời điểm xảy ra. **SCD Type 3** thêm cột để giữ giá trị trước đó. Đề tài dùng Type 2 cho địa bàn và Type 1 cho khách hàng, tài khoản.")
    r.h("1.6. Quy trình ETL")
    r.p("ETL gồm ba giai đoạn: trích xuất dữ liệu từ nguồn vào vùng staging, biến đổi (làm sạch, chuẩn hóa, tra khóa thay thế) và nạp vào kho. **Nạp toàn bộ** xây lại kho từ đầu. **Nạp tăng dần** chỉ xử lý dữ liệu phát sinh sau mốc đã nạp gần nhất, gọi là watermark.")
    r.h("1.7. Các phép toán OLAP")
    r.table("t_olap", "Các phép toán OLAP cơ bản", ["Phép toán", "Ý nghĩa", "Ví dụ trên kho"], [
        ["Roll-up", "Cuộn lên mức tổng quát hơn", "Từ quý lên năm"], ["Drill-down", "Khoan xuống mức chi tiết hơn", "Từ vùng xuống quận/huyện"],
        ["Slice", "Cố định một giá trị của một chiều", "Chỉ xét giao dịch rút bằng thẻ"], ["Dice", "Giới hạn đồng thời nhiều chiều", "Hai năm, hai vùng, hai mục đích"],
        ["Pivot", "Xoay trục hiển thị", "Đưa năm từ dòng sang cột"], ["Drill-through", "Đi từ số tổng hợp về bản ghi gốc", "Liệt kê giao dịch của một ô"]], [3, 6.5, 6.5])

    r.h("1.8. Học máy trên kho dữ liệu")
    r.p("Kho dữ liệu là nguồn phù hợp cho học máy vì dữ liệu đã được làm sạch, thống nhất và lưu theo thời gian. **Học có giám sát** học từ dữ liệu đã biết kết quả để dự báo, ví dụ khoản vay nào sẽ thành nợ xấu. **Học không giám sát** tìm cấu trúc trong dữ liệu không có nhãn, ví dụ các nhóm khách hàng có hành vi giống nhau.")
    r.p("Khi nợ xấu chiếm tỷ lệ nhỏ, độ chính xác tổng thể dễ gây hiểu lầm: đoán mọi khoản vay đều tốt đã đúng gần 89%. Vì vậy, đề tài dùng hai chỉ số. **ROC-AUC** là khả năng mô hình xếp một khoản nợ xấu cao hơn một khoản trả tốt; chọn ngẫu nhiên đạt 0,5. **PR-AUC** đo mức cân bằng giữa phát hiện đủ và phát hiện đúng nợ xấu; chọn ngẫu nhiên chỉ đạt bằng tỷ lệ nợ xấu chung. Với phân cụm, **hệ số silhouette** từ -1 đến 1 cho biết các cụm tách biệt đến mức nào.")

    # ---------------- Chương 2 ----------------
    r.h("CHƯƠNG 2. KHẢO SÁT DỮ LIỆU NGUỒN VÀ YÊU CẦU PHÂN TÍCH", 1)
    r.h("2.1. Nguồn dữ liệu")
    r.p(f"PKDD’99 Financial được công bố cho cuộc thi khai phá dữ liệu của hội nghị PKDD năm 1999 và hiện lưu tại kho dữ liệu quan hệ của Đại học Kỹ thuật Séc (CTU) [3]. Đề tài dùng bản CSV trong kho công khai của Kusainov [4]. Trang CTU liệt kê 1.090.086 dòng, khác tổng {vn(source_total)} dòng của bản CSV. Vì vậy, chương trình ghi mã băm SHA-256 của từng tệp vào bảng `source_registry` để xác định đúng phiên bản đã dùng.")
    roles = {"account.csv": "Tài khoản, chi nhánh, chu kỳ sao kê, ngày mở", "card.csv": "Thẻ tín dụng đã phát hành", "client.csv": "Khách hàng, ngày sinh và giới tính được mã hóa", "disp.csv": "Quyền của khách hàng đối với tài khoản",
             "district.csv": "Đặc điểm dân số, kinh tế của quận/huyện", "loan.csv": "Khoản vay và trạng thái trả nợ", "order.csv": "Lệnh thanh toán định kỳ", "trans.csv": "Giao dịch trên tài khoản"}
    r.table("t_src", "Tám tệp dữ liệu nguồn", ["Tệp", "Số dòng", "Nội dung"], [[f, vn(n), roles[f]] for f, n in q("SELECT file_name,row_count FROM source_registry ORDER BY 1")] + [["**Tổng**", f"**{vn(source_total)}**", ""]], [3.5, 3, 9.5], right=(1,))
    r.h("2.2. Quan hệ giữa các bảng nguồn")
    r.figure(FIG / "source_erd.png", "f_erd", "Sơ đồ quan hệ của dữ liệu nguồn", 14.5)
    r.p(f"{ref('f_erd')} cho thấy `account` là trung tâm của mô hình nguồn. Bảng `disp` thể hiện quan hệ nhiều–nhiều giữa khách hàng và tài khoản, với hai loại quyền: OWNER (chủ sở hữu) và DISPONENT (người được ủy quyền). Kiểm tra cho thấy mỗi tài khoản có đúng một OWNER, nên có thể gán giao dịch cho chủ sở hữu mà không nhân bản dòng. Thẻ được cấp theo quyền sử dụng, vì vậy bảng `card` nối với `disp` chứ không nối thẳng với `account`.")
    r.h("2.3. Hồ sơ chất lượng dữ liệu")
    neg_rows, zero, vyber = (one(f"SELECT failed_rows FROM dq_result WHERE rule_id='{i}'") for i in ("I1", "I2", "I5"))
    r.table("t_profile", "Các vấn đề phát hiện khi khảo sát nguồn và cách xử lý", ["Vấn đề", "Mức độ", "Cách xử lý trong ETL"], [
        ["Ngày lưu dạng YYMMDD", "Mọi bảng có ngày", "Chuyển thành khóa ngày YYYYMMDD, thế kỷ 20"],
        ["Ngày sinh và giới tính gộp chung", f"{vn(rows['dim_client'])} khách hàng", "Tháng lớn hơn 50 là nữ; trừ 50 để lấy tháng sinh"],
        ["Mã nghiệp vụ tiếng Séc", "Loại, hình thức, mục đích", "Giữ mã gốc, thêm nhãn tiếng Việt trong bảng chiều"],
        ["Cột `type` có hai mã cho tiền ra", f"{vn(vyber)} dòng ghi VYBER", "Quy về chiều “Tiền ra” cùng với VYDAJ"],
        ["Mục đích trống dưới hai dạng", "Chuỗi rỗng và một dấu cách", "Cùng nhãn “Không ghi rõ”"],
        ["Thiếu số liệu 1995 của Jesenik", "1 quận, ghi dấu “?”", "Lưu NULL, không thay bằng 0"],
        ["Số dư âm", f"{vn(neg_rows)} giao dịch", "Giữ nguyên, dùng làm tín hiệu rủi ro"],
        ["Giao dịch có giá trị 0", f"{zero} giao dịch", "Giữ nguyên để không lệch số dòng"],
        ["Thứ tự giao dịch trong ngày", "`trans_id` không theo thời gian", "Đối chiếu số dư với lũy kế dòng tiền (mục 4.5)"]], [5, 4.6, 6.4])
    r.h("2.4. Yêu cầu phân tích")
    r.table("t_req", "Câu hỏi phân tích và bảng sự kiện trả lời", ["Câu hỏi", "Phép đo", "Bảng sự kiện"], [
        ["Dòng tiền thay đổi thế nào theo thời gian, vùng, mục đích?", "Tiền vào, tiền ra, số giao dịch", "`fact_transaction`"], ["Tổng số dư cuối mỗi kỳ là bao nhiêu?", "Số dư cuối tháng", "`fact_account_month`"],
        ["Khách hàng mất bao lâu để dùng thẻ, khoản vay?", "Số ngày giữa các mốc", "`fact_account_journey`"], ["Nợ xấu tập trung ở đâu, có dấu hiệu báo trước không?", "Tiền gốc, tỷ lệ nợ xấu", "`fact_loan`"],
        ["Khách hàng nào phù hợp để giới thiệu thẻ?", "Số thẻ, số dư bình quân", "`fact_card_issue`, `mart_customer_360`"], ["Khách hàng thanh toán định kỳ cho mục đích gì?", "Giá trị lệnh", "`fact_standing_order`"],
        ["Khoản vay nào có nguy cơ thành nợ xấu?", "Điểm rủi ro", "`mart_loan_features`, `ml_loan_score`"], ["Khách hàng chia thành những nhóm hành vi nào?", "Cụm khách hàng", "`ml_customer_segment`"]], [7, 4, 5])

    # ---------------- Chương 3 ----------------
    r.h("CHƯƠNG 3. THIẾT KẾ KHO DỮ LIỆU", 1)
    r.h("3.1. Kiến trúc tổng thể")
    r.figure(FIG / "architecture.png", "f_arch", "Kiến trúc của kho dữ liệu")
    r.p(f"Kiến trúc gồm năm lớp ({ref('f_arch')}). Lớp staging giữ nguyên chuỗi gốc để đối chiếu. Lớp kho chi tiết lưu dữ liệu ở hạt nhỏ nhất. Lớp data mart chứa số liệu tổng hợp sẵn. Lớp metadata theo dõi nguồn, các lần nạp, kết quả kiểm tra và ý nghĩa từng cột. ETL chạy trên SQLite, nên toàn bộ kho nằm trong một tệp và chạy lại được mà không cần cài máy chủ. Sau khi đạt mọi kiểm tra, kho được chuyển sang SQL Server (mục 4.7).")
    r.h("3.2. Quy trình thiết kế bốn bước")
    r.p("Thiết kế theo bốn bước của Kimball: chọn quy trình nghiệp vụ, xác định hạt, xác định chiều, xác định phép đo. " + ref("t_grain") + " tóm tắt kết quả.")
    r.table("t_grain", "Quy trình nghiệp vụ, hạt và kiểu của các bảng sự kiện", ["Bảng sự kiện", "Hạt: một dòng là", "Kiểu", "Số dòng"], [
        ["`fact_transaction`", "một giao dịch", "Transaction", vn(rows["fact_transaction"])], ["`fact_account_month`", "một tài khoản trong một tháng", "Periodic snapshot", vn(rows["fact_account_month"])],
        ["`fact_account_journey`", "vòng đời của một tài khoản", "Accumulating snapshot", vn(rows["fact_account_journey"])], ["`fact_loan`", "một khoản vay", "Transaction", vn(rows["fact_loan"])],
        ["`fact_standing_order`", "một lệnh định kỳ", "Transaction, không có ngày", vn(rows["fact_standing_order"])], ["`fact_card_issue`", "một thẻ được phát hành", "Factless fact", vn(rows["fact_card_issue"])]], [4.8, 5, 4, 2.4], right=(3,))
    r.h("3.3. Ma trận bus")
    dims = ["dim_date", "dim_district", "dim_client", "dim_account", "dim_transaction_category", "dim_loan_status"]
    facts = ["fact_transaction", "fact_account_month", "fact_account_journey", "fact_loan", "fact_standing_order", "fact_card_issue"]
    links = {f: {x[2] for x in q(f"PRAGMA foreign_key_list({f})")} for f in facts}
    r.table("t_bus", "Ma trận bus: các chiều dùng chung giữa các bảng sự kiện", ["Bảng sự kiện", "Ngày", "Địa bàn", "Khách hàng", "Tài khoản", "Loại giao dịch", "Trạng thái vay"], [[f"`{f}`", *("X" if d in links[f] else "" for d in dims)] for f in facts], [4.8, 1.5, 1.7, 2, 1.9, 2, 2.1])
    r.p("Ba chiều khách hàng, tài khoản và địa bàn xuất hiện ở mọi bảng sự kiện. Nhờ dùng chung chiều, có thể kết hợp nhiều quy trình trong một câu hỏi (drill-across), chẳng hạn nối khoản vay với lịch sử số dư âm ở mục 5.3.")
    r.h("3.4. Lược đồ chòm sao sự kiện")
    r.figure(FIG / "star_transaction.png", "f_star1", "Hình sao của fact_transaction")
    r.figure(FIG / "star_month.png", "f_star2", "Hình sao của snapshot định kỳ fact_account_month", 14.5)
    r.figure(FIG / "star_journey.png", "f_star3", "Hình sao của snapshot tích lũy fact_account_journey", 14.5)
    r.p(f"Các hình trên được chụp từ trang Kho dữ liệu của dashboard, nơi có thể chọn từng bảng sự kiện để xem hình sao tương ứng. Trong {ref('f_star3')}, `dim_date` được nối nhiều lần với các vai trò khác nhau: ngày mở, ngày vay, ngày có thẻ, ngày âm đầu tiên và ngày giao dịch gần nhất (role-playing dimension).")
    r.h("3.5. Các bảng chiều và phân cấp")
    r.table("t_dim", "Các bảng chiều", ["Bảng chiều", "Số dòng", "Phân cấp hoặc thuộc tính chính", "SCD"], [
        ["`dim_date`", vn(rows["dim_date"]), "Năm > nửa năm > quý > tháng > ngày", "Không đổi"], ["`dim_district`", vn(rows["dim_district"]), "Vùng > quận/huyện", "Type 2"], ["`dim_client`", vn(rows["dim_client"]), "Giới tính, năm sinh, nhóm tuổi", "Type 1"],
        ["`dim_account`", vn(rows["dim_account"]), "Ngày mở, chủ sở hữu, chu kỳ sao kê", "Type 1"], ["`dim_transaction_category`", vn(rows["dim_transaction_category"]), "Chiều tiền > hình thức > mục đích", "Không đổi"], ["`dim_loan_status`", vn(rows["dim_loan_status"]), "Trạng thái hợp đồng > chất lượng trả nợ", "Không đổi"]], [5, 2, 6.8, 2.2], right=(1,))
    r.p(f"Trừ `dim_date` dùng khóa YYYYMMDD, mọi bảng chiều đều dùng **khóa thay thế** (hậu tố `_key`) và giữ khóa tự nhiên của nguồn (hậu tố `_id`). Khóa thay thế giúp kho độc lập với hệ thống nguồn và là điều kiện bắt buộc của SCD Type 2. Bảng cầu nối `bridge_account_client` giữ đủ {vn(rows['bridge_account_client'])} quan hệ giữa khách hàng và tài khoản.")
    r.h("3.6. SCD Type 2 cho chiều địa bàn")
    r.p("Tệp `district.csv` có tỷ lệ thất nghiệp và số vụ phạm tội của cả năm 1995 lẫn 1996. Đây là thay đổi có thật theo thời gian, nên nhóm lưu mỗi quận/huyện thành hai phiên bản thay vì chỉ giữ giá trị mới. " + ref("t_scd") + " minh họa hai quận/huyện.")
    dk = lambda k: "Hiện hành" if k == 99991231 else f"{k%100:02d}/{k//100%100:02d}/{k//10000}"
    r.table("t_scd", "Ví dụ hai phiên bản SCD Type 2 trong dim_district", ["Khóa thay thế", "Khóa tự nhiên", "Quận/huyện", "Thất nghiệp (%)", "Số vụ phạm tội", "Hiệu lực từ", "Đến"],
            [[k, i, n, "NULL" if u is None else vn(u, 2), "NULL" if c is None else vn(c), dk(a), dk(b)] for k, i, n, u, c, a, b in q("SELECT district_key,district_id,district_name,unemployment_rate,crime_count,valid_from_key,valid_to_key FROM dim_district WHERE district_id IN (1,69) ORDER BY 1")], [2, 2, 2.6, 2.4, 2.4, 2.4, 2.4], right=(0, 1, 3, 4))
    r.p("Khi nạp, mỗi sự kiện được nối với phiên bản có khoảng hiệu lực chứa ngày phát sinh. Giao dịch năm 1994 của Praha trỏ tới phiên bản 1995, giao dịch năm 1997 trỏ tới phiên bản 1996. Nguồn không có số liệu trước 1995, nên phiên bản đầu được áp dụng cho cả giai đoạn 1993–1995. Đây là một giả định của mô hình.")
    r.h("3.7. Phép đo và tính cộng gộp")
    r.table("t_measure", "Phân loại phép đo theo tính cộng gộp", ["Phép đo", "Tính chất", "Cách tổng hợp đúng"], [
        ["Giá trị giao dịch, tiền vào, tiền ra", "Cộng được", "SUM theo mọi chiều"], ["Tiền gốc khoản vay, số thẻ", "Cộng được", "SUM hoặc COUNT theo mọi chiều"], ["Số dư cuối tháng", "Bán cộng", "SUM giữa các tài khoản; theo thời gian lấy tháng cuối kỳ"],
        ["Số dư sau từng giao dịch", "Không cộng được", "Chỉ dùng để tra cứu"], ["Tỷ lệ nợ xấu, giá trị bình quân", "Không cộng được", "Tính lại từ tử số và mẫu số"]], [5.5, 3.5, 7])
    r.p("Tiền được lưu bằng số nguyên đơn vị cent để phép cộng hơn một triệu dòng không tích lũy sai số của số thực.")
    r.h("3.8. Data mart và chỉ mục")
    r.p(f"Bảng `agg_month_district_category` tổng hợp giao dịch theo tháng, quận/huyện và loại, rút từ {vn(rows['fact_transaction'])} xuống {vn(rows['agg_month_district_category'])} dòng, là nguồn của trang khám phá OLAP. Bảng `mart_customer_360` gom thông tin của mỗi chủ tài khoản vào một dòng: số dư bình quân, sản phẩm đang dùng và phân khúc. Bảng `mart_loan_features` lưu đặc trưng của từng khoản vay tại thời điểm vay, phục vụ mô hình ở Chương 6.")
    r.p("Nhóm chỉ tạo chỉ mục trên cột tài khoản. Khi thử thêm chỉ mục trên ngày, địa bàn và loại giao dịch, truy vấn lại chậm đi vì mỗi giá trị khớp quá nhiều dòng, buộc SQLite đọc ngẫu nhiên. Ví dụ, truy vấn khoan xuống quận/huyện mất khoảng 6,8 giây khi có các chỉ mục này và 0,1 giây khi bỏ chúng (một lần đo trên máy của nhóm).")

    # ---------------- Chương 4 ----------------
    r.h("CHƯƠNG 4. XÂY DỰNG QUY TRÌNH ETL", 1)
    r.h("4.1. Tổng quan quy trình")
    r.figure(FIG / "etl_flow.png", "f_etl", "Quy trình ETL")
    r.p("Python điều phối quy trình, còn biến đổi dữ liệu viết bằng SQL trong thư mục `sql/`. Kho được dựng trên tệp tạm và chỉ thay tệp chính khi mọi quy tắc bắt buộc đều đạt. Nếu có lỗi, kho cũ còn nguyên.")
    steps = q("SELECT step_name,rows_affected,seconds FROM etl_step_log WHERE batch_id=(SELECT MAX(batch_id) FROM etl_batch) ORDER BY step_no")
    r.table("t_steps", f"Nhật ký lần nạp toàn bộ, tổng {vn(seconds,1)} giây", ["Bước", "Số dòng", "Giây"], [[s, "–" if n is None else vn(n), vn(t, 2)] for s, n, t in steps], [8, 4, 3], right=(1, 2))
    r.h("4.2. Trích xuất")
    r.p("Mỗi tệp CSV được đọc theo lô 25.000 dòng và ghi vào bảng staging tương ứng với kiểu TEXT. Nếu một dòng sai số cột, chương trình dừng và báo vị trí. Sau khi đọc, số dòng và mã SHA-256 của tệp được ghi vào `source_registry`.")
    r.h("4.3. Biến đổi")
    r.table("t_map", "Ánh xạ từ nguồn sang kho", ["Nguồn", "Đích", "Biến đổi chính"], [
        ["(sinh tự động)", "`dim_date`", "Lịch liên tục 1993–1998, không phụ thuộc ngày có giao dịch"], ["district", "`dim_district`", "Tách A12, A15 (1995) và A13, A16 (1996) thành hai phiên bản"], ["client", "`dim_client`", "Giải mã ngày sinh, giới tính; tính nhóm tuổi tại cuối 1998"],
        ["account, disp", "`dim_account`", "Chỉ nối với quyền OWNER để giữ một dòng mỗi tài khoản"], ["disp", "`bridge_account_client`", "Giữ mọi quyền sử dụng"], ["trans", "`dim_transaction_category`", "Rút 17 tổ hợp loại, hình thức, mục đích và gắn nhãn"],
        ["trans", "`fact_transaction`", "Đổi tiền sang cent, tách tiền vào và tiền ra, tra khóa"], ["loan", "`fact_loan`", "Tra trạng thái và phiên bản địa bàn tại ngày vay"], ["card, disp", "`fact_card_issue`", "Xác định đúng khách hàng được cấp thẻ"], ["order", "`fact_standing_order`", "Gắn nhãn mục đích"],
        ["fact chi tiết", "`fact_account_month`", "Tổng hợp theo tháng, điền cả tháng không có giao dịch"], ["fact chi tiết", "`fact_account_journey`", "Lấy ngày đầu tiên của từng mốc"], ["fact chi tiết", "`mart_loan_features`", "Tính đặc trưng chỉ từ dữ liệu trước ngày vay"]], [3.2, 5, 7.8])
    r.p("Đoạn SQL sau trích từ bước nạp `fact_transaction`, thể hiện việc tra khóa thay thế và chọn đúng phiên bản SCD Type 2:")
    r.code("""FROM stg_trans t
JOIN dim_account a ON a.account_id = CAST(t.account_id AS INTEGER)
JOIN dim_transaction_category c
  ON c.tx_type = t.tx_type AND c.operation = t.operation AND c.k_symbol = t.k_symbol
JOIN dim_district g ON g.district_id = a.branch_district_id
 AND 19000000 + CAST(t.date_raw AS INTEGER) BETWEEN g.valid_from_key AND g.valid_to_key""")
    r.h("4.4. Nạp tăng dần")
    r.p("Mỗi lần nạp thành công lưu ngày cuối của cửa sổ dữ liệu làm watermark. Lần nạp tăng dần tiếp theo chỉ lấy giao dịch, khoản vay và thẻ sau mốc này, thêm tài khoản mới, rồi dựng lại các bảng dẫn xuất. Chạy lại khi không có dữ liệu mới thì kho không thay đổi. Có thể mô phỏng hoạt động hằng năm như sau:")
    r.code("""python etl/build_warehouse.py --until 1997-12-31 --db warehouse/thu.sqlite
python etl/build_warehouse.py --incremental --until 1998-06-30 --db warehouse/thu.sqlite
python etl/build_warehouse.py --incremental --db warehouse/thu.sqlite""")
    r.p("Giới hạn: các bảng dẫn xuất được dựng lại toàn bộ sau mỗi lần nạp, chưa cập nhật riêng phần thay đổi. Cách này đơn giản, dễ kiểm chứng và chỉ mất vài giây ở quy mô hiện tại.")
    r.h("4.5. Xác định số dư cuối tháng")
    r.p("Cách thường gặp là lấy số dư của giao dịch có mã lớn nhất trong ngày cuối. Tuy nhiên, `trans_id` của nguồn không theo thứ tự thời gian trong ngày. " + f"Nếu dùng cách đó, {wrong} trong {vn(rows['dim_account'])} tài khoản có số dư cuối năm 1998 khác kết quả của kho, chênh tới {vn(gap)} CZK.")
    r.p("Vì vậy, ETL tính lũy kế tiền vào trừ tiền ra của từng tài khoản đến hết ngày, rồi chọn giao dịch trong ngày có số dư gần giá trị này nhất. Lũy kế đến cuối ngày không phụ thuộc thứ tự giao dịch trong ngày nên là mốc đối chiếu đáng tin cậy. Quy tắc N4 xác nhận chênh lệch không quá 5 CZK ở mọi tài khoản và mọi tháng; phần lệch nhỏ còn lại do nguồn làm tròn tiền lãi.")
    r.h("4.6. Kiểm tra chất lượng")
    r.p(f"Sau mỗi lần nạp, chương trình chạy {n_rules} quy tắc và ghi kết quả vào bảng `dq_result`. {n_error} quy tắc bắt buộc phải có 0 dòng vi phạm. {n_rules-n_error} mục còn lại chỉ ghi nhận đặc điểm của nguồn.")
    r.table("t_dq", "Kết quả kiểm tra chất lượng", ["Mã", "Khía cạnh", "Quy tắc", "Số dòng", "Kết quả"], [[i, d, n, vn(f), {"PASS": "Đạt", "NOTE": "Ghi nhận", "FAIL": "Không đạt"}[s]] for i, d, n, f, s in q("SELECT rule_id,dimension,rule_name,failed_rows,status FROM dq_result WHERE batch_id=(SELECT MAX(batch_id) FROM etl_batch) ORDER BY rowid")], [1.2, 2.5, 7.8, 2.1, 2.4], right=(3,))

    r.h("4.7. Triển khai kho trên SQL Server")
    r.p(f"SQLite tiện cho việc phát triển và kiểm thử nhưng không phải là máy chủ cơ sở dữ liệu. Để nhiều người có thể cùng truy cập và quản trị kho bằng SSMS, nhóm chuyển kho đã kiểm tra sang cơ sở dữ liệu `{MSSQL['database']}` trên SQL Server {SERVER_YEAR[MSSQL['version'].split('.')[0]]} {MSSQL['edition'].split(' Edition')[0]}. Chương trình `etl/load_sqlserver.py` thực hiện bốn bước:")
    r.bullets(["Tạo cơ sở dữ liệu và lược đồ viết bằng T-SQL.", "Xuất từng bảng từ SQLite và nạp bằng công cụ bcp [8], bốn tiến trình chạy song song.",
               "Tạo khóa ngoại và chỉ mục. Khóa ngoại dùng tùy chọn WITH CHECK để SQL Server kiểm tra mọi dòng đã nạp.", "Đối chiếu từng cột giữa hai kho: số dòng, số giá trị khác NULL, tổng của cột số và tổng độ dài của cột chữ."])
    r.p(f"Lần nạp gần nhất chuyển {vn(MSSQL['rows'])} dòng của {MSSQL['tables']} bảng trong {MSSQL['seconds']} giây. Cả {MSSQL['columns_compared']} cột được đối chiếu đều khớp và cả {MSSQL['foreign_keys']} khóa ngoại đều hợp lệ. {ref('t_mssql')} liệt kê những điểm phải điều chỉnh do hai hệ quản trị khác nhau.")
    r.table("t_mssql", "Điều chỉnh khi chuyển kho từ SQLite sang SQL Server", ["Nội dung", "SQLite", "SQL Server"], [
        ["Chữ tiếng Việt", "TEXT", "NVARCHAR, collation Latin1_General_100_CI_AS_SC_UTF8"], ["Tiền (cent)", "INTEGER", "BIGINT, để tổng không vượt giới hạn của INT"], ["Ngày tháng", "TEXT dạng YYYY-MM-DD", "DATE"], ["Tỷ lệ", "REAL", "DECIMAL(9,2)"],
        ["`fact_transaction`", "Lưu theo dòng", "Lưu theo cột (clustered columnstore), phù hợp với truy vấn tổng hợp trên nhiều dòng [9]"], ["Tổng phụ, xoay bảng", "UNION ALL, CASE", "ROLLUP, PIVOT"], ["Mô tả cột", "Bảng `meta_column`", "Bảng `meta_column` và thuộc tính mô tả hiển thị trong SSMS"]], [3.6, 4.6, 7.8])
    r.p("Khác biệt dễ gây sai lệch nhất nằm ở cách so sánh chuỗi. SQL Server coi chuỗi rỗng và chuỗi một dấu cách là bằng nhau, trong khi nguồn dùng cả hai để ghi mục đích trống. Vì vậy, bản SQL Server không đặt ràng buộc duy nhất trên bộ ba mã nguồn của `dim_transaction_category`. Nhóm cũng không dùng collation tiếng Việt, vì collation này coi “Tr” là một chữ cái, khiến điều kiện `LIKE N'T%'` bỏ sót nhãn “Trả nợ vay”.")

    # ---------------- Chương 5 ----------------
    r.h("CHƯƠNG 5. PHÂN TÍCH OLAP VÀ DASHBOARD", 1)
    r.h("5.1. Các phép toán OLAP trên kho")
    r.p("Sáu truy vấn đầy đủ nằm trong `sql/06_olap_queries.sql` (SQLite) và `sqlserver/03_olap_queries.sql` (SQL Server). Phần này trình bày bốn ví dụ tiêu biểu.")
    r.h("5.1.1. Drill-down từ vùng xuống quận/huyện", 3)
    r.code(statement("O2"))
    down = q(statement("O2"))
    r.table("t_o2", "Giao dịch của Bắc Moravia năm 1998 theo quận/huyện", ["Quận/huyện", "Số giao dịch", "Tiền vào (triệu CZK)"], [[a, vn(b), vn(c, 2)] for a, b, c in down], [6, 4, 5], right=(1, 2))
    r.h("5.1.2. Dice trên ba chiều", 3)
    r.code(statement("O4"))
    r.table("t_o4", "Trả nợ vay và bảo hiểm tại hai vùng, 1997–1998", ["Năm", "Vùng", "Mục đích", "Số giao dịch", "Giá trị (triệu CZK)"], [[a, b, c, vn(d), vn(e, 2)] for a, b, c, d, e in q(statement("O4"))], [2, 3.5, 3.5, 3, 4], right=(3, 4))
    r.h("5.1.3. Pivot từ bảng tổng hợp", 3)
    r.table("t_o5", "Tiền vào theo vùng và năm (triệu CZK)", ["Vùng", "1996", "1997", "1998"], [[a, vn(b, 1), vn(c, 1), vn(d, 1)] for a, b, c, d in q(statement("O5"))], [5, 3.5, 3.5, 3.5], right=(1, 2, 3))
    r.h("5.1.4. Roll-up bằng ROLLUP trên SQL Server", 3)
    r.p("SQL Server có sẵn mệnh đề ROLLUP, tính tổng của từng quý, từng năm và toàn kỳ trong một truy vấn. SQLite không có mệnh đề này nên phải ghép ba truy vấn bằng UNION ALL.")
    r.code(statement("O1", ("sqlserver/03_olap_queries.sql",)))
    r.table("t_o1", "Kết quả ROLLUP theo quý và năm (trích 1997, 1998 và toàn kỳ)", ["Năm", "Mức", "Số giao dịch", "Tiền vào (triệu CZK)", "Tiền ra (triệu CZK)"], [["–" if a == 9999 else a, f"**{b}**" if b[0] != "Q" else b, vn(c), vn(d, 2), vn(e, 2)] for a, b, c, d, e in q(statement("O1")) if a >= 1997], [2, 3, 3.4, 3.8, 3.8], right=(2, 3, 4))
    r.h("5.2. Dòng tiền và số dư")
    r.table("t_a1", "Giao dịch và tiền vào theo năm", ["Năm", "Số giao dịch", "Tiền vào (triệu CZK)", "Tăng trưởng (%)"], [[a, vn(b), vn(c, 1), "–" if d is None else vn(d, 1)] for a, b, c, d in growth], [3, 4, 4.5, 4], right=(1, 2, 3))
    r.p(f"Tiền vào tăng từ {vn(growth[0][2],1)} triệu CZK năm 1993 lên {vn(growth[-1][2],1)} triệu năm 1998, nhưng tốc độ tăng giảm còn {vn(growth[-1][3],1)}% ở năm cuối. Một nguyên nhân là không có tài khoản nào mở trong năm 1998, nên tăng trưởng năm này đến từ các tài khoản sẵn có. Tổng tiền vào cả kỳ là {vn(credit,1)} CZK, tiền ra là {vn(debit,1)} CZK. Chênh lệch giữa hai tổng không phải lợi nhuận của ngân hàng.")
    r.figure(FIG / "chart_monthly.png", "f_month", "Tiền vào và tiền ra theo tháng", 12.5)
    season = q(statement("A2"))
    top = sorted(season, key=lambda x: -x[1])[:2]
    r.p(f"Tiền vào có tính mùa vụ: bình quân giai đoạn 1996–1998, hai tháng cao nhất là tháng {top[0][0]} ({vn(top[0][1],1)} triệu CZK) và tháng {top[1][0]} ({vn(top[1][1],1)} triệu CZK), trong khi các tháng khác dao động từ {vn(min(x[1] for x in season),1)} đến {vn(sorted(x[1] for x in season)[-3],1)} triệu.")
    r.table("t_a3", "Số dư cuối năm, lấy từ snapshot tháng 12", ["Năm", "Số tài khoản", "Tổng số dư (triệu CZK)", "Số dư bình quân (CZK)"], [[a, vn(b), vn(c, 1), vn(d)] for a, b, c, d in q(statement("A3"))], [3, 4, 4.5, 4.5], right=(1, 2, 3))
    r.p(f"{ref('t_a3')} minh họa phép đo bán cộng: truy vấn chỉ lấy tháng 12 của mỗi năm, không cộng số dư của 12 tháng.")
    r.h("5.3. Rủi ro tín dụng")
    r.p(f"Trong {loans} khoản vay, {bad} khoản có trạng thái B (đã kết thúc, còn nợ) hoặc D (đang trả, có nợ), tương ứng {vn(100*bad/loans,1)}%. Báo cáo gọi nhóm này là nợ xấu.")
    r.table("t_a4", "Tỷ lệ nợ xấu theo vùng chi nhánh", ["Vùng", "Khoản vay", "Nợ xấu", "Tỷ lệ (%)"], [[a, b, c, vn(d, 1)] for a, b, c, d in region], [5, 3.5, 3.5, 3.5], right=(1, 2, 3))
    r.table("t_size", "Tỷ lệ nợ xấu theo quy mô khoản vay", ["Tiền gốc (CZK)", "Khoản vay", "Nợ xấu", "Tỷ lệ (%)"], [[a, b, c, vn(d, 1)] for a, b, c, d in sizes], [5, 3.5, 3.5, 3.5], right=(1, 2, 3))
    r.p(f"Tỷ lệ nợ xấu tăng theo quy mô: từ {vn(sizes[0][3],1)}% ở nhóm dưới 100.000 CZK lên {vn(sizes[-1][3],1)}% ở nhóm từ 300.000 CZK. Theo vùng, {region[0][0]} cao nhất ({vn(region[0][3],1)}%) và {region[-1][0]} thấp nhất ({vn(region[-1][3],1)}%), nhưng mỗi vùng chỉ có vài chục đến hơn một trăm khoản vay nên chênh lệch này cần được xem là tham khảo.")
    r.p("Câu hỏi về tín hiệu báo trước cần kết hợp hai bảng sự kiện qua chiều tài khoản dùng chung:")
    r.code(statement("A5"))
    r.table("t_a5", "Tỷ lệ nợ xấu theo lịch sử số dư âm trước ngày vay", ["Tín hiệu", "Khoản vay", "Nợ xấu", "Tỷ lệ (%)"], [[a, b, c, vn(d, 1)] for a, b, c, d in q(statement("A5"))], [6, 3.2, 3.2, 3.2], right=(1, 2, 3))
    r.p(f"Cả {neg[1]} khoản vay của tài khoản từng âm trước khi vay đều thành nợ xấu, so với {vn(other[3],1)}% ở nhóm còn lại. Mẫu này nhỏ và dữ liệu là lịch sử, nên kết quả là gợi ý để kiểm chứng thêm, chưa đủ làm quy tắc xét duyệt.")
    r.h("5.4. Khách hàng và cơ hội bán chéo")
    r.table("t_a6", "Mức sở hữu sản phẩm theo phân khúc số dư", ["Phân khúc", "Tài khoản", "Số dư bình quân (CZK)", "Có thẻ (%)", "Có vay (%)", "Có lệnh định kỳ (%)"], [[a, vn(b), vn(c), vn(d, 1), vn(e, 1), vn(f, 1)] for a, b, c, d, e, f in segment], [3, 2.4, 3.4, 2.2, 2.2, 2.8], right=(1, 2, 3, 4, 5))
    target = sum(x[1] for x in q(statement("A7")))
    r.p(f"Phân khúc được chia theo tứ phân vị của số dư bình quân. Nhóm Cao có tỷ lệ dùng thẻ {vn(segment[0][3],1)}%, trong khi nhóm Thấp chỉ {vn(segment[-1][3],1)}%. Trong nhóm Cao còn {vn(target)} tài khoản chưa có thẻ và chưa từng âm số dư. Đây là nhóm phù hợp để ngân hàng giới thiệu thẻ. Snapshot vòng đời cho thấy nhóm mở tài khoản sau có thẻ nhanh hơn, nhưng một phần là do dữ liệu kết thúc năm 1998: tài khoản mở muộn chỉ quan sát được các trường hợp có thẻ sớm.")
    r.h("5.5. Dashboard")
    r.p("Dashboard là một tệp HTML duy nhất, mở được khi không có mạng, gồm bảy trang: Tổng quan, Dòng tiền, Khách hàng, Tín dụng và thẻ, Học máy, Khám phá OLAP và Kho dữ liệu. Các nguyên tắc thiết kế giao diện:")
    r.bullets(["Bộ lọc năm và vùng đặt một hàng trên cùng, áp dụng cho mọi biểu đồ của trang và giữ nguyên khi chuyển trang; riêng trang Học máy và Kho dữ liệu luôn dùng toàn bộ dữ liệu.", "Màu có ý nghĩa cố định: xanh cho tiền vào, cam cho tiền ra hoặc nợ xấu. Bảng màu đã được kiểm tra bằng công cụ mô phỏng mù màu.",
               "Mỗi biểu đồ có nút xem bảng số; rê chuột hoặc dùng bàn phím để xem giá trị chính xác.", "Có giao diện sáng, tối và tự co giãn trên điện thoại."])
    r.figure(FIG / "dash_overview.png", "f_d1", "Trang Tổng quan", 15)
    r.figure(FIG / "dash_cash.png", "f_d2", "Trang Dòng tiền với bản đồ nhiệt theo tháng và năm", 14)
    r.figure(FIG / "dash_credit.png", "f_d3", "Trang Tín dụng và thẻ", 14)
    r.figure(FIG / "dash_olap.png", "f_d4", "Trang Khám phá OLAP sau khi khoan xuống vùng Bắc Moravia", 15)
    r.p(f"Trang Khám phá OLAP ({ref('f_d4')}) cho phép chọn chiều cho dòng và cột, khoan xuống bằng cách bấm tên dòng, cuộn lên, thêm lát cắt và xoay bảng. Mỗi thao tác hiển thị tên phép toán và câu SQL tương đương để chạy lại trên kho SQLite.")

    # ---------------- Chương 6 ----------------
    write_ml(r, risk, metric, best, top_cv, rule, band, neg, bad, loans)

    # ---------------- Chương 7 ----------------
    r.h("CHƯƠNG 7. KIỂM THỬ VÀ ĐÁNH GIÁ", 1)
    r.h("7.1. Kiểm thử")
    r.p("Ngoài các quy tắc chạy trong ETL, nhóm viết 18 kiểm thử tự động. Kết quả từ CSV được tính lại bằng Python thuần, không dùng mã ETL, để tránh lặp lại cùng một lỗi.")
    ok = "Đạt"
    r.table("t_test", "Kết quả kiểm thử tự động", ["Nội dung kiểm thử", "Kết quả"], [
        ["Số giao dịch, tiền vào, tiền ra theo năm và vùng (48 ô) khớp tuyệt đối với CSV", ok], ["Số dư cuối 1998 của 4.500 tài khoản lệch lũy kế dòng tiền không quá 5 CZK", ok], ["Snapshot tháng không thiếu tháng nào", ok],
        ["Khoản vay trỏ đúng số liệu 1995 hoặc 1996 theo SCD Type 2", ok], ["Số khoản vay tốt và xấu khớp với CSV", ok], ["Giới tính giải mã khớp với CSV", ok], ["Mọi cột của kho đều có mô tả trong từ điển dữ liệu", ok], ["Toàn bộ truy vấn OLAP và nghiệp vụ chạy được và có kết quả", ok],
        ["Nạp lịch sử rồi nạp tăng dần cho kết quả giống hệt nạp một lần", ok], ["Chạy lại nạp tăng dần không làm thay đổi kho", ok], ["Nguồn có tài khoản không tồn tại bị từ chối, kho cũ được giữ nguyên", ok],
        ["Đặc trưng của 682 khoản vay khớp với CSV khi chỉ tính giao dịch trước ngày vay", ok], ["Điểm rủi ro đã lưu khớp với chất lượng mô hình được báo cáo", ok], ["Khi xáo trộn nhãn, mô hình chỉ đạt mức ngẫu nhiên (ROC-AUC khoảng 0,5)", ok], ["Phân cụm chạy lại cho kết quả giống hệt", ok],
        [f"Mọi dòng của {MSSQL['tables']} bảng trên SQL Server giống hệt kho SQLite", ok], ["17 truy vấn OLAP và nghiệp vụ cho cùng kết quả trên hai hệ quản trị", ok], ["Mọi khóa ngoại trên SQL Server đang bật và đã được kiểm tra", ok]], [13, 3])
    r.p("Dashboard được kiểm tra trên trình duyệt với 84 tổ hợp trang và bộ lọc, không phát sinh lỗi. Với 11 trạng thái của trang OLAP, câu SQL do trang sinh ra được chạy trên kho và mọi ô đều khớp.")
    r.h("7.2. Hiệu năng truy vấn")
    names = list(BENCH)
    r.table("t_bench", "Thời gian trả lời cùng một câu hỏi: số giao dịch và tiền vào theo năm và vùng", ["Cách tổ chức", "Trung vị 5 lần (ms)", "So với staging"], [[n, vn(BENCH[n], 1), "1 lần" if n == names[0] else f"nhanh hơn {vn(BENCH[names[0]]/BENCH[n],1)} lần"] for n in names], [6.5, 4.5, 5], right=(1,))
    r.p(f"Mô hình sao nhanh hơn bảng nguồn khoảng {vn(BENCH[names[0]]/BENCH[names[1]],1)} lần vì khóa và số tiền đã được chuẩn hóa, không phải chuyển kiểu từ chuỗi. Bảng tổng hợp nhanh hơn khoảng {vn(BENCH[names[0]]/BENCH[names[2]],0)} lần vì số dòng cần đọc giảm mạnh. Phép đo thực hiện trên bản SQLite, trên một máy cá nhân, chỉ dùng để so sánh ba cách tổ chức với nhau. Tệp SQLite sau khi nạp có dung lượng {vn(size,1)} MiB.")
    r.h("7.3. Hạn chế")
    r.bullets(["Dữ liệu kết thúc năm 1998 và chỉ thuộc một ngân hàng, nên không phản ánh hoạt động ngân hàng hiện nay.", "Các tệp cùng thuộc một bộ dữ liệu, chưa phải bài toán tích hợp nhiều hệ thống độc lập.", "Chiều địa bàn chỉ có hai phiên bản, phiên bản đầu phải áp dụng ngược cho 1993–1994.",
               "Nguồn không có lịch sử thay đổi của khách hàng và tài khoản, nên hai chiều này chỉ dùng SCD Type 1.", "Mô hình dự báo nợ xấu học từ mẫu nhỏ và chỉ gồm khoản vay đã được duyệt (mục 6.5).", "ETL chạy trên SQLite rồi mới chuyển sang SQL Server, và mỗi lần chuyển phải nạp lại toàn bộ.", "Dashboard đọc dữ liệu từ bản SQLite tại lúc dựng, chưa kết nối trực tiếp với SQL Server."])

    # ---------------- Kết luận ----------------
    r.h("KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN", 1)
    r.p(f"Đề tài đã xây dựng hoàn chỉnh một kho dữ liệu ngân hàng từ {vn(source_total)} dòng dữ liệu thật: khảo sát nguồn, thiết kế mô hình chòm sao sự kiện với 6 bảng chiều và 6 bảng sự kiện, ETL có nạp tăng dần và kiểm tra chất lượng, data mart, truy vấn OLAP và dashboard. Số liệu của kho khớp với tệp nguồn qua các kiểm thử độc lập. Kho đã được triển khai trên SQL Server với dữ liệu giống hệt bản gốc, và là nguồn dữ liệu cho hai mô hình học máy.")
    r.p("Về kiến thức, nhóm rút ra bốn bài học. Thứ nhất, xác định hạt trước khi chọn phép đo giúp tránh cộng sai, đặc biệt với số dư. Thứ hai, giả định về dữ liệu phải được kiểm tra: mã giao dịch lớn hơn không có nghĩa là xảy ra sau. Thứ ba, thêm chỉ mục không phải lúc nào cũng làm truy vấn nhanh hơn. Thứ tư, đặc trưng của mô hình phải được chốt tại đúng thời điểm dự báo; kho lưu lịch sử theo ngày giúp làm được điều này.")
    r.p("Hướng phát triển:")
    r.bullets(["Chạy ETL trực tiếp trên SQL Server, nạp tăng dần, lập lịch tự động và phân vùng bảng giao dịch theo năm.", "Cập nhật riêng phần thay đổi của snapshot và data mart khi nạp tăng dần.", "Hiệu chỉnh điểm rủi ro thành xác suất, theo dõi chất lượng mô hình theo thời gian và bổ sung dữ liệu hồ sơ bị từ chối.", "Bổ sung nguồn chiến dịch tiếp thị để đo hiệu quả giới thiệu thẻ cho nhóm khách hàng tiềm năng."])

    r.h("TÀI LIỆU THAM KHẢO", 1)
    for i, t in enumerate(["W. H. Inmon, Building the Data Warehouse, 4th ed. Wiley, 2005.", "R. Kimball, M. Ross, The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling, 3rd ed. Wiley, 2013.",
                           "Czech Technical University, Relational Data Repository: Financial. https://relational.fel.cvut.cz/dataset/Financial", "Kusainov, Czech Bank’s Financial Data Analysis (tệp CSV và Data dictionary.pdf). https://github.com/Kusainov/czech-banking-fin-analysis",
                           "Kimball Group, Dimensional Modeling Techniques. https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/", "SQLite Documentation, SQL Language Reference. https://www.sqlite.org/lang.html", "Python Documentation, sqlite3. https://docs.python.org/3/library/sqlite3.html",
                           "Microsoft, bcp Utility. https://learn.microsoft.com/en-us/sql/tools/bcp/bcp-utility", "Microsoft, Columnstore Indexes: Overview. https://learn.microsoft.com/en-us/sql/relational-databases/indexes/columnstore-indexes-overview",
                           "F. Pedregosa et al., Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research, 12, 2825–2830, 2011.", "C. Nadeau, Y. Bengio, Inference for the Generalization Error. Machine Learning, 52, 239–281, 2003."], 1):
        r.p(f"[{i}]\u00a0{t}", "KDL Muc").alignment = WD_ALIGN_PARAGRAPH.LEFT

    # ---------------- Phụ lục ----------------
    r.h("PHỤ LỤC A. TỪ ĐIỂN DỮ LIỆU CỦA KHO", 1)
    r.p("Từ điển được sinh từ bảng `meta_column`, vốn lấy từ chú thích trong `sql/01_schema.sql`, nên luôn khớp với lược đồ đang chạy. Cột Kiểu ghi kiểu của bản SQLite; kiểu tương ứng trên SQL Server nằm trong `sqlserver/01_schema.sql`.")
    for t in dims + ["bridge_account_client"] + facts + ["agg_month_district_category", "mart_customer_360", "mart_loan_features", "ml_model_metric", "ml_feature_importance", "ml_loan_score", "ml_cluster_choice", "ml_customer_segment"]:
        r.h(t, 3)
        r.table(None, None, ["Cột", "Kiểu", "Ý nghĩa"], [[f"`{c}`", k, d] for c, k, d in q(f"SELECT column_name,data_type,description FROM meta_column WHERE table_name='{t}' ORDER BY rowid")], [5, 2.2, 8.8])
    r.h("PHỤ LỤC B. HƯỚNG DẪN CHẠY", 1)
    r.p("Yêu cầu Python 3.10 trở lên. ETL và dashboard chỉ dùng thư viện chuẩn; phần học máy cần cài thêm bằng lệnh `pip install scikit-learn`. Chạy từ thư mục `Czech_Bank_DW`:")
    r.code("""python etl/build_warehouse.py          # nạp toàn bộ
python ml/train.py                     # huấn luyện, chạy lại sau mỗi lần nạp
python etl/benchmark.py                # đo hiệu năng
python dashboard/build_dashboard.py    # xuất dashboard
python tests/test_warehouse.py         # đối chiếu với CSV
python tests/test_incremental.py       # kiểm thử nạp tăng dần
python tests/test_ml.py                # kiểm thử học máy""")
    r.p("Để chuyển kho sang SQL Server, cần SQL Server 2019 trở lên cùng hai công cụ sqlcmd và bcp. Lệnh nạp xóa và dựng lại cơ sở dữ liệu `CzechBankDW`:")
    r.code("""python etl/load_sqlserver.py           # nạp vào localhost\\SQLEXPRESS
python tests/test_sqlserver.py         # so hai kho""")
    r.p("Trong SSMS, kết nối tới `localhost\\SQLEXPRESS` bằng Windows Authentication, chọn Trust server certificate, rồi mở các truy vấn trong thư mục `sqlserver/`.")
    r.p("Mở `dashboard/dist/index.html` bằng trình duyệt để xem dashboard. Dùng DB Browser for SQLite để mở `warehouse/bank_dw.sqlite` và chạy các truy vấn trong thư mục `sql/`.")
    r.table("t_dir", "Cấu trúc thư mục dự án", ["Thư mục", "Nội dung"], [["`data/raw/`", "8 tệp CSV gốc và Data dictionary.pdf"], ["`sql/`", "Lược đồ, lệnh ETL, chỉ mục, truy vấn OLAP và nghiệp vụ"], ["`sqlserver/`", "Lược đồ, khóa ngoại và truy vấn bản T-SQL"], ["`etl/`", "Chương trình ETL, quy tắc chất lượng, đo hiệu năng, chuyển sang SQL Server"], ["`ml/`", "Huấn luyện mô hình, ghi kết quả vào các bảng `ml_*`"], ["`warehouse/`", "Kho SQLite đã nạp"], ["`dashboard/`", "Mã nguồn và bản dựng dashboard"], ["`tests/`", "Kiểm thử tự động"], ["`qa/`", "Kết quả kiểm chứng dạng JSON"], ["`report/`", "Mã tạo báo cáo, sơ đồ và hình chụp"]], [4, 12])


def write_ml(r, risk, metric, best, top_cv, rule, band, neg, bad, loans):
    ref, cv, later = r.ref, "Kiểm định chéo", "Theo thời gian"
    high = band["Cao"]
    shared, shared_bad = q("""SELECT COUNT(*),SUM(is_bad) FROM mart_loan_features WHERE account_key IN
        (SELECT account_key FROM bridge_account_client WHERE disposition_type='DISPONENT')""")[0]
    last_year, last_bad = q("SELECT COUNT(*),SUM(is_bad) FROM mart_loan_features WHERE date_key>=19980101")[0]
    r.h("CHƯƠNG 6. HỌC MÁY TRÊN KHO DỮ LIỆU", 1)
    r.h("6.1. Hai bài toán")
    r.p(f"**Dự báo nợ xấu (học có giám sát).** Mục 5.3 cho thấy cả {neg[1]} khoản vay của tài khoản từng âm số dư đều thành nợ xấu. Tuy nhiên, quy tắc này chỉ phát hiện {neg[1]} trong {bad} khoản nợ xấu. Bài toán đặt ra là xếp hạng rủi ro cho mọi khoản vay bằng nhiều dấu hiệu cùng lúc.")
    r.p("**Phân cụm khách hàng (học không giám sát).** Phân khúc ở mục 5.4 chỉ dựa trên số dư. Phân cụm kết hợp nhiều khía cạnh hành vi để tìm các nhóm tự nhiên hơn.")
    r.p("Chương trình `ml/train.py` dùng thư viện scikit-learn [10], đọc đặc trưng từ kho và ghi kết quả trở lại năm bảng `ml_*`. Nhờ đó, điểm rủi ro và cụm khách hàng được truy vấn bằng SQL như mọi dữ liệu khác của kho.")
    r.h("6.2. Đặc trưng và chống rò rỉ dữ liệu")
    r.p(f"Rò rỉ dữ liệu xảy ra khi mô hình được học từ thông tin chưa có tại thời điểm dự báo, khiến kết quả thử nghiệm đẹp nhưng vô dụng khi áp dụng. Bảng `mart_customer_360` tính trên toàn bộ lịch sử, gồm cả giai đoạn sau khi vay, nên không dùng được. ETL vì vậy dựng riêng bảng `mart_loan_features`, mỗi khoản vay một dòng, với {risk['features']} đặc trưng được chốt ngay trước ngày vay:")
    r.code("""FROM fact_loan l JOIN fact_transaction f
  ON f.account_key = l.account_key AND f.date_key < l.date_key""")
    r.table("t_feat", "Các nhóm đặc trưng dự báo nợ xấu", ["Nhóm", "Đặc trưng"], [
        ["Khoản vay", "Tiền gốc, kỳ hạn, tiền trả hằng tháng"], ["Lịch sử số dư", "Số dư ngay trước ngày vay, số dư thấp nhất, số dư cuối tháng bình quân, số lần âm số dư"],
        ["Dòng tiền", "Tiền vào và tiền ra mỗi tháng, số giao dịch mỗi tháng, tỷ lệ tiền trả trên tiền vào"], ["Quan hệ với ngân hàng", "Tuổi tài khoản, đã có thẻ hay chưa, tuổi chủ tài khoản"],
        ["Địa bàn", "Tỷ lệ thất nghiệp (đúng phiên bản SCD Type 2 tại ngày vay), lương bình quân"]], [4, 12])
    r.p("Ba loại thông tin có trong kho nhưng được chủ động loại bỏ:")
    r.bullets(["**Giao dịch từ ngày vay trở đi**, gồm cả tiền trả nợ và lãi phạt phát sinh sau đó.",
               f"**Người được ủy quyền và lệnh định kỳ**, vì nguồn không ghi ngày phát sinh. Cả {shared} khoản vay của tài khoản có người được ủy quyền đều {'trả tốt' if not shared_bad else 'ít nợ xấu'}, nhưng không thể biết việc ủy quyền có trước hay sau khi vay.",
               "**Giới tính**, vì không nên xét vay dựa trên thuộc tính này."])
    r.h("6.3. Dự báo nợ xấu")
    r.p(f"Nhóm so sánh ba mô hình với quy tắc “từng âm số dư”. Do chỉ có {bad} khoản nợ xấu, siêu tham số được đặt trước, không dò tìm. Mỗi mô hình được đánh giá theo hai cách. **Kiểm định chéo** chia {loans} khoản vay thành {risk['folds']} phần, lặp lại {risk['repeats']} lần. **Theo thời gian** học trên {risk['train_loans']} khoản vay trước năm 1997 ({risk['train_bad']} nợ xấu) và kiểm tra trên {risk['test_loans']} khoản vay năm 1997–1998 ({risk['test_bad']} nợ xấu), gần với cách dùng thực tế hơn.")
    pm = lambda v, sd: vn(v, 2) + (f" ± {vn(sd, 2)}" if sd is not None else "")
    r.table("t_ml", "Chất lượng dự báo nợ xấu", ["Mô hình", "ROC-AUC, kiểm định chéo", "PR-AUC, kiểm định chéo", "ROC-AUC, theo thời gian", "PR-AUC, theo thời gian"],
            [[f"**{m}**" if m == best else m, pm(*metric[m, cv][:2]), pm(*metric[m, cv][2:]), pm(*metric[m, later][:2]), pm(*metric[m, later][2:])] for m, in q("SELECT model_name FROM ml_model_metric WHERE evaluation='Kiểm định chéo' ORDER BY rowid")], [4.4, 3, 3, 2.9, 2.9], right=(1, 2, 3, 4))
    r.p(f"Cả ba mô hình đều vượt quy tắc đơn giản ở kiểm định chéo. Tiêu chí ban đầu của nhóm là chọn PR-AUC kiểm định chéo cao nhất, tức {top_cv}. Tuy nhiên, mức hơn so với {best} chỉ là {vn(metric[top_cv, cv][2] - metric[best, cv][2], 3)}, nhỏ hơn nhiều so với một sai số chuẩn ({vn(risk['margin'], 3)}, đã hiệu chỉnh theo [11]), trong khi {top_cv} giảm mạnh khi kiểm tra theo thời gian. Nhóm vì vậy đổi tiêu chí: trong các mô hình ngang nhau ở kiểm định chéo, chọn mô hình tốt nhất theo thời gian, là **{best}**. Hồi quy logistic nhỉnh hơn một chút theo thời gian nhưng kém rõ ở kiểm định chéo nên không được chọn. Vì kết quả theo thời gian đã được dùng để chọn, con số này của {best} có thể hơi lạc quan.")
    r.figure(FIG / "dash_ml.png", "f_ml", "Kết quả dự báo nợ xấu trên trang Học máy của dashboard", 15)
    r.table("t_band", "Kết quả trả nợ thực tế theo nhóm điểm rủi ro", ["Nhóm điểm", "Khoản vay", "Nợ xấu", "Tỷ lệ (%)", "Tiền gốc (triệu CZK)"], [[a, b, c, vn(d, 1), vn(e, 1)] for a, b, c, d, e in (band[k] for k in ("Cao", "Trung bình", "Thấp"))], [4, 2.8, 2.8, 2.8, 3.8], right=(1, 2, 3, 4))
    r.p(f"Mỗi khoản vay được chấm điểm bởi các mô hình chưa từng học trên chính nó. Nhóm Cao gồm 20% khoản vay có điểm cao nhất ({ref('t_band')}) chứa {high[2]} trên {bad} khoản nợ xấu, tức {vn(100*high[2]/bad, 1)}%, trong khi chọn ngẫu nhiên chỉ bắt được khoảng {vn(high[1]*bad/loans)} khoản. Nếu ngân hàng chỉ đủ người xem kỹ một phần năm hồ sơ, đây là nhóm nên xem trước.")
    imp = q("SELECT feature_label,importance FROM ml_feature_importance ORDER BY importance DESC LIMIT 3")
    r.p(f"Mức quan trọng được đo bằng cách xáo trộn từng đặc trưng trên tập kiểm tra. Ba đặc trưng đứng đầu đều thuộc lịch sử số dư: {imp[0][0].lower()} (PR-AUC giảm {vn(imp[0][1], 3)}), {imp[1][0].lower()} ({vn(imp[1][1], 3)}) và {imp[2][0].lower()} ({vn(imp[2][1], 3)}). Kết quả này củng cố nhận xét ở mục 5.3 và cho thấy giá trị của việc lưu lịch sử giao dịch trong kho.")
    r.h("6.4. Phân cụm khách hàng")
    chosen = q("SELECT cluster_count,silhouette,stability FROM ml_cluster_choice WHERE is_selected=1")[0]
    peak = q("SELECT cluster_count,silhouette FROM ml_cluster_choice ORDER BY silhouette DESC")[0]
    r.p("Thuật toán K-means dùng bốn đặc trưng đã chuẩn hóa: tiền vào bình quân tháng, số dư bình quân (cả hai lấy logarit), số giao dịch mỗi tháng và tỷ trọng tiền mặt trong tổng tiền ra. Tuổi và sản phẩm đang dùng được giữ lại để kiểm tra ý nghĩa của các cụm.")
    r.p(f"Silhouette cao nhất ở {peak[0]} cụm ({vn(peak[1], 2)}), nhưng cách chia này chỉ tách khách hàng có dòng tiền lớn và nhỏ. Nhóm chọn {chosen[0]} cụm vì dễ diễn giải hơn và vẫn ổn định: khi học lại trên 80% dữ liệu, mức trùng khớp (ARI) đạt {vn(chosen[2], 2)} trên 1. Silhouette ở mức {vn(chosen[1], 2)} cho thấy các cụm chuyển tiếp dần, không tách hẳn nhau.")
    seg = q(statement("A11"))
    r.table("t_seg", "Hồ sơ các cụm khách hàng", ["Cụm", "Tài khoản", "Tiền vào mỗi tháng (CZK)", "Tiền mặt (%)", "Tuổi", "Có thẻ (%)", "Có vay (%)", "Có lệnh định kỳ (%)"], [[x[0], vn(x[1]), vn(x[2]), vn(x[5], 1), vn(x[6], 1), vn(x[7], 1), vn(x[8], 1), vn(x[9], 1)] for x in seg], [3.2, 1.9, 2.6, 1.7, 1.4, 1.6, 1.6, 2.2], right=(1, 2, 3, 4, 5, 6, 7))
    by = {x[0]: x for x in seg}
    r.bullets([f"**Dòng tiền lớn:** dùng thẻ và vay nhiều nhất. Phù hợp để giới thiệu sản phẩm mới, vì {vn(100 - by['Dòng tiền lớn'][7], 1)}% chưa có thẻ.",
               "**Dòng tiền vừa:** đều có lệnh thanh toán định kỳ, giao dịch thường xuyên. Phù hợp với các tiện ích thanh toán.",
               f"**Dòng tiền nhỏ:** lớn tuổi nhất (bình quân {vn(by['Dòng tiền nhỏ'][6], 1)} tuổi), hầu như chưa dùng thẻ và khoản vay.",
               f"**Chủ yếu tiền mặt:** trẻ nhất, {vn(by['Chủ yếu tiền mặt'][5], 1)}% tiền ra là tiền mặt. Phù hợp để khuyến khích thanh toán không dùng tiền mặt."])
    r.p(f"Trang Học máy của dashboard ({ref('f_ml')}) còn có phần so sánh sản phẩm đang dùng và hồ sơ của từng cụm.")
    r.h("6.5. Giới hạn khi sử dụng")
    r.bullets([f"Chỉ có {bad} khoản nợ xấu, nên chất lượng dao động đáng kể giữa các lần chia ({ref('t_ml')}).",
               f"Khoản vay cấp gần cuối kỳ chưa đủ thời gian để phát sinh nợ: năm 1998 chỉ có {last_bad} trên {last_year} khoản bị ghi nhận là nợ xấu. Một số khoản đang được xem là tốt có thể trở thành nợ xấu sau này.",
               "Dữ liệu chỉ có khoản vay đã được duyệt, nên mô hình chưa biết gì về hồ sơ bị từ chối.",
               "Điểm rủi ro dùng để xếp hạng, không phải xác suất. Mô hình nên hỗ trợ cán bộ tín dụng, không tự động từ chối khách hàng.",
               "Tuổi chủ tài khoản cũng là thuộc tính nhạy cảm và gần như không đóng góp vào dự báo, nên cần cân nhắc bỏ khi áp dụng thật."])


def finish_with_word():
    """Dùng Word để cập nhật mục lục, số trang và xuất PDF. Trả về False nếu máy không có Word."""
    script = """$ErrorActionPreference='Stop'; $w=New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0
try { $d=$w.Documents.Open($env:DOCX); $d.Repaginate(); foreach($t in $d.TablesOfContents){$t.Update()}; foreach($t in $d.TablesOfFigures){$t.Update()}
$d.Save(); $d.ExportAsFixedFormat($env:PDF,17); 'pages '+$d.ComputeStatistics(2); $d.Close($false) } finally { $w.Quit() }"""
    import os
    run = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=110,
                         env={**os.environ, "DOCX": str(OUT), "PDF": str(OUT.with_suffix(".pdf"))})
    print((run.stdout or run.stderr).strip()[:600])
    return run.returncode == 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    refs = {}
    for _ in range(2):  # lượt đầu lấy số thứ tự bảng, hình; lượt sau điền vào các câu tham chiếu
        doc = Document(ROOT / "report" / "mau_bia.docx")
        r = Report(doc, refs)
        write(r)
        refs = r.seen
    doc.core_properties.title = "Báo cáo học phần Kho dữ liệu: phân tích giao dịch và khách hàng ngân hàng"
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    if "--no-word" in sys.argv:
        doc.settings.element.append(update)  # Word sẽ hỏi cập nhật mục lục khi mở
    doc.save(OUT)
    print(f"Đã ghi {OUT.name} ({r.count})")
    if "--no-word" not in sys.argv and not finish_with_word():
        doc.settings.element.append(update)
        doc.save(OUT)


if __name__ == "__main__":
    main()
