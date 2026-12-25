"""Xuất số liệu tổng hợp từ kho ra dashboard/dist/index.html: một tệp duy nhất, mở được khi không có mạng."""

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "bank_dw.sqlite"
HERE = Path(__file__).parent
OUTPUT = HERE / "dist" / "index.html"
MONTH = "({0}/100-1993)*12+{0}%100-1"  # YYYYMM -> 0..71


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    db = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    db.execute("PRAGMA cache_size=-256000")

    def rows(sql):
        return [list(r) for r in db.execute(sql)]

    def dicts(sql):
        cur = db.execute(sql)
        names = [c[0] for c in cur.description]
        return [dict(zip(names, r)) for r in cur]

    def columns(sql):
        return [list(c) for c in zip(*db.execute(sql))]

    regions = [r[0] for r in rows("SELECT DISTINCT region_name FROM dim_district ORDER BY 1")]
    districts = rows("SELECT district_id,district_name,region_name FROM dim_district WHERE is_current=1 ORDER BY 1")
    pos = {d[0]: i for i, d in enumerate(districts)}
    assert [pos[i] for i in range(1, 78)] == list(range(77))  # chỉ số quận/huyện = district_id - 1

    if not rows("SELECT 1 FROM ml_loan_score LIMIT 1"):
        raise SystemExit("Kho chưa có kết quả học máy. Hãy chạy python ml/train.py trước.")

    tables = [r[0] for r in rows("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    descriptions = {}
    for table, column, kind, text in rows("SELECT * FROM meta_column ORDER BY rowid"):
        descriptions.setdefault(table, []).append([column, kind, text])

    data = {
        "regions": regions,
        "districts": [[name, regions.index(region)] for _, name, region in districts],
        "cats": rows("SELECT direction,operation_name,purpose_name FROM dim_transaction_category ORDER BY category_key"),
        # Khối dữ liệu OLAP: tháng × quận/huyện × loại; giá trị theo đơn vị 0,1 CZK, chính xác tuyệt đối
        "cube": columns(f"SELECT {MONTH.format('year_month')},district_id-1,category_key-1,tx_count,amount_cents/10 "
                        "FROM agg_month_district_category ORDER BY 1,2,3"),
        # Phép đo bán cộng: số tài khoản và tổng số dư cuối tháng
        "balance": columns(f"""SELECT {MONTH.format('(month_end_key/100)')},district_id-1,COUNT(*),SUM(closing_balance_cents)/100
            FROM fact_account_month JOIN dim_district ON district_key=branch_district_key GROUP BY 1,2 ORDER BY 1,2"""),
        "customers": columns(f"""SELECT {MONTH.format('(a.open_date_key/100)')},a.branch_district_id-1,c.gender='Nữ',c.birth_year,
            {MONTH.format('(j.first_card_date_key/100)')},{MONTH.format('(j.first_loan_date_key/100)')},
            m.avg_balance_cents/100,m.value_segment,m.has_order
            FROM mart_customer_360 m JOIN dim_account a USING(account_key) JOIN dim_client c ON c.client_key=m.client_key
            JOIN fact_account_journey j USING(account_key) ORDER BY a.account_id"""),
        "loans": columns(f"""SELECT {MONTH.format('(l.date_key/100)')},g.district_id-1,s.status_code,l.principal_cents/100,l.duration_months,
            COALESCE(j.first_negative_date_key<l.date_key,0) FROM fact_loan l JOIN dim_loan_status s USING(loan_status_key)
            JOIN dim_district g ON g.district_key=l.branch_district_key JOIN fact_account_journey j USING(account_key)"""),
        "loanStatus": dict(rows("SELECT status_code,status_name FROM dim_loan_status")),
        "cards": columns(f"""SELECT {MONTH.format('(k.date_key/100)')},g.district_id-1,k.card_type
            FROM fact_card_issue k JOIN dim_district g ON g.district_key=k.branch_district_key"""),
        "ml": {
            "info": json.loads((ROOT / "qa" / "ml_summary.json").read_text(encoding="utf-8")),
            "metrics": dicts("SELECT * FROM ml_model_metric ORDER BY rowid"),
            "importance": rows("SELECT feature_label,importance,importance_std FROM ml_feature_importance ORDER BY importance DESC"),
            "clusters": dicts("SELECT * FROM ml_cluster_choice ORDER BY cluster_count"),
            # Khoản vay xếp theo hạng rủi ro, 1 là rủi ro nhất
            "scores": columns("""SELECT r.loan_id,r.risk_score,r.risk_band,f.is_bad,f.principal_cents/100,f.date_key/10000,g.region_name
                FROM ml_loan_score r JOIN mart_loan_features f USING(loan_id) JOIN fact_loan l USING(loan_id)
                JOIN dim_district g ON g.district_key=l.branch_district_key ORDER BY r.risk_rank"""),
            "segments": dicts("""SELECT s.cluster_name AS name,COUNT(*) AS n,AVG(m.avg_monthly_credit_cents)/100 AS credit,AVG(m.avg_balance_cents)/100 AS balance,
                AVG(s.tx_per_month) AS tx,AVG(s.cash_share) AS cash,AVG(1998-c.birth_year) AS age,AVG(m.has_card) AS card,AVG(m.has_loan) AS loan,
                AVG(m.has_order) AS standing,AVG(m.ever_negative) AS negative
                FROM ml_customer_segment s JOIN mart_customer_360 m USING(account_key) JOIN dim_client c ON c.client_key=m.client_key
                GROUP BY s.cluster_id ORDER BY s.cluster_id"""),
        },
        "sources": dicts("SELECT file_name,row_count,sha256 FROM source_registry ORDER BY row_count DESC"),
        "tables": {t: {"rows": rows(f"SELECT COUNT(*) FROM {t}")[0][0], "columns": descriptions.get(t, []),
                       "fks": sorted({(r[3], r[2]) for r in rows(f"PRAGMA foreign_key_list({t})")})} for t in tables},
        "batch": dicts("SELECT * FROM etl_batch ORDER BY batch_id DESC LIMIT 1")[0],
        "steps": dicts("SELECT * FROM etl_step_log WHERE batch_id=(SELECT MAX(batch_id) FROM etl_batch) ORDER BY step_no"),
        "quality": dicts("SELECT * FROM dq_result WHERE batch_id=(SELECT MAX(batch_id) FROM etl_batch) ORDER BY rowid"),
        "benchmark": json.loads((ROOT / "qa" / "benchmark.json").read_text(encoding="utf-8")),
        "bytes": DB.stat().st_size,
    }
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (HERE / "template.html").read_text(encoding="utf-8")
    html = html.replace("/*__CSS__*/", (HERE / "style.css").read_text(encoding="utf-8"))
    html = html.replace("/*__JS__*/", (HERE / "app.js").read_text(encoding="utf-8"))
    html = html.replace("/*__DATA__*/", payload)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    print(f"Đã ghi {OUTPUT} ({OUTPUT.stat().st_size / 2**20:.2f} MiB)")


if __name__ == "__main__":
    main()
