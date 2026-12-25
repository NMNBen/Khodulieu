"""Create convenient delivery archives from the checked real-data project."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
DATA_ZIP = OUT / "PKDD99_8_CSV_du_lieu_that.zip"
FULL_ZIP = OUT / "Czech_Bank_DW_tron_bo.zip"


with ZipFile(DATA_ZIP, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
    for path in sorted((ROOT / "data" / "raw").iterdir()):
        if path.is_file():
            z.write(path, f"PKDD99_data/{path.name}")
print(f"Created {DATA_ZIP.name}: {DATA_ZIP.stat().st_size:,} bytes", flush=True)

exclude_dirs = {".git", "__pycache__"}
with ZipFile(FULL_ZIP, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or any(part in exclude_dirs for part in path.relative_to(ROOT).parts):
            continue
        if path.name.startswith("~$") or path.name == "thu.sqlite" or path.suffix == ".tmp":
            continue
        z.write(path, Path("Czech_Bank_DW") / path.relative_to(ROOT))
print(f"Created {FULL_ZIP.name}: {FULL_ZIP.stat().st_size:,} bytes", flush=True)
