"""Vẽ ba sơ đồ của báo cáo: quan hệ nguồn, kiến trúc và quy trình ETL."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

OUT = Path(__file__).parent / "figures"
BLUE, WASH, INK, GRAY, ORANGE = "#257de0", "#eaf2fd", "#191919", "#666666", "#f47230"
plt.rcParams["font.family"] = "Segoe UI"


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w / 10, h / 10))
    ax.set_xlim(0, w), ax.set_ylim(h, 0), ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=200, facecolor="white")
    plt.close(fig)


def entity(ax, x, y, name, rows, w=22):
    h = 4 + 2.7 * len(rows) + .8
    ax.add_patch(Rectangle((x, y), w, h, fc="white", ec="#9aa7b8", lw=1))
    ax.add_patch(Rectangle((x, y), w, 4, fc=BLUE, ec=BLUE))
    ax.text(x + 1, y + 2.1, name, color="white", weight="bold", size=10.5, va="center")
    for i, (column, key) in enumerate(rows):
        ax.text(x + 1, y + 5.6 + 2.7 * i, column, size=9, va="center", color=INK)
        ax.text(x + w - 1, y + 5.6 + 2.7 * i, key, size=8.5, va="center", ha="right", color=BLUE, weight="bold")


def link(ax, points, one, many):
    ax.plot(*zip(*points), color=GRAY, lw=1.2, zorder=0)
    ax.text(*one, "1", size=9.5, color=GRAY, ha="center", va="center")
    ax.text(*many, "n", size=9.5, color=GRAY, ha="center", va="center")


def source_erd():
    fig, ax = canvas(112, 74)
    entity(ax, 2, 3, "client", [("client_id", "PK"), ("birth_number", ""), ("district_id", "FK")])
    entity(ax, 45, 3, "district", [("A1 (mã quận/huyện)", "PK"), ("A2, A3 (tên, vùng)", ""), ("A4 … A16", "")])
    entity(ax, 2, 32, "disp", [("disp_id", "PK"), ("client_id", "FK"), ("account_id", "FK"), ("type", "")])
    entity(ax, 45, 31, "account", [("account_id", "PK"), ("district_id", "FK"), ("frequency", ""), ("date", "")])
    entity(ax, 2, 58, "card", [("card_id", "PK"), ("disp_id", "FK"), ("type, issued", "")])
    entity(ax, 88, 3, "loan", [("loan_id", "PK"), ("account_id", "FK"), ("date, amount", ""), ("duration, payments", ""), ("status", "")])
    entity(ax, 88, 27, "trans", [("trans_id", "PK"), ("account_id", "FK"), ("date, type", ""), ("operation, k_symbol", ""), ("amount, balance", ""), ("bank, account", "")])
    entity(ax, 88, 54, "order", [("order_id", "PK"), ("account_id", "FK"), ("bank_to, account_to", ""), ("amount, k_symbol", "")])
    link(ax, [(24, 9), (45, 9)], (43.5, 7.5), (25.5, 7.5))
    link(ax, [(13, 15.9), (13, 32)], (14.6, 17.8), (14.6, 30.2))
    link(ax, [(56, 15.9), (56, 31)], (57.6, 17.8), (57.6, 29.2))
    link(ax, [(24, 39), (45, 39)], (43.5, 37.5), (25.5, 37.5))
    link(ax, [(13, 47.6), (13, 58)], (14.6, 49.4), (14.6, 56.2))
    link(ax, [(67, 36), (77, 36), (77, 11), (88, 11)], (68.6, 34.4), (86.4, 9.4))
    link(ax, [(67, 39), (88, 39)], (68.6, 40.8), (86.4, 37.4))
    link(ax, [(67, 43), (77, 43), (77, 62), (88, 62)], (68.6, 44.8), (86.4, 60.4))
    save(fig, "source_erd")


def block(ax, x, y, w, h, title, lines, fill=WASH, edge=BLUE, ink=INK):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", fc=fill, ec=edge, lw=1.2))
    ax.text(x + w / 2, y + 3.4, title, size=11, weight="bold", ha="center", va="center", color=ink)
    for i, t in enumerate(lines):
        ax.text(x + w / 2, y + 7.6 + 3.1 * i, t, size=9, ha="center", va="center", color=ink)


def arrow(ax, a, b, color=GRAY):
    ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4, shrinkA=0, shrinkB=0))


def architecture():
    fig, ax = canvas(120, 61)
    parts = [("Nguồn", ["8 tệp CSV", "PKDD’99 Financial", "1.079.680 dòng"]), ("Staging", ["8 bảng stg_*", "giữ nguyên chuỗi gốc", "phục vụ đối chiếu"]),
             ("Kho chi tiết", ["6 dimension, 1 bridge", "6 bảng fact", "khóa thay thế, SCD2"]), ("Data mart", ["bảng tổng hợp OLAP", "hồ sơ khách hàng 360", "phân khúc số dư"]),
             ("Phân tích", ["dashboard 6 trang", "truy vấn OLAP, SQL", "báo cáo"])]
    for i, (title, lines) in enumerate(parts):
        block(ax, 2 + 24 * i, 4, 20, 18, title, lines)
        if i:
            arrow(ax, (24 * i - 2, 13), (2 + 24 * i, 13))
    block(ax, 2, 29, 116, 11, "Metadata và kiểm soát", ["mã băm nguồn  ·  nhật ký ETL  ·  watermark  ·  22 quy tắc chất lượng  ·  từ điển dữ liệu"], fill="#f3f4f6", edge="#9aa7b8")
    for i in range(1, 4):
        ax.plot([12 + 24 * i] * 2, [22, 29], color="#9aa7b8", lw=1, ls=(0, (4, 3)))
    block(ax, 2, 48, 116, 11, "Bản triển khai trên SQL Server", ["cơ sở dữ liệu CzechBankDW  ·  đủ 28 bảng  ·  khóa ngoại đầy đủ  ·  columnstore  ·  truy vấn T-SQL"])
    arrow(ax, (60, 40), (60, 48))
    ax.text(61.5, 44, "chuyển bằng bcp, đối chiếu từng cột", size=9, va="center", color=GRAY)
    save(fig, "architecture")


def etl_flow():
    fig, ax = canvas(120, 46)
    steps = [("1. Trích xuất", ["đọc CSV theo lô", "25.000 dòng", "ghi SHA-256"]), ("2. Dimension", ["chuẩn hóa mã", "SCD1, SCD2", "tra khóa thay thế"]),
             ("3. Fact chi tiết", ["lọc theo cửa sổ", "tiền sang cent", "nối đúng phiên bản"]), ("4. Dẫn xuất", ["snapshot tháng", "vòng đời", "data mart"]), ("5. Kiểm tra", ["17 quy tắc bắt buộc", "5 mục ghi nhận"])]
    for i, (title, lines) in enumerate(steps):
        block(ax, 2 + 24 * i, 4, 20, 18, title, lines)
        if i:
            arrow(ax, (24 * i - 2, 13), (2 + 24 * i, 13))
    block(ax, 62, 31, 24, 11, "Đạt", ["thay kho cũ, lưu watermark"], fill="#e5f5e8", edge="#0a8a1c")
    block(ax, 98, 31, 20, 11, "Không đạt", ["hủy tệp tạm, giữ kho cũ"], fill="#fdeaea", edge="#dc3c3d")
    ax.plot([108, 108], [22, 26.5], color=GRAY, lw=1.4)
    ax.plot([74, 108], [26.5, 26.5], color=GRAY, lw=1.4)
    arrow(ax, (74, 26.5), (74, 31)), arrow(ax, (108, 26.5), (108, 31))
    save(fig, "etl_flow")


def main():
    OUT.mkdir(exist_ok=True)
    source_erd(), architecture(), etl_flow()


if __name__ == "__main__":
    main()
