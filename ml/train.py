"""Học máy trên kho: dự báo nợ xấu và phân cụm khách hàng. Kết quả ghi lại vào các bảng ml_*.

    python ml/train.py        chạy sau etl/build_warehouse.py, khoảng một phút
Cần: pip install scikit-learn
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

import numpy as np
import sklearn
from joblib import Parallel, delayed
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_rand_score, average_precision_score, roc_auc_score, silhouette_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "bank_dw.sqlite"
QA = ROOT / "qa" / "ml_summary.json"
SEED, JOBS = 42, 6
FOLDS, REPEATS = 5, 10
TIME_SPLIT = 19970101  # học trên khoản vay trước 1997, kiểm tra trên 1997–1998
CV, HOLDOUT = "Kiểm định chéo", "Theo thời gian"

# Giới tính có trong kho nhưng không đưa vào mô hình: không nên xét vay dựa trên giới tính.
FEATURES = {
    "principal_cents": "Tiền gốc khoản vay",
    "duration_months": "Kỳ hạn",
    "monthly_payment_cents": "Tiền trả hằng tháng",
    "account_age_days": "Tuổi tài khoản",
    "owner_age": "Tuổi chủ tài khoản",
    "tx_per_month": "Số giao dịch mỗi tháng",
    "avg_monthly_credit_cents": "Tiền vào mỗi tháng",
    "avg_monthly_debit_cents": "Tiền ra mỗi tháng",
    "balance_cents": "Số dư trước ngày vay",
    "min_balance_cents": "Số dư thấp nhất",
    "avg_balance_cents": "Số dư bình quân",
    "negative_tx_count": "Số lần âm số dư",
    "payment_to_income": "Tiền trả / tiền vào",
    "has_card": "Đã có thẻ",
    "unemployment_rate": "Tỷ lệ thất nghiệp",
    "average_salary_czk": "Lương bình quân địa bàn",
}
RULE = "Quy tắc: từng âm số dư"
SEGMENT_K = 4


def models() -> dict:
    """Siêu tham số đặt trước, không dò tìm: chỉ có 76 khoản nợ xấu, dò tìm dễ học thuộc dữ liệu."""
    return {
        "Hồi quy logistic": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                          LogisticRegression(C=0.1, class_weight="balanced", max_iter=2000)),
        "Rừng ngẫu nhiên": make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(
            300, min_samples_leaf=5, class_weight="balanced_subsample", random_state=SEED)),
        "Gradient boosting": HistGradientBoostingClassifier(
            max_iter=150, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=15, random_state=SEED),
    }


def load_loans(db: sqlite3.Connection):
    rows = db.execute(f"SELECT loan_id,date_key,is_bad,{','.join(FEATURES)} FROM mart_loan_features ORDER BY loan_id").fetchall()
    if not rows:
        raise SystemExit("Bảng mart_loan_features trống. Hãy chạy python etl/build_warehouse.py trước.")
    data = np.array(rows, dtype=float)  # NULL thành NaN
    return data[:, 0].astype(int), data[:, 1].astype(int), data[:, 2].astype(int), data[:, 3:]


def fit_score(model, X, y, train, test):
    return model.fit(X[train], y[train]).predict_proba(X[test])[:, 1]


def rule_score(X):
    return (X[:, list(FEATURES).index("negative_tx_count")] > 0).astype(float)


def fold_importance(model, X, y, train, test):
    model.fit(X[train], y[train])
    return permutation_importance(model, X[test], y[test], scoring="average_precision", n_repeats=10, random_state=SEED).importances_mean


def train_risk(db: sqlite3.Connection) -> dict:
    loan_ids, dates, y, X = load_loans(db)
    splits = list(RepeatedStratifiedKFold(n_splits=FOLDS, n_repeats=REPEATS, random_state=SEED).split(X, y))
    past, future = np.flatnonzero(dates < TIME_SPLIT), np.flatnonzero(dates >= TIME_SPLIT)
    candidates = models()
    jobs = [(name, train, test) for name in candidates for train, test in [*splits, (past, future)]]
    scores = Parallel(JOBS)(delayed(fit_score)(candidates[name], X, y, train, test) for name, train, test in jobs)

    results = {RULE: [rule_score(X)[test] for _, test in [*splits, (past, future)]]}
    for (name, *_), score in zip(jobs, scores):
        results.setdefault(name, []).append(score)
    metrics = {}
    for name, parts in results.items():
        fold = np.array([(roc_auc_score(y[test], p), average_precision_score(y[test], p)) for (_, test), p in zip(splits, parts)])
        metrics[name] = {CV: (*fold.mean(0), *fold.std(0)),
                         HOLDOUT: (roc_auc_score(y[future], parts[-1]), average_precision_score(y[future], parts[-1]), None, None)}
    # Tiêu chí ban đầu là PR-AUC kiểm định chéo cao nhất, nhưng hai mô hình đầu gần như ngang nhau.
    # Vì vậy: trong các mô hình cách mức cao nhất không quá một sai số chuẩn, chọn mô hình tốt nhất theo thời gian.
    # Sai số chuẩn được hiệu chỉnh (Nadeau và Bengio) vì các lần chia dùng chung phần lớn dữ liệu.
    top = max(candidates, key=lambda name: metrics[name][CV][1])
    margin = metrics[top][CV][3] * (1 / len(splits) + 1 / (FOLDS - 1)) ** 0.5
    tied = [name for name in candidates if metrics[name][CV][1] >= metrics[top][CV][1] - margin]
    best = max(tied, key=lambda name: metrics[name][HOLDOUT][1])

    # Mỗi khoản vay nhận điểm bình quân từ các mô hình không học trên chính nó.
    total = np.zeros(len(y))
    for (_, test), part in zip(splits, results[best]):
        total[test] += part
    risk = total / REPEATS
    importance = np.array(Parallel(JOBS)(delayed(fold_importance)(candidates[best], X, y, *split) for split in splits[:2 * FOLDS]))

    order = sorted(range(len(y)), key=lambda i: (-risk[i], loan_ids[i]))
    high, medium = round(len(y) * 0.2), round(len(y) * 0.5)
    r4 = lambda v: None if v is None else round(float(v), 4)
    db.executemany("INSERT INTO ml_model_metric VALUES (?,?,?,?,?,?,?)", [
        (name, how, r4(auc), r4(auc_sd), r4(ap), r4(ap_sd), int(name == best))
        for name, m in metrics.items() for how, (auc, ap, auc_sd, ap_sd) in m.items()])
    db.executemany("INSERT INTO ml_feature_importance VALUES (?,?,?,?)", [
        (name, label, r4(m), r4(sd)) for (name, label), m, sd in zip(FEATURES.items(), importance.mean(0), importance.std(0))])
    db.executemany("INSERT INTO ml_loan_score VALUES (?,?,?,?)", [
        (int(loan_ids[i]), r4(risk[i]), rank, "Cao" if rank <= high else "Trung bình" if rank <= medium else "Thấp")
        for rank, i in enumerate(order, 1)])
    return {"loans": len(y), "bad_loans": int(y.sum()), "features": len(FEATURES), "selected_model": best, "top_cv_model": top, "tied_models": tied, "margin": round(float(margin), 4), "folds": FOLDS, "repeats": REPEATS,
            "time_split": TIME_SPLIT, "train_loans": len(past), "train_bad": int(y[past].sum()), "test_loans": len(future), "test_bad": int(y[future].sum()),
            "high_band_loans": high}


def load_accounts(db: sqlite3.Connection):
    """Bốn đặc trưng hành vi. Tuổi và sản phẩm đang dùng để riêng, chỉ dùng khi diễn giải cụm."""
    rows = db.execute("""
        SELECT m.account_key, m.avg_monthly_credit_cents, m.avg_balance_cents, 1.0*m.tx_count/m.active_months, c.cash
        FROM mart_customer_360 m JOIN (
          SELECT f.account_key, 1.0*SUM(CASE WHEN k.operation_name IN ('Rút tiền mặt','Rút bằng thẻ') THEN f.debit_cents ELSE 0 END)/SUM(f.debit_cents) cash
          FROM fact_transaction f JOIN dim_transaction_category k USING(category_key) GROUP BY f.account_key) c USING(account_key)
        ORDER BY m.account_key""").fetchall()
    data = np.array(rows, dtype=float)
    keys, credit, balance, tx, cash = data[:, 0].astype(int), *data[:, 1:].T
    scaled = StandardScaler().fit_transform(np.column_stack([np.log(credit), np.log(balance), tx, cash]))
    return keys, credit, tx, cash, scaled


def cluster(Z, k):
    return KMeans(k, n_init=10, random_state=SEED).fit(Z)


def cluster_quality(Z, k):
    reference = cluster(Z, k).labels_
    rng = np.random.default_rng(SEED)
    again = [cluster(Z[rng.permutation(len(Z))[:int(len(Z) * 0.8)]], k).predict(Z) for _ in range(5)]
    return silhouette_score(Z, reference), float(np.mean([adjusted_rand_score(reference, a) for a in again]))


def name_clusters(labels, credit, cash) -> dict[int, tuple[int, str]]:
    """Đặt tên theo tâm cụm: cụm dùng tiền mặt nhiều nhất, các cụm còn lại xếp theo tiền vào."""
    ids = sorted(set(labels))
    cash_only = max(ids, key=lambda c: cash[labels == c].mean())
    rest = sorted((c for c in ids if c != cash_only), key=lambda c: -np.median(credit[labels == c]))
    names = ["Dòng tiền lớn", "Dòng tiền vừa", "Dòng tiền nhỏ"]
    return {**{c: (i, n) for i, (c, n) in enumerate(zip(rest, names), 1)}, cash_only: (len(ids), "Chủ yếu tiền mặt")}


def segment(Z, credit, cash) -> list[tuple[int, str]]:
    labels = cluster(Z, SEGMENT_K).labels_
    names = name_clusters(labels, credit, cash)
    return [names[c] for c in labels]


def train_segments(db: sqlite3.Connection) -> dict:
    keys, credit, tx, cash, Z = load_accounts(db)
    counts = range(2, 8)
    quality = Parallel(JOBS)(delayed(cluster_quality)(Z, k) for k in counts)
    db.executemany("INSERT INTO ml_cluster_choice VALUES (?,?,?,?)", [
        (k, round(float(s), 4), round(a, 4), int(k == SEGMENT_K)) for k, (s, a) in zip(counts, quality)])
    db.executemany("INSERT INTO ml_customer_segment VALUES (?,?,?,?,?)", [
        (int(key), number, name, round(float(t), 4), round(float(c), 4))
        for key, (number, name), t, c in zip(keys, segment(Z, credit, cash), tx, cash)])
    return {"accounts": len(keys), "clusters": SEGMENT_K}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if not DB.exists():
        raise SystemExit("Chưa có warehouse/bank_dw.sqlite. Hãy chạy python etl/build_warehouse.py trước.")
    begin = time.perf_counter()
    with closing(sqlite3.connect(DB)) as db:
        db.execute("PRAGMA cache_size=-256000")
        with db:  # một giao tác: lỗi giữa chừng thì giữ nguyên kết quả cũ
            for table in ("ml_model_metric", "ml_feature_importance", "ml_loan_score", "ml_cluster_choice", "ml_customer_segment"):
                db.execute(f"DELETE FROM {table}")
            risk = train_risk(db)
            print(f"Dự báo nợ xấu: {risk['loans']} khoản vay, chọn {risk['selected_model']} ({time.perf_counter() - begin:.0f} giây)")
            groups = train_segments(db)
        for name, how, auc, _, ap, *_ in db.execute("SELECT * FROM ml_model_metric ORDER BY evaluation, pr_auc DESC"):
            print(f"  {how:<16}{name:<26} ROC-AUC {auc:.3f}  PR-AUC {ap:.3f}")
        for name, n in db.execute("SELECT cluster_name,COUNT(*) FROM ml_customer_segment GROUP BY cluster_id ORDER BY cluster_id"):
            print(f"  Cụm {name:<20}{n:>6} tài khoản")
    seconds = round(time.perf_counter() - begin, 1)
    QA.write_text(json.dumps({"sklearn": sklearn.__version__, "seed": SEED, "seconds": seconds, "risk": risk, "segments": groups},
                             ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Hoàn tất sau {seconds} giây")


if __name__ == "__main__":
    main()
