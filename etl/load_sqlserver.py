"""Chuyển kho từ warehouse/bank_dw.sqlite sang SQL Server (cơ sở dữ liệu CzechBankDW).

    python etl/load_sqlserver.py                        nạp vào localhost\\SQLEXPRESS
    python etl/load_sqlserver.py --server TEN_MAY\\TEN_INSTANCE

Cần SQL Server 2019 trở lên cùng hai công cụ sqlcmd và bcp; đăng nhập bằng Windows Authentication.
Mỗi lần chạy, CzechBankDW được xóa và dựng lại từ kho SQLite. Chương trình từ chối xóa một
cơ sở dữ liệu trùng tên nhưng không do chính nó tạo ra.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from itertools import repeat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "warehouse" / "bank_dw.sqlite"
SCRIPTS = ROOT / "sqlserver"
QA = ROOT / "qa" / "sqlserver_summary.json"
DATABASE = "CzechBankDW"
MARKER = "CzechBankDW_NguonNap"  # thuộc tính đánh dấu CSDL do chương trình này tạo


class SqlServerError(RuntimeError):
    pass


def sqlcmd(server: str, database: str, *, query: str | None = None, script: Path | None = None) -> list[list[str]]:
    """Chạy một câu lệnh hoặc một tệp .sql, trả về các dòng kết quả đã tách cột."""
    with tempfile.TemporaryDirectory() as folder:
        source, output = Path(folder) / "in.sql", Path(folder) / "out.txt"
        text = script.read_text(encoding="utf-8-sig") if script else "SET NOCOUNT ON;\n" + query
        source.write_text(text, encoding="utf-8")
        run = subprocess.run(["sqlcmd", "-S", server, "-d", database, "-E", "-C", "-I", "-b", "-l", "15", "-f", "65001",
                              "-W", "-h", "-1", "-s", "\t", "-i", str(source), "-o", str(output)],
                             capture_output=True, text=True, errors="replace")
        result = output.read_text(encoding="utf-8-sig", errors="replace") if output.exists() else ""
    if run.returncode:
        raise SqlServerError((result + run.stderr).strip())
    return [line.split("\t") for line in result.splitlines() if line.strip()]


def open_source() -> sqlite3.Connection:
    return sqlite3.connect(f"{SOURCE.as_uri()}?mode=ro", uri=True)


def create_database(server: str) -> None:
    if sqlcmd(server, "master", query=f"SELECT 1 WHERE DB_ID('{DATABASE}') IS NOT NULL;"):
        if not sqlcmd(server, DATABASE, query=f"SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='{MARKER}';"):
            raise SqlServerError(f"Đã có cơ sở dữ liệu {DATABASE} không do chương trình này tạo. Không xóa, dừng lại.")
        sqlcmd(server, "master", query=f"ALTER DATABASE {DATABASE} SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE {DATABASE};")
    # UTF8: chuỗi tiếng Việt vẫn đúng khi quên tiền tố N. Không dùng collation Vietnamese vì nó
    # coi "Tr", "Ch"... là một chữ cái, khiến LIKE 'T%' bỏ sót "Trả nợ vay".
    sqlcmd(server, "master", query=f"CREATE DATABASE {DATABASE} COLLATE Latin1_General_100_CI_AS_SC_UTF8;")
    sqlcmd(server, "master", query=f"ALTER DATABASE {DATABASE} SET RECOVERY SIMPLE;")
    sqlcmd(server, DATABASE, query=f"EXEC sp_addextendedproperty N'{MARKER}', N'etl/load_sqlserver.py';")


def encode(value) -> str:
    """Theo quy ước của bcp: trường trống là NULL, ký tự NUL là chuỗi rỗng."""
    if value is None:
        return ""
    return str(value) or "\0"


def load_table(server: str, table: str, folder: Path) -> tuple[str, int, float]:
    begin, count, data = time.perf_counter(), 0, folder / f"{table}.tsv"
    with closing(open_source()) as db, data.open("w", encoding="utf-8", newline="") as out:
        for row in db.execute(f"SELECT * FROM {table}"):
            fields = [encode(v) for v in row]
            line = "\t".join(fields)
            if line.count("\t") != len(fields) - 1 or "\n" in line:
                raise SqlServerError(f"{table}: dữ liệu chứa ký tự phân cách")
            out.write(line + "\n")
            count += 1
    # CHECK_CONSTRAINTS: mặc định bcp bỏ qua ràng buộc CHECK.
    run = subprocess.run(["bcp", f"{DATABASE}.dbo.{table}", "in", str(data), "-S", server, "-T", "-c", "-C", "65001",
                          "-t", "0x09", "-r", "0x0a", "-k", "-m", "1", "-h", "TABLOCK,CHECK_CONSTRAINTS"],
                         capture_output=True, text=True, errors="replace")
    data.unlink()
    if run.returncode or "Error =" in run.stdout + run.stderr:
        raise SqlServerError(f"{table}: {(run.stdout + run.stderr).strip()}")
    return table, count, time.perf_counter() - begin


def table_checksum(server: str, table: str, types: dict[str, str]) -> list[str]:
    """So từng cột của một bảng giữa hai kho: số dòng, số giá trị khác NULL,
    và tổng (cột số) hoặc tổng độ dài (cột chữ). Mỗi kho chỉ quét bảng một lượt."""
    lite, tsql = ["COUNT(*)"], ["COUNT_BIG(*)"]
    for column, kind in types.items():
        if kind in ("int", "bigint"):
            a, b = f"SUM({column})", f"SUM(CAST({column} AS DECIMAL(38,0)))"
        elif kind == "decimal":  # cột thập phân có tối đa 4 chữ số lẻ
            a, b = f"ROUND(SUM({column})*10000)", f"SUM(CAST({column} AS DECIMAL(38,4)))*10000"
        elif kind == "nvarchar":
            a, b = f"SUM(LENGTH({column}))", f"SUM(CAST(DATALENGTH({column}) AS BIGINT))/2"
        elif kind in ("date", "datetime2"):
            a, b = f"SUM(LENGTH({column}))", f"SUM(CAST(LEN(CONVERT(VARCHAR(19),{column},120)) AS BIGINT))"
        else:
            a, b = f"SUM(LENGTH({column}))", f"SUM(CAST(DATALENGTH({column}) AS BIGINT))"
        lite += [f"COUNT({column})", f"CAST(COALESCE({a},0) AS INTEGER)"]
        tsql += [f"COUNT_BIG({column})", f"CAST(COALESCE({b},0) AS DECIMAL(38,0))"]
    with closing(open_source()) as db:
        expected = db.execute(f"SELECT {', '.join(lite)} FROM {table}").fetchone()
    actual = tuple(map(int, sqlcmd(server, DATABASE, query=f"SELECT {', '.join(tsql)} FROM {table};")[0]))
    if expected[0] != actual[0]:
        return [f"{table}: SQLite {expected[0]} dòng, SQL Server {actual[0]} dòng"]
    return [f"{table}.{column}: SQLite {expected[i:i + 2]}, SQL Server {actual[i:i + 2]}"
            for i, column in zip(range(1, len(expected), 2), types) if expected[i:i + 2] != actual[i:i + 2]]


def main() -> None:
    parser = argparse.ArgumentParser(description="Chuyển kho SQLite sang SQL Server")
    parser.add_argument("--server", default=r"localhost\SQLEXPRESS")
    server = parser.parse_args().server
    for tool in ("sqlcmd", "bcp"):
        if not shutil.which(tool):
            raise SqlServerError(f"Không tìm thấy {tool}. Hãy cài Microsoft Command Line Utilities for SQL Server.")
    if not SOURCE.exists():
        raise SqlServerError("Chưa có warehouse/bank_dw.sqlite. Hãy chạy python etl/build_warehouse.py trước.")
    begin = time.perf_counter()
    create_database(server)
    sqlcmd(server, DATABASE, script=SCRIPTS / "01_schema.sql")
    print(f"Đã tạo {DATABASE} trên {server}")
    with closing(open_source()) as db, tempfile.TemporaryDirectory() as folder:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'")]
        # Bảng lớn nạp trước để các tiến trình song song kết thúc gần cùng lúc.
        tables = sorted(names, key=lambda t: -db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        total = 0
        with ProcessPoolExecutor(4) as pool:
            for table, count, seconds in pool.map(load_table, repeat(server), tables, repeat(Path(folder))):
                total += count
                print(f"  {table:<28}{count:>10,} dòng  {seconds:5.1f} s")
            sqlcmd(server, DATABASE, script=SCRIPTS / "02_constraints.sql")
            print(f"Đã tạo khóa ngoại và chỉ mục ({time.perf_counter() - begin:.0f} giây từ lúc bắt đầu)")
            types: dict[str, dict[str, str]] = {t: {} for t in tables}
            for table, column, kind in sqlcmd(server, DATABASE, query=
                    "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS ORDER BY TABLE_NAME, ORDINAL_POSITION;"):
                types[table][column] = kind
            del types["meta_column"]["data_type"]  # đã được thay bằng kiểu dữ liệu của SQL Server
            errors = sum(pool.map(table_checksum, repeat(server), tables, (types[t] for t in tables)), [])
    if errors:
        raise SqlServerError("Hai kho không khớp:\n" + "\n".join(errors))
    print(f"Đối chiếu {sum(map(len, types.values()))} cột của {len(tables)} bảng: khớp toàn bộ")
    keys, bad = sqlcmd(server, DATABASE, query="SELECT COUNT(*), SUM(CAST(is_not_trusted AS INT)) FROM sys.foreign_keys;")[0]
    print(f"Khóa ngoại: {keys}, chưa được kiểm tra: {bad}")
    seconds = round(time.perf_counter() - begin)
    version, edition = sqlcmd(server, DATABASE, query=
        "SELECT CAST(SERVERPROPERTY('ProductVersion') AS VARCHAR(30)), CAST(SERVERPROPERTY('Edition') AS VARCHAR(60));")[0]
    QA.write_text(json.dumps({"database": DATABASE, "version": version, "edition": edition, "tables": len(tables), "rows": total,
                              "columns_compared": sum(map(len, types.values())), "foreign_keys": int(keys),
                              "foreign_keys_untrusted": int(bad), "seconds": seconds}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Hoàn tất sau {seconds} giây")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        main()
    except SqlServerError as error:
        sys.exit(f"LỖI: {error}")
