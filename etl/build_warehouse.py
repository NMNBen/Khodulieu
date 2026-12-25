"""Xây kho dữ liệu SQLite từ tám CSV thật của bộ PKDD'99 Financial.

    python etl/build_warehouse.py                           nạp toàn bộ 1993–1998
    python etl/build_warehouse.py --until 1997-12-31        nạp lịch sử đến một ngày
    python etl/build_warehouse.py --incremental             nạp tiếp từ watermark của lần trước
Thêm --db <tệp> để ghi ra kho khác. Chỉ dùng thư viện chuẩn của Python 3.10+.

Kho được dựng trên tệp tạm và chỉ thay thế tệp chính khi mọi quy tắc ERROR đều đạt.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from quality_rules import RULES

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SQL = ROOT / "sql"
DEFAULT_DB = ROOT / "warehouse" / "bank_dw.sqlite"
QA = ROOT / "qa" / "warehouse_summary.json"
SOURCE_URL = "https://github.com/Kusainov/czech-banking-fin-analysis"
FIRST_KEY, LAST_KEY = 19930101, 19981231
BATCH = 25_000
# tệp: (bảng staging, số cột, vị trí cột ngày hoặc None nếu luôn nạp lại toàn bộ)
FILES = {
    "account.csv": ("stg_account", 4, None),
    "card.csv": ("stg_card", 4, None),
    "client.csv": ("stg_client", 3, None),
    "disp.csv": ("stg_disp", 4, None),
    "district.csv": ("stg_district", 16, None),
    "loan.csv": ("stg_loan", 7, None),
    "order.csv": ("stg_order", 6, None),
    "trans.csv": ("stg_trans", 10, 2),
}


class Batch:
    """Ghi nhật ký từng bước của một lần nạp vào etl_batch và etl_step_log."""

    def __init__(self, db: sqlite3.Connection, mode: str, from_key: int, to_key: int):
        self.db, self.step_no, self.start = db, 0, time.perf_counter()
        self.id = db.execute("SELECT COALESCE(MAX(batch_id),0)+1 FROM etl_batch").fetchone()[0]
        db.execute("INSERT INTO etl_batch VALUES (?,?,?,?,?,NULL,NULL,'RUNNING')",
                   (self.id, mode, from_key, to_key, now()))

    def step(self, name: str, action) -> int | None:
        begin = time.perf_counter()
        rows = action()
        self.step_no += 1
        seconds = round(time.perf_counter() - begin, 2)
        self.db.execute("INSERT INTO etl_step_log VALUES (?,?,?,?,?)", (self.id, self.step_no, name, rows, seconds))
        self.db.commit()
        print(f"  [{self.step_no:>2}] {name:<34} {rows if rows is not None else '':>10} {seconds:>6.2f}s", flush=True)
        return rows

    def finish(self) -> float:
        seconds = round(time.perf_counter() - self.start, 2)
        self.db.execute("UPDATE etl_batch SET finished_at=?, seconds=?, status='SUCCESS' WHERE batch_id=?",
                        (now(), seconds, self.id))
        self.db.commit()
        return seconds


def now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def scalar(db: sqlite3.Connection, query: str, args=()):
    return db.execute(query, args).fetchone()[0]


def load_source(db: sqlite3.Connection, filename: str, from_key: int, to_key: int) -> int:
    """Nạp một CSV vào staging. Tệp nhỏ thay toàn bộ; trans.csv chỉ thêm dòng trong cửa sổ nạp."""
    table, width, date_col = FILES[filename]
    path = RAW / filename
    if date_col is None:
        db.execute(f"DELETE FROM {table}")
    insert = f"INSERT INTO {table} VALUES ({','.join('?' * width)})"
    total = loaded = 0
    batch: list[list[str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        next(reader)
        for row in reader:
            total += 1
            if len(row) != width:
                raise ValueError(f"{filename}: dòng {total + 1} có {len(row)} cột, cần {width}")
            if date_col is not None and not from_key <= 19000000 + int(row[date_col]) <= to_key:
                continue
            batch.append(row)
            if len(batch) == BATCH:
                db.executemany(insert, batch)
                loaded += len(batch)
                batch.clear()
    db.executemany(insert, batch)
    loaded += len(batch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    db.execute("INSERT OR REPLACE INTO source_registry VALUES (?,?,?,?)", (filename, total, digest, SOURCE_URL))
    return loaded


def run_sql(db: sqlite3.Connection, name: str) -> None:
    db.executescript((SQL / name).read_text(encoding="utf-8"))


def load_column_metadata(db: sqlite3.Connection) -> int:
    """Đọc chú thích cuối dòng trong 01_schema.sql làm từ điển dữ liệu của kho."""
    db.execute("DELETE FROM meta_column")
    table = None
    for line in (SQL / "01_schema.sql").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"CREATE TABLE (\w+)", line):
            table = m.group(1)
        elif table and (m := re.match(r"\s+([a-z]\w*) (TEXT|INTEGER|REAL)\b.*?--\s*(.+)$", line)):
            db.execute("INSERT INTO meta_column VALUES (?,?,?,?)", (table, *m.groups()))
    return scalar(db, "SELECT COUNT(*) FROM meta_column")


def check_quality(db: sqlite3.Connection, batch_id: int) -> int:
    failures = []
    for rule_id, dimension, name, severity, query, note in RULES:
        failed = scalar(db, query)
        status = "NOTE" if severity == "INFO" else ("FAIL" if failed else "PASS")
        db.execute("INSERT INTO dq_result VALUES (?,?,?,?,?,?,?,?)",
                   (batch_id, rule_id, dimension, name, severity, failed, status, note))
        if status == "FAIL":
            failures.append(f"{rule_id} {name}: {failed} dòng")
    if failures:
        raise AssertionError("Không đạt kiểm tra chất lượng:\n  " + "\n  ".join(failures))
    return len(RULES)


def summarize(db: sqlite3.Connection) -> dict:
    tables = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    batch = db.execute("SELECT load_mode, from_date_key, to_date_key FROM etl_batch ORDER BY batch_id DESC").fetchone()
    return {
        "dataset": "PKDD'99 Financial (dữ liệu thật đã ẩn danh của một ngân hàng Séc, 1993–1998)",
        "original_source": "https://relational.fel.cvut.cz/dataset/Financial",
        "csv_mirror": SOURCE_URL,
        "last_batch": dict(zip(("mode", "from", "to"), batch)),
        "source_rows": dict(db.execute("SELECT file_name,row_count FROM source_registry ORDER BY 1")),
        "warehouse_rows": {t: scalar(db, f"SELECT COUNT(*) FROM {t}") for t in tables},
        "transaction_credit_czk": scalar(db, "SELECT SUM(credit_cents) FROM fact_transaction") / 100,
        "transaction_debit_czk": scalar(db, "SELECT SUM(debit_cents) FROM fact_transaction") / 100,
        "loan_principal_czk": scalar(db, "SELECT SUM(principal_cents) FROM fact_loan") / 100,
        "quality": [dict(zip(("id", "rule", "severity", "failed", "status"), r)) for r in db.execute(
            "SELECT rule_id,rule_name,severity,failed_rows,status FROM dq_result "
            "WHERE batch_id=(SELECT MAX(batch_id) FROM etl_batch)")],
    }


def build(db_path: Path, until: int, incremental: bool) -> dict:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(".sqlite.tmp")
    tmp.unlink(missing_ok=True)
    if incremental:
        if not db_path.exists():
            raise SystemExit(f"Chưa có kho {db_path}; hãy chạy nạp toàn bộ trước.")
        shutil.copyfile(db_path, tmp)
    db = sqlite3.connect(tmp)
    try:
        db.executescript("PRAGMA journal_mode=MEMORY; PRAGMA synchronous=OFF; "
                         "PRAGMA temp_store=MEMORY; PRAGMA cache_size=-256000;")
        from_key = FIRST_KEY
        if incremental:
            watermark = scalar(db, "SELECT MAX(to_date_key) FROM etl_batch WHERE status='SUCCESS'")
            if watermark >= until:
                print(f"Kho đã nạp đến {watermark}; không có dữ liệu mới.")
                return {}
            from_key = watermark + 1  # chỉ dùng để so sánh khoảng, không cần là ngày có thật
        else:
            run_sql(db, "01_schema.sql")
        db.execute("PRAGMA foreign_keys=OFF")  # kiểm tra một lần bằng quy tắc R1, nhanh hơn kiểm tra từng dòng
        db.execute("CREATE TEMP TABLE etl_window(from_key INTEGER, to_key INTEGER)")
        db.execute("INSERT INTO etl_window VALUES (?,?)", (from_key, until))

        batch = Batch(db, "INCREMENTAL" if incremental else "FULL", from_key, until)
        print(f"Lần nạp {batch.id}: {from_key} -> {until}")
        for name in FILES:
            batch.step(f"Trích xuất {name}", lambda n=name: load_source(db, n, from_key, until))
        batch.step("Nạp dimension và bridge", lambda: run_sql(db, "02_etl_dimensions.sql"))
        before = scalar(db, "SELECT COUNT(*) FROM fact_transaction")
        batch.step("Nạp fact chi tiết", lambda: (run_sql(db, "03_etl_facts.sql"),
                   scalar(db, "SELECT COUNT(*) FROM fact_transaction") - before)[1])
        batch.step("Tạo chỉ mục", lambda: run_sql(db, "05_indexes.sql"))
        batch.step("Dựng snapshot và data mart", lambda: (run_sql(db, "04_etl_marts.sql"),
                   scalar(db, "SELECT COUNT(*) FROM fact_account_month"))[1])
        batch.step("Nạp từ điển dữ liệu", lambda: load_column_metadata(db))
        batch.step("Kiểm tra chất lượng", lambda: check_quality(db, batch.id))
        db.execute("ANALYZE")
        seconds = batch.finish()
        summary = summarize(db)
    finally:
        db.close()
        if "summary" not in locals():
            tmp.unlink(missing_ok=True)
    tmp.replace(db_path)
    summary["build_seconds"] = seconds
    summary["warehouse_bytes"] = db_path.stat().st_size
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL kho dữ liệu ngân hàng")
    parser.add_argument("--incremental", action="store_true", help="nạp tiếp từ watermark")
    parser.add_argument("--until", default="1998-12-31", help="ngày cuối của cửa sổ nạp, YYYY-MM-DD")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="tệp kho đích")
    args = parser.parse_args()
    until = int(datetime.strptime(args.until, "%Y-%m-%d").strftime("%Y%m%d"))
    if not FIRST_KEY <= until <= LAST_KEY:
        parser.error("--until phải nằm trong 1993-01-01 đến 1998-12-31")
    summary = build(args.db, until, args.incremental)
    if summary and args.db.resolve() == DEFAULT_DB.resolve():
        QA.parent.mkdir(parents=True, exist_ok=True)
        QA.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if summary:
        print(f"Hoàn tất {args.db.name}: {summary['build_seconds']} giây, {summary['warehouse_bytes'] / 2**20:.1f} MiB")
        print("Bước tiếp theo: python ml/train.py để tạo lại kết quả học máy")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    main()
