from pathlib import Path
from collections import Counter
import datetime as dt

p = Path(__file__).resolve().parent.parent / "data" / "UserBehavior.csv"
n = 0
bad_cols = 0
types = Counter()
seen = set()
dup = 0
tmin = tmax = None
users = set()
cats = set()
with p.open("r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        parts = line.split(",")
        n += 1
        if len(parts) != 6:
            bad_cols += 1
            continue
        uid, iid, cid, bt, ts = parts[0], parts[1], parts[2], parts[3], parts[4]
        types[bt] += 1
        users.add(uid)
        cats.add(cid)
        key = (uid, iid, cid, bt, ts)
        if key in seen:
            dup += 1
        else:
            seen.add(key)
        try:
            t = int(ts)
            if tmin is None or t < tmin:
                tmin = t
            if tmax is None or t > tmax:
                tmax = t
        except ValueError:
            pass

print("rows:", n, "bad_cols:", bad_cols)
print("types:", types)
print("unique users:", len(users), "unique categories:", len(cats))
print("duplicate 5-field rows:", dup)
print("tmin:", dt.datetime.fromtimestamp(tmin), "tmax:", dt.datetime.fromtimestamp(tmax))
