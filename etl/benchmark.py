"""So sánh cùng một câu hỏi trên ba cách tổ chức dữ liệu; ghi trung vị 5 lần chạy vào qa/benchmark.json."""
import json
import sqlite3
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# CROSS JOIN giữ thứ tự nối bắt đầu từ bảng lớn, là kế hoạch nhanh nhất cho staging, để so sánh công bằng.
QUERIES = {
    "Bảng nguồn (staging)": """
        SELECT substr(t.date_raw,1,2) y, d.a3 r, COUNT(*) n, SUM(CASE t.tx_type WHEN 'PRIJEM' THEN CAST(ROUND(t.amount*100) AS INTEGER) ELSE 0 END) c
        FROM stg_trans t CROSS JOIN stg_account a ON a.account_id=t.account_id CROSS JOIN stg_district d ON d.a1=a.district_id
        GROUP BY 1,2 ORDER BY 1,2""",
    "Mô hình sao (fact chi tiết)": """
        SELECT d.year y, g.region r, COUNT(*) n, SUM(f.credit_cents) c
        FROM fact_transaction f JOIN dim_date d USING(date_key) JOIN dim_district g ON g.district_key=f.branch_district_key
        GROUP BY 1,2 ORDER BY 1,2""",
    "Bảng tổng hợp (data mart)": """
        SELECT a.year_month/100 y, g.region r, SUM(a.tx_count) n, SUM(CASE c.direction WHEN 'Tiền vào' THEN a.amount_cents ELSE 0 END) c
        FROM agg_month_district_category a JOIN dim_district g ON g.district_id=a.district_id AND g.is_current=1
        JOIN dim_transaction_category c USING(category_key) GROUP BY 1,2 ORDER BY 1,2""",
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    db = sqlite3.connect(f"file:{(ROOT / 'warehouse' / 'bank_dw.sqlite').as_posix()}?mode=ro", uri=True)
    db.execute("PRAGMA cache_size=-256000")
    result, answers = [], []
    for name, sql in QUERIES.items():
        times = []
        for _ in range(6):  # lần đầu làm nóng bộ đệm, không tính
            begin = time.perf_counter()
            rows = db.execute(sql).fetchall()
            times.append((time.perf_counter() - begin) * 1000)
        answers.append([(int(y) % 100, *rest) for y, *rest in rows])
        result.append({"approach": name, "median_ms": round(statistics.median(times[1:]), 1)})
        print(f"{name:<32}{result[-1]['median_ms']:>10} ms")
    assert answers[0] == answers[1] == answers[2], "Ba cách phải cho cùng kết quả"
    out = {"question": "Số giao dịch và tiền vào theo năm × vùng (48 ô)", "runs": 5, "sqlite": sqlite3.sqlite_version, "results": result}
    (ROOT / "qa" / "benchmark.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
