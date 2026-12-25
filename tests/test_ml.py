"""Kiểm tra phần học máy: đặc trưng không rò rỉ tương lai, điểm số và cụm tái lập được.

    python tests/test_ml.py        chạy sau ml/train.py
"""
import csv
import sqlite3
import sys
import unittest
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import train  # noqa: E402
from sklearn.metrics import average_precision_score, roc_auc_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold, cross_val_score  # noqa: E402


def read(name):
    with open(ROOT / "data" / "raw" / name, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        next(reader)
        yield from reader


class MachineLearning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(f"file:{train.DB.as_posix()}?mode=ro", uri=True)
        cls.db.execute("PRAGMA cache_size=-256000")

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def q(self, sql):
        return self.db.execute(sql).fetchall()

    def test_features_use_only_the_past(self):
        """Tính lại từ CSV gốc, chỉ với giao dịch trước ngày vay."""
        loans = {r[1]: (int(r[0]), int(r[2])) for r in read("loan.csv")}
        seen = defaultdict(list)
        for r in read("trans.csv"):
            if r[1] in loans and int(r[2]) < loans[r[1]][1]:
                seen[loans[r[1]][0]].append((round(float(r[5]) * 100) * (1 if r[3] == "PRIJEM" else -1), round(float(r[6]) * 100)))
        expected = {loan: (sum(a for a, _ in t), min(b for _, b in t), sum(b < 0 for _, b in t)) for loan, t in seen.items()}
        actual = {r[0]: r[1:] for r in self.q("SELECT loan_id,balance_cents,min_balance_cents,negative_tx_count FROM mart_loan_features")}
        self.assertEqual(len(actual), 682)
        self.assertEqual(actual, expected)

    def test_scores_match_reported_quality(self):
        rows = self.q("SELECT is_bad,risk_score,risk_rank FROM ml_loan_score JOIN mart_loan_features USING(loan_id)")
        bad, score, rank = map(np.array, zip(*rows))
        self.assertEqual(sorted(rank), list(range(1, 683)))
        (auc, sd, ap, ap_sd), = self.q("SELECT roc_auc,roc_auc_std,pr_auc,pr_auc_std FROM ml_model_metric WHERE is_selected=1 AND roc_auc_std IS NOT NULL")
        self.assertLess(abs(roc_auc_score(bad, score) - auc), sd)
        self.assertLess(abs(average_precision_score(bad, score) - ap), ap_sd)

    def test_shuffled_labels_give_chance_level(self):
        """Khi xáo trộn nhãn, mô hình phải đoán như tung đồng xu; nếu không, quy trình đánh giá bị rò rỉ."""
        _, _, y, X = train.load_loans(self.db)
        name, = self.q("SELECT DISTINCT model_name FROM ml_model_metric WHERE is_selected=1")[0]
        rng = np.random.default_rng(0)
        scores = [cross_val_score(train.models()[name], X, rng.permutation(y), scoring="roc_auc", n_jobs=5,
                                  cv=StratifiedKFold(5, shuffle=True, random_state=i)).mean() for i in range(6)]
        self.assertAlmostEqual(float(np.mean(scores)), 0.5, delta=0.06)

    def test_segments_are_reproducible(self):
        keys, credit, _, cash, Z = train.load_accounts(self.db)
        self.assertEqual(len(keys), 4500)
        stored = self.q("SELECT cluster_id,cluster_name FROM ml_customer_segment ORDER BY account_key")
        self.assertEqual(stored, train.segment(Z, credit, cash))


if __name__ == "__main__":
    unittest.main(verbosity=2)
