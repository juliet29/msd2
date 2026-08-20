import json
import re
import sys
from collections import Counter
from pathlib import Path

CATEGORY_ORDER = [
    "FIX:ROTATE",
    "FIX:ORTHO",
    "FIX:SIMPLIFY",
    "FIX:XPLAN",
    "FIX:XMOVE",
    "FIX:YPLAN",
    "FIX:YMOVE",
    "FIX:RECONCILE",
    "TOO_FEW_OPENINGS",
    "DROPPED_ENTRANCE_DOOR",
    "SINGLE_SIDE",
    "BUILD",
    "RUN",
    "SUCCEEDED",
]

report_dir = Path(
    sys.argv[1]
    if len(sys.argv) > 1
    else "/scratch/users/jnwagwu/msd2/test_msd/batch_reports"
)

pattern = sys.argv[2] if len(sys.argv) > 2 else "shard*_bix*.json"

report_paths = sorted(report_dir.glob(pattern))
totals = Counter()
shards = set()
n_cases = 0
skipped = 0
for path in report_paths:
    try:
        report = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        skipped += 1
        continue
    shard_match = re.search(r"s(?:hard)?(\d+)_bix", path.name)
    if shard_match:
        shards.add(shard_match.group(1))
    n_cases += report["n_cases"]
    for category, count in report["failure_summary"].items():
        totals[category] += count

header = f"reports: {len(report_paths)}   shards reporting: {len(shards)}   cases: {n_cases}"
if skipped:
    header += f"   (skipped {skipped} unreadable)"
print(header)
print("-" * 46)

width = max((len(c) for c in CATEGORY_ORDER), default=0)
for category in CATEGORY_ORDER:
    if category in totals:
        count = totals[category]
        print(f"  {category:<{width}}  {count:>5}  {count / n_cases:6.1%}")
for category in sorted(set(totals) - set(CATEGORY_ORDER)):
    print(f"  {category:<{width}}  {totals[category]:>5}  (uncategorized)")

print("-" * 46)
if n_cases:
    succeeded = totals.get("SUCCEEDED", 0)
    fix_fail = sum(v for k, v in totals.items() if k.startswith("FIX:"))
    print(f"  SUCCEEDED      {succeeded}/{n_cases} = {succeeded / n_cases:.1%}")
    print(f"  polyfix fails  {fix_fail}/{n_cases} = {fix_fail / n_cases:.1%}")
