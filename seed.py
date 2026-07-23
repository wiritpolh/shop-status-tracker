"""Seed database from the Shop request status folder (prefer files with businessType)."""
from pathlib import Path

from db import init_db, list_snapshots, save_snapshot
from parser import parse_csv

FOLDER = Path(r"C:\Users\wirit\OneDrive\Desktop\Shop request status")
YEAR = 2026


def pick_best_csvs(folder: Path) -> list[Path]:
    """
    Prefer newer exports that include businessType (e.g. *_1.csv).
    Group by inferred date from filename and keep the richest file.
    """
    csvs = list(folder.glob("shop_requests*.csv"))
    if not csvs:
        return sorted(folder.glob("*.csv"))

    # Prefer files with _1 or larger size for same day token
    by_key: dict[str, Path] = {}
    for p in csvs:
        # key = digits after requests e.g. 2007 / 2307
        name = p.stem.lower()
        key = name
        for token in ("2007", "2307", "2107", "2207", "2407", "2507", "2607", "2707", "2807", "2907", "3007", "3107"):
            if token in name:
                key = token
                break
        prev = by_key.get(key)
        if prev is None:
            by_key[key] = p
        else:
            # prefer _1 suffix / larger file
            score = (1 if "_1" in p.stem or "business" in p.stem.lower() else 0, p.stat().st_size)
            prev_score = (1 if "_1" in prev.stem or "business" in prev.stem.lower() else 0, prev.stat().st_size)
            if score > prev_score:
                by_key[key] = p
    return sorted(by_key.values(), key=lambda x: x.name)


def main() -> None:
    init_db()
    csvs = pick_best_csvs(FOLDER)
    if not csvs:
        print(f"No CSV in {FOLDER}")
        return
    for p in csvs:
        snap_date, rows, meta = parse_csv(str(p), filename=p.name, year=YEAR)
        save_snapshot(snap_date.isoformat(), p.name, rows, replace=True)
        print(
            f"OK {snap_date} | {p.name} | {meta['total']} rows | "
            f"status={meta['status_counts']} | type={meta.get('business_type_counts')}"
        )
    print("--- snapshots ---")
    for s in list_snapshots():
        print(s["snapshot_date"], s["total_rows"], s["summary"].get("type_totals"), {k: s["summary"].get(k) for k in ("Requested", "Pending", "Approved", "Rejected")})


if __name__ == "__main__":
    main()
