"""So kho SQL Server với kho SQLite: từng dòng của mọi bảng, và kết quả của 17 truy vấn OLAP, nghiệp vụ.

    python tests/test_sqlserver.py
Kiểm thử được bỏ qua nếu máy không có CzechBankDW trên localhost\\SQLEXPRESS.
"""

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
from load_sqlserver import DATABASE, SqlServerError, encode, open_source, sqlcmd  # noqa: E402

SERVER = r"localhost\SQLEXPRESS"
PAIRS = [("sql/06_olap_queries.sql", "sqlserver/03_olap_queries.sql"),
         ("sql/07_analysis_queries.sql", "sqlserver/04_analysis_queries.sql")]


def queries(path: str) -> dict[str, str]:
    """Tách tệp thành từng truy vấn theo dòng chú thích "-- [Mã]"."""
    parts = re.split(r"^-- \[(\w+)\]", (ROOT / path).read_text(encoding="utf-8-sig"), flags=re.M)
    return {code: "--" + body for code, body in zip(parts[1::2], parts[2::2])}


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return text


def comparable(rows) -> list[tuple]:
    """Đưa về cùng dạng và cùng thứ tự: hai hệ quản trị sắp chữ tiếng Việt khác nhau."""
    # Trong O1, SQLite đánh dấu dòng tổng toàn kỳ bằng năm 9999 còn ROLLUP của SQL Server trả về NULL.
    values = [tuple(None if v in (None, "NULL", 9999) else number(v) for v in row) for row in rows]
    return sorted(values, key=lambda row: [str(v) for v in row])


def fingerprint(lines) -> tuple[int, int]:
    """Số dòng và tổng mã băm của các dòng, không phụ thuộc thứ tự."""
    count = total = 0
    for line in lines:
        count += 1
        total += int.from_bytes(hashlib.blake2b(line.encode(), digest_size=16).digest(), "big")
    return count, total


def compare_table(table: str) -> tuple[str, tuple, tuple]:
    """Xuất bảng từ SQL Server bằng bcp rồi so dấu vân tay với SQLite."""
    with closing(open_source()) as db, tempfile.TemporaryDirectory() as folder:
        columns = [(name, kind) for _, name, kind, *_ in db.execute(f"PRAGMA table_info({table})")]
        if table == "meta_column":  # data_type được thay bằng kiểu dữ liệu của SQL Server
            columns = [c for c in columns if c[0] != "data_type"]
        real = [i for i, (_, kind) in enumerate(columns) if kind == "REAL"]

        def clean(fields: list[str]) -> str:
            for i in real:
                fields[i] = fields[i] and str(float(fields[i]))
            return "\t".join(fields)

        exported = Path(folder) / "t.tsv"
        select = ",".join(f"CONVERT(VARCHAR(19),{c},120)" if c in ("started_at", "finished_at") else c for c, _ in columns)
        subprocess.run(["bcp", f"SELECT {select} FROM {DATABASE}.dbo.{table}", "queryout", str(exported), "-S", SERVER, "-T",
                        "-c", "-C", "65001", "-t", "0x09", "-r", "0x0a"], capture_output=True, check=True)
        with exported.open(encoding="utf-8", newline="\n") as file:
            actual = fingerprint(clean(line[:-1].split("\t")) for line in file)
        source = db.execute(f"SELECT {','.join(c for c, _ in columns)} FROM {table}")
        return table, fingerprint(clean([encode(v) for v in row]) for row in source), actual


class SqlServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("sqlcmd"):
            raise unittest.SkipTest("không có sqlcmd")
        try:
            sqlcmd(SERVER, DATABASE, query="SELECT 1;")
        except SqlServerError:
            raise unittest.SkipTest(f"không kết nối được {DATABASE}")

    def test_queries_match_sqlite(self):
        with closing(open_source()) as db:
            for lite_path, tsql_path in PAIRS:
                lite, tsql = queries(lite_path), queries(tsql_path)
                self.assertEqual(lite.keys(), tsql.keys())
                for code in lite:
                    with self.subTest(code):
                        expected = comparable(db.execute(lite[code]).fetchall())
                        self.assertTrue(expected)
                        self.assertEqual(expected, comparable(sqlcmd(SERVER, DATABASE, query=tsql[code])))

    def test_every_row_matches_sqlite(self):
        with closing(open_source()) as db:
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'")]
        self.assertEqual(len(tables), 34)
        tables.sort(key=lambda t: t not in ("stg_trans", "fact_transaction"))  # bảng lớn chạy trước
        with ProcessPoolExecutor(3) as pool:
            for table, expected, actual in pool.map(compare_table, tables):
                with self.subTest(table):
                    self.assertEqual(expected, actual)

    def test_foreign_keys_are_trusted(self):
        rows = sqlcmd(SERVER, DATABASE, query="SELECT COUNT(*) FROM sys.foreign_keys WHERE is_not_trusted=0 AND is_disabled=0;")
        self.assertEqual(rows, [["43"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
