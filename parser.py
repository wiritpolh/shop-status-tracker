"""Parse shop request CSV exports and extract snapshot dates from filenames."""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from typing import Any, BinaryIO

import pandas as pd

from db import normalize_business_type, normalize_status

# shop_requests2007_with_no.csv  -> 20 July (DDMM)
# shop_requests2307_with_no.csv  -> 23 July
# also accept: 2026-07-20, 20-07-2026, 20072026, etc.
FILENAME_DDMM = re.compile(
    r"(?:shop[_-]?requests?)?(\d{2})(\d{2})(?:_with_no)?",
    re.IGNORECASE,
)
FILENAME_ISO = re.compile(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})")
FILENAME_DMY = re.compile(r"(\d{1,2})[-_ ](\d{1,2})[-_ ](20\d{2})")
THAI_MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


def extract_date_from_filename(filename: str, default_year: int | None = None) -> date | None:
    """
    Extract snapshot date from filename.

    Supported patterns:
      - shop_requests2007_with_no.csv  -> DDMM (20 Jul) in default_year / current year
      - 2026-07-20, 20260720
      - 20-07-2026, 20 July 2026
    """
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    stem = name.rsplit(".", 1)[0]
    year = default_year or datetime.now().year

    # ISO full date first (avoids ambiguity)
    m = FILENAME_ISO.search(stem)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d)
        except ValueError:
            pass

    # DD Month YYYY / DD Month
    m = re.search(
        r"(\d{1,2})\s*([A-Za-z]+)\s*(20\d{2})?",
        stem,
    )
    if m:
        day = int(m.group(1))
        mon_name = m.group(2).lower()
        if mon_name in THAI_MONTHS:
            mo = THAI_MONTHS[mon_name]
            y = int(m.group(3)) if m.group(3) else year
            try:
                return date(y, mo, day)
            except ValueError:
                pass

    m = FILENAME_DMY.search(stem)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d)
        except ValueError:
            pass

    # DDMM pattern (e.g. 2007, 2307) — prefer after "requests"
    m = re.search(r"requests?[_-]?(\d{2})(\d{2})", stem, re.IGNORECASE)
    if not m:
        m = FILENAME_DDMM.search(stem)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        # If month invalid as MM but day looks like month, try MMYY style skip
        if 1 <= month <= 12 and 1 <= day <= 31:
            try:
                return date(year, month, day)
            except ValueError:
                pass

    return None


def parse_csv(
    file_obj: BinaryIO | bytes | str,
    filename: str = "",
    snapshot_date: date | None = None,
    year: int | None = None,
) -> tuple[date, list[dict[str, Any]], dict[str, Any]]:
    """
    Parse a shop requests CSV.

    Returns (snapshot_date, rows, meta).
    """
    if snapshot_date is None and filename:
        snapshot_date = extract_date_from_filename(filename, default_year=year)

    if isinstance(file_obj, bytes):
        raw = file_obj
    elif isinstance(file_obj, str):
        with open(file_obj, "rb") as f:
            raw = f.read()
        if not filename:
            filename = file_obj
        if snapshot_date is None:
            snapshot_date = extract_date_from_filename(filename, default_year=year)
    else:
        raw = file_obj.read()
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)

    # Try utf-8 then utf-8-sig then cp874 (Thai Windows)
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp874", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")

    df = pd.read_csv(
        io.StringIO(text),
        dtype=str,
        keep_default_na=False,
        on_bad_lines="skip",
        engine="python",
    )
    # normalize column names
    colmap = {c: c.strip() for c in df.columns}
    df = df.rename(columns=colmap)
    lower = {c.lower(): c for c in df.columns}

    def col(*names: str) -> str | None:
        for n in names:
            if n.lower() in lower:
                return lower[n.lower()]
        return None

    c_id = col("id", "request_id", "requestId")
    c_shop_id = col("shopId", "shop_id")
    c_shop_name = col("shopName", "shop_name")
    c_verified = col("isVerified", "is_verified", "verified")
    c_status = col("status")
    c_biz = col("businessType", "business_type", "business type", "bizType", "type")
    c_no = col("No", "NO", "no", "row_no", "rowNo", "เลขที่")
    c_detail = col("detail")
    c_created = col("createdAt", "created_at")
    c_deadline = col("deadlineAt", "deadline_at")

    if not c_id and not c_shop_id:
        raise ValueError("CSV ต้องมีคอลัมน์ id หรือ shopId")

    if not c_status:
        raise ValueError("CSV ต้องมีคอลัมน์ status")

    def _clean_no(val: object) -> str:
        s = str(val if val is not None else "").strip()
        if not s or s.lower() in ("nan", "none"):
            return ""
        # Excel / pandas may give "10985.0"
        if s.endswith(".0") and s[:-2].replace("-", "").isdigit():
            s = s[:-2]
        return s

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        request_id = str(r[c_id]).strip() if c_id else ""
        if not request_id and c_shop_id:
            request_id = str(r[c_shop_id]).strip()
        if not request_id:
            continue

        verified_raw = str(r[c_verified]).strip().lower() if c_verified else ""
        is_verified = verified_raw in ("true", "1", "yes", "y")
        row_no = _clean_no(r[c_no]) if c_no else ""

        rows.append(
            {
                "request_id": request_id,
                "row_no": row_no,
                "shop_id": str(r[c_shop_id]).strip() if c_shop_id else None,
                "shop_name": str(r[c_shop_name]).strip() if c_shop_name else None,
                "is_verified": is_verified,
                "status": normalize_status(str(r[c_status]) if c_status else ""),
                "business_type": normalize_business_type(
                    str(r[c_biz]) if c_biz else ""
                ),
                "detail": str(r[c_detail]) if c_detail else None,
                "created_at": str(r[c_created]).strip() if c_created else None,
                "deadline_at": str(r[c_deadline]).strip() if c_deadline else None,
            }
        )

    if snapshot_date is None:
        # fallback: max createdAt date or today
        dates = []
        for row in rows:
            ca = row.get("created_at") or ""
            if ca and len(ca) >= 10:
                try:
                    dates.append(date.fromisoformat(ca[:10]))
                except ValueError:
                    pass
        snapshot_date = max(dates) if dates else date.today()

    from collections import Counter

    counts = Counter(r["status"] for r in rows)
    biz_counts = Counter(r["business_type"] for r in rows)
    meta = {
        "filename": filename,
        "total": len(rows),
        "status_counts": dict(counts),
        "business_type_counts": dict(biz_counts),
        "snapshot_date": snapshot_date.isoformat(),
    }
    return snapshot_date, rows, meta
