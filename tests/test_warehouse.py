"""Đối chiếu kho đã nạp với CSV gốc, tính lại bằng Python thuần, không dùng mã ETL.

    python tests/test_warehouse.py
"""
import csv
import sqlite3
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    with open(ROOT / "data" / "raw" / name, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        next(reader)
        yield from reader


class Warehouse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(f"file:{(ROOT / 'warehouse' / 'bank_dw.sqlite').as_posix()}?mode=ro", uri=True)
        cls.db.execute("PRAGMA cache_size=-256000")
        cls.region = {r[0]: r[2] for r in read("district.csv")}
        cls.branch = {r[0]: r[1] for r in read("account.csv")}
        cls.cash, cls.count, cls.net = defaultdict(int), Counter(), defaultdict(int)
        for r in read("trans.csv"):
            cents = round(float(r[5]) * 100)
            key = (1900 + int(r[2][:2]), cls.region[cls.branch[r[1]]])
            side = 0 if r[3] == "PRIJEM" else 1
            cls.cash[(*key, side)] += cents
            cls.count[key] += 1
            cls.net[int(r[1])] += cents if side == 0 else -cents

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def q(self, sql):
        return self.db.execute(sql).fetchall()

    def test_cash_flow_by_year_and_region(self):
        rows = self.q("""SELECT d.year,g.region,COUNT(*),SUM(credit_cents),SUM(debit_cents) FROM fact_transaction
            JOIN dim_date d USING(date_key) JOIN dim_district g ON g.district_key=branch_district_key GROUP BY 1,2""")
        self.assertEqual(len(rows), 48)
        for year, region, n, credit, debit in rows:
            self.assertEqual((n, credit, debit), (self.count[year, region], self.cash[year, region, 0], self.cash[year, region, 1]))

    def test_closing_balance_matches_net_flow(self):
        rows = self.q("SELECT account_id,closing_balance_cents FROM fact_account_month JOIN dim_account USING(account_key) WHERE month_end_key=19981231")
        self.assertEqual(len(rows), 4500)
        self.assertLessEqual(max(abs(b - self.net[a]) for a, b in rows), 500)

    def test_snapshot_has_no_missing_month(self):
        bad = self.q("""SELECT COUNT(*) FROM (SELECT account_key,COUNT(*) n FROM fact_account_month GROUP BY 1) JOIN dim_account USING(account_key)
            WHERE n<>(1998-open_date_key/10000)*12+13-(open_date_key/100)%100""")
        self.assertEqual(bad, [(0,)])

    def test_scd2_uses_value_of_the_right_year(self):
        source = {int(r[0]): (r[11], r[12]) for r in read("district.csv")}
        rows = self.q("""SELECT DISTINCT district_id,f.date_key/10000>=1996,unemployment_rate
            FROM fact_loan f JOIN dim_district ON district_key=branch_district_key""")
        for district, after, rate in rows:
            raw = source[district][after]
            self.assertEqual(rate, None if raw == "?" else float(raw))

    def test_loan_quality(self):
        source = Counter(r[6] in "BD" for r in read("loan.csv"))
        self.assertEqual(dict(self.q("SELECT is_bad,COUNT(*) FROM fact_loan JOIN dim_loan_status USING(loan_status_key) GROUP BY 1")),
                         {0: source[False], 1: source[True]})

    def test_client_gender(self):
        women = sum(int(r[1][2:4]) > 50 for r in read("client.csv"))
        self.assertEqual(self.q("SELECT COUNT(*) FROM dim_client WHERE gender='Nữ'"), [(women,)])

    def test_every_star_column_is_documented(self):
        documented = {tuple(r) for r in self.q("SELECT table_name,column_name FROM meta_column")}
        for (table,) in self.q("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB '[dfbam]*_*' AND name NOT LIKE 'stg%'"):
            for column in self.q(f"PRAGMA table_info({table})"):
                self.assertIn((table, column[1]), documented)

    def test_sql_files_run(self):
        for name in ("06_olap_queries.sql", "07_analysis_queries.sql"):
            text = (ROOT / "sql" / name).read_text(encoding="utf-8")
            code = "\n".join(l for l in text.splitlines() if not l.startswith("--"))
            for statement in filter(str.strip, code.split(";")):
                with self.subTest(name, sql=statement.strip()[:60]):
                    self.assertTrue(self.q(statement))


if __name__ == "__main__":
    unittest.main(verbosity=2)
