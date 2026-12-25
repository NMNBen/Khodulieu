"""Nạp lịch sử rồi nạp tăng dần phải cho kết quả giống hệt nạp một lần; nạp lỗi không được làm hỏng kho.

    python tests/test_incremental.py
Dùng dữ liệu thật đến 30/06/1996 trong thư mục tạm, đi qua mốc đổi phiên bản SCD2 01/01/1996.
"""
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
import build_warehouse as etl  # noqa: E402

COMPARE = {
    "fact_transaction": "SELECT trans_id,date_key,account_id,client_id,branch_district_key,tx_type,operation,k_symbol,amount_cents,balance_after_cents "
                        "FROM fact_transaction JOIN dim_account a USING(account_key) JOIN dim_client c ON c.client_key=fact_transaction.owner_client_key "
                        "JOIN dim_transaction_category USING(category_key) ORDER BY 1",
    "fact_account_month": "SELECT account_id,month_end_key,branch_district_key,tx_count,credit_cents,debit_cents,closing_balance_cents "
                          "FROM fact_account_month JOIN dim_account USING(account_key) ORDER BY 1,2",
    "fact_loan": "SELECT loan_id,date_key,branch_district_key,principal_cents FROM fact_loan ORDER BY 1",
    "fact_card_issue": "SELECT card_id,date_key,branch_district_key,card_type FROM fact_card_issue ORDER BY 1",
    "fact_standing_order": "SELECT order_id,amount_cents,purpose_name FROM fact_standing_order ORDER BY 1",
    "bridge_account_client": "SELECT disposition_id,disposition_type FROM bridge_account_client ORDER BY 1",
    "fact_account_journey": "SELECT account_id,first_loan_date_key,first_card_date_key,first_negative_date_key,last_tx_date_key "
                            "FROM fact_account_journey JOIN dim_account USING(account_key) ORDER BY 1",
    "agg": "SELECT year_month,district_id,tx_type,operation,k_symbol,tx_count,amount_cents FROM agg_month_district_category "
           "JOIN dim_transaction_category USING(category_key) ORDER BY 1,2,3,4,5",
    "mart_loan_features": "SELECT loan_id,date_key,tx_per_month,avg_monthly_credit_cents,balance_cents,min_balance_cents,avg_balance_cents,"
                          "negative_tx_count,has_card,unemployment_rate,is_bad FROM mart_loan_features ORDER BY 1",
}


def run(db, *args):
    return subprocess.Popen([sys.executable, str(ROOT / "etl" / "build_warehouse.py"), "--db", str(db), *args],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def finish(process):
    out = process.communicate()[0].decode("utf-8", "replace")
    if process.returncode:
        raise AssertionError(out)
    return out


class Incremental(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="dw_test_"))
        cls.once, cls.steps = cls.tmp / "once.sqlite", cls.tmp / "steps.sqlite"
        reference = run(cls.once, "--until", "1996-06-30")   # chạy song song với chuỗi nạp tăng dần
        finish(run(cls.steps, "--until", "1995-06-30"))
        finish(run(cls.steps, "--incremental", "--until", "1996-06-30"))
        finish(reference)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_same_result_as_single_load(self):
        a, b = sqlite3.connect(self.once), sqlite3.connect(self.steps)
        try:
            for name, sql in COMPARE.items():
                with self.subTest(name):
                    left, right = a.execute(sql).fetchall(), b.execute(sql).fetchall()
                    self.assertGreater(len(left), 0)
                    self.assertTrue(left == right, f"{name}: {len(left)} và {len(right)} dòng, nội dung khác nhau")
        finally:
            a.close(), b.close()

    def test_rerun_adds_nothing(self):
        before = self.steps.read_bytes()
        out = finish(run(self.steps, "--incremental", "--until", "1996-06-30"))
        self.assertIn("1996", out)
        self.assertTrue(before == self.steps.read_bytes())

    def test_bad_source_is_rejected_and_old_warehouse_kept(self):
        raw = self.tmp / "raw"
        raw.mkdir()
        for name in etl.FILES:
            if name != "trans.csv":
                shutil.copy(ROOT / "data" / "raw" / name, raw)
        with open(ROOT / "data" / "raw" / "trans.csv", encoding="utf-8") as src, open(raw / "trans.csv", "w", encoding="utf-8") as dst:
            for _, line in zip(range(2000), src):
                dst.write(line)
            dst.write('9999999;999999;930105;"PRIJEM";"VKLAD";100.00;100.00;"";;\n')  # tài khoản không tồn tại
        target = self.tmp / "keep.sqlite"
        target.write_bytes(b"kho cu")
        original, etl.RAW = etl.RAW, raw
        try:
            with self.assertRaisesRegex(AssertionError, "C1"):
                etl.build(target, 19930131, False)
        finally:
            etl.RAW = original
        self.assertEqual(target.read_bytes(), b"kho cu")
        self.assertFalse(target.with_suffix(".sqlite.tmp").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
