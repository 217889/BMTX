from pathlib import Path
import py7zr

base = Path(__file__).resolve().parent.parent
arc = base / "data" / "UserBehavior.7z"
out = base / "data"
with py7zr.SevenZipFile(arc, mode="r") as z:
    print("entries:", z.getnames())
    z.extractall(path=out)

for p in sorted(out.rglob("*")):
    if p.is_file():
        print(p, round(p.stat().st_size / 1024 / 1024, 2), "MB")
