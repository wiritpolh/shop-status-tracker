"""Load team tracking sheet (Recheck Approved) from Google Sheets or uploaded CSV."""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

CACHE_PATH = Path(__file__).parent / "data" / "team_sheet_cache.json"

# ชีตติดตามงานทีม (Individual + Corporation) — primary key = No
DEFAULT_SHEET_ID = "1XOZ47fhQ5qnv_DNvq6wvCqkfCcdueWWHYmGa34Vye3Q"
DEFAULT_SHEETS = ("Individual", "Corporation")
DEFAULT_SHEET_URL = (
    f"https://docs.google.com/spreadsheets/d/{DEFAULT_SHEET_ID}/edit"
)

# Team status labels
TEAM_STATUS_NEED_DOCS = "ขอเอกสารเพิ่มเติม"
TEAM_STATUS_COMPLETE = "เอกสารครบถ้วน"
TEAM_STATUS_REJECTED = "ปฏิเสธร้านค้า"
TEAM_STATUS_OTHER = "อื่นๆ"


def extract_sheet_id(url_or_id: str) -> str:
    s = (url_or_id or "").strip()
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9-_]{20,}", s):
        return s
    return DEFAULT_SHEET_ID


def fetch_sheet_csv(sheet_id: str, sheet_name: str, timeout: int = 120) -> str:
    url = (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?"
        f"tqx=out:csv&sheet={urllib.parse.quote(sheet_name)}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _row_get(row: dict[str, str], *keys: str) -> str:
    # exact
    for k in keys:
        if k in row and row[k] is not None:
            return str(row[k]).strip()
    # case-insensitive / strip keys
    lower = {(k or "").strip().lower(): v for k, v in row.items()}
    for k in keys:
        v = lower.get(k.lower())
        if v is not None:
            return str(v).strip()
    return ""


def parse_team_csv(
    text: str,
    business_type: str,
    sheet_name: str = "",
) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, Any]] = []
    for raw in reader:
        clean = {(k or "").strip(): (v if v is not None else "") for k, v in raw.items()}
        shop = _row_get(clean, "Shopname", "shopname", "Shop Name", "ชื่อร้าน")
        status = _row_get(clean, "Status", "status", "สถานะ")
        docs = _row_get(clean, "เอกสารที่ขอ", "docs", "Documents")
        remark = _row_get(clean, "Remark", "remark", "หมายเหตุ")
        pic = _row_get(clean, "PIC", "pic")
        tel = _row_get(clean, "Tel", "tel", "Phone")
        no = _row_get(clean, "No", "NO", "no")
        note = _row_get(clean, "Note", "note")
        # ต้องมีอย่างน้อย No หรือชื่อร้าน
        if not shop and not no:
            continue
        # ทำความสะอาด No (เช่น 7.0 → 7)
        no = str(no).strip()
        if no.endswith(".0") and no[:-2].lstrip("-").isdigit():
            no = no[:-2]
        rows.append(
            {
                "no": no,
                "shop_name": shop or f"(No {no})",
                "status": status,
                "docs_requested": docs,
                "remark": remark,
                "pic": pic,
                "tel": tel,
                "note": note,
                "business_type": business_type,
                "sheet": sheet_name or business_type,
            }
        )
    return rows


def load_team_from_google(
    sheet_id_or_url: str = DEFAULT_SHEET_ID,
    sheets: tuple[str, ...] = DEFAULT_SHEETS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    sheet_id = extract_sheet_id(sheet_id_or_url)
    all_rows: list[dict[str, Any]] = []
    per_sheet: dict[str, int] = {}
    for name in sheets:
        biz = "Individual" if "individ" in name.lower() else "Corporate"
        if "corp" in name.lower():
            biz = "Corporate"
        text = fetch_sheet_csv(sheet_id, name)
        rows = parse_team_csv(text, business_type=biz, sheet_name=name)
        per_sheet[name] = len(rows)
        all_rows.extend(rows)

    meta = {
        "sheet_id": sheet_id,
        "sheets": list(sheets),
        "per_sheet": per_sheet,
        "total": len(all_rows),
        "loaded_at": datetime.now().isoformat(timespec="seconds"),
        "source": "google",
        "url": f"https://docs.google.com/spreadsheets/d/{sheet_id}",
    }
    return all_rows, meta


def save_team_cache(rows: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "rows": rows}
    CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load_team_cache() -> tuple[list[dict[str, Any]], dict[str, Any]] | None:
    if not CACHE_PATH.exists():
        return None
    try:
        payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        return payload.get("rows") or [], payload.get("meta") or {}
    except (json.JSONDecodeError, OSError):
        return None


def load_team_from_upload(
    file_bytes: bytes,
    filename: str = "",
    business_type: str = "Unknown",
) -> list[dict[str, Any]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp874", "latin-1"):
        try:
            text = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = file_bytes.decode("utf-8", "replace")
    # guess type from filename
    low = filename.lower()
    if "individ" in low:
        business_type = "Individual"
    elif "corp" in low:
        business_type = "Corporate"
    return parse_team_csv(text, business_type=business_type, sheet_name=filename)
