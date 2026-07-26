"""SQLite storage for shop request snapshots."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent / "data" / "shop_status.db"

STATUS_MAP = {
    "DOCUMENT_REQUEST_STATUS_REQUESTED": "Requested",
    "DOCUMENT_REQUEST_STATUS_PENDING": "Pending",
    "DOCUMENT_REQUEST_STATUS_APPROVED": "Approved",
    "DOCUMENT_REQUEST_STATUS_REJECTED": "Rejected",
    "REQUESTED": "Requested",
    "PENDING": "Pending",
    "APPROVED": "Approved",
    "REJECTED": "Rejected",
}

STATUS_ORDER = ["Requested", "Pending", "Approved", "Rejected"]
STATUS_COLORS = {
    "Requested": "#3b82f6",
    "Pending": "#f59e0b",
    "Approved": "#22c55e",
    "Rejected": "#ef4444",
}

BUSINESS_TYPES = ["Individual", "Corporate"]
BUSINESS_TYPE_COLORS = {
    "Individual": "#C8102E",
    "Corporate": "#8B0000",
    "Unknown": "#94a3b8",
}


def normalize_status(raw: str | None) -> str:
    if not raw:
        return "Unknown"
    key = str(raw).strip().upper()
    if key in STATUS_MAP:
        return STATUS_MAP[key]
    for k, v in STATUS_MAP.items():
        if k in key or key in k:
            return v
    short = key.replace("DOCUMENT_REQUEST_STATUS_", "").title()
    return short if short else "Unknown"


def normalize_business_type(raw: str | None) -> str:
    if not raw:
        return "Unknown"
    key = str(raw).strip().lower()
    if key in ("individual", "indiv", "บุคคล", "บุคคลธรรมดา"):
        return "Individual"
    if key in ("corporation", "corporate", "corp", "นิติบุคคล", "company"):
        return "Corporate"
    if "individ" in key:
        return "Individual"
    if "corp" in key or "compan" in key:
        return "Corporate"
    return str(raw).strip().title() or "Unknown"


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_date TEXT NOT NULL UNIQUE,
                source_filename TEXT,
                uploaded_at TEXT NOT NULL,
                total_rows INTEGER NOT NULL DEFAULT 0,
                summary_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id INTEGER NOT NULL,
                request_id TEXT NOT NULL,
                row_no TEXT,
                shop_id TEXT,
                shop_name TEXT,
                is_verified INTEGER,
                status TEXT NOT NULL,
                business_type TEXT,
                detail TEXT,
                created_at TEXT,
                deadline_at TEXT,
                FOREIGN KEY (snapshot_id) REFERENCES snapshots(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_records_snapshot ON records(snapshot_id);
            CREATE INDEX IF NOT EXISTS idx_records_request ON records(request_id);
            CREATE INDEX IF NOT EXISTS idx_records_status ON records(status);
            """
        )
        # migrate older DBs
        cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(records)").fetchall()
        }
        if "business_type" not in cols:
            conn.execute("ALTER TABLE records ADD COLUMN business_type TEXT")
        if "row_no" not in cols:
            conn.execute("ALTER TABLE records ADD COLUMN row_no TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_records_biz ON records(business_type)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_records_row_no ON records(row_no)"
        )


def snapshot_exists(snapshot_date: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM snapshots WHERE snapshot_date = ?", (snapshot_date,)
        ).fetchone()
        return row is not None


def save_snapshot(
    snapshot_date: str,
    source_filename: str,
    rows: list[dict[str, Any]],
    replace: bool = True,
) -> int:
    """Save a full snapshot. Returns snapshot id."""
    summary = _build_summary(rows)
    uploaded_at = datetime.now().isoformat(timespec="seconds")

    with get_conn() as conn:
        if replace:
            existing = conn.execute(
                "SELECT id FROM snapshots WHERE snapshot_date = ?", (snapshot_date,)
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM records WHERE snapshot_id = ?", (existing["id"],))
                conn.execute("DELETE FROM snapshots WHERE id = ?", (existing["id"],))

        cur = conn.execute(
            """
            INSERT INTO snapshots (snapshot_date, source_filename, uploaded_at, total_rows, summary_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                snapshot_date,
                source_filename,
                uploaded_at,
                len(rows),
                json.dumps(summary, ensure_ascii=False),
            ),
        )
        snapshot_id = int(cur.lastrowid)

        conn.executemany(
            """
            INSERT INTO records (
                snapshot_id, request_id, row_no, shop_id, shop_name, is_verified,
                status, business_type, detail, created_at, deadline_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    snapshot_id,
                    r.get("request_id") or "",
                    r.get("row_no") or "",
                    r.get("shop_id"),
                    r.get("shop_name"),
                    1 if r.get("is_verified") else 0,
                    r.get("status") or "Unknown",
                    r.get("business_type") or "Unknown",
                    r.get("detail"),
                    r.get("created_at"),
                    r.get("deadline_at"),
                )
                for r in rows
            ],
        )
        return snapshot_id


def list_snapshots() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, snapshot_date, source_filename, uploaded_at, total_rows, summary_json
            FROM snapshots
            ORDER BY snapshot_date DESC
            """
        ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["summary"] = json.loads(item.pop("summary_json") or "{}")
        result.append(item)
    return result


def get_snapshot(snapshot_date: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, snapshot_date, source_filename, uploaded_at, total_rows, summary_json
            FROM snapshots WHERE snapshot_date = ?
            """,
            (snapshot_date,),
        ).fetchone()
    if not row:
        return None
    item = dict(row)
    item["summary"] = json.loads(item.pop("summary_json") or "{}")
    return item


def get_records(
    snapshot_date: str,
    business_type: str | None = None,
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        snap = conn.execute(
            "SELECT id FROM snapshots WHERE snapshot_date = ?", (snapshot_date,)
        ).fetchone()
        if not snap:
            return []
        if business_type and business_type not in ("All", "ทั้งหมด", ""):
            rows = conn.execute(
                """
                SELECT request_id, row_no, shop_id, shop_name, is_verified, status,
                       business_type, detail, created_at, deadline_at
                FROM records
                WHERE snapshot_id = ? AND business_type = ?
                """,
                (snap["id"], business_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT request_id, row_no, shop_id, shop_name, is_verified, status,
                       business_type, detail, created_at, deadline_at
                FROM records WHERE snapshot_id = ?
                """,
                (snap["id"],),
            ).fetchall()
    return [dict(r) for r in rows]


def get_status_map(snapshot_date: str) -> dict[str, str]:
    with get_conn() as conn:
        snap = conn.execute(
            "SELECT id FROM snapshots WHERE snapshot_date = ?", (snapshot_date,)
        ).fetchone()
        if not snap:
            return {}
        rows = conn.execute(
            "SELECT request_id, status FROM records WHERE snapshot_id = ?",
            (snap["id"],),
        ).fetchall()
    return {r["request_id"]: r["status"] for r in rows}


def get_record_map(snapshot_date: str) -> dict[str, dict[str, Any]]:
    records = get_records(snapshot_date)
    return {r["request_id"]: r for r in records if r.get("request_id")}


def delete_snapshot(snapshot_date: str) -> bool:
    with get_conn() as conn:
        snap = conn.execute(
            "SELECT id FROM snapshots WHERE snapshot_date = ?", (snapshot_date,)
        ).fetchone()
        if not snap:
            return False
        conn.execute("DELETE FROM records WHERE snapshot_id = ?", (snap["id"],))
        conn.execute("DELETE FROM snapshots WHERE id = ?", (snap["id"],))
        return True


def summary_status_counts(summary: dict[str, Any]) -> dict[str, int]:
    """Flatten status counts from summary (ignore nested keys)."""
    out = {}
    for s in STATUS_ORDER:
        out[s] = int(summary.get(s, 0) or 0)
    if summary.get("Unknown"):
        out["Unknown"] = int(summary["Unknown"])
    return out


def summary_by_type(summary: dict[str, Any]) -> dict[str, dict[str, int]]:
    raw = summary.get("by_business_type") or {}
    return raw if isinstance(raw, dict) else {}


def filter_summary_for_type(summary: dict[str, Any], business_type: str | None) -> dict[str, int]:
    if not business_type or business_type in ("All", "ทั้งหมด"):
        return summary_status_counts(summary)
    by_type = summary_by_type(summary)
    if business_type in by_type:
        sub = by_type[business_type]
        return {s: int(sub.get(s, 0) or 0) for s in STATUS_ORDER}
    return {s: 0 for s in STATUS_ORDER}


def _empty_status_counts() -> dict[str, int]:
    return {s: 0 for s in STATUS_ORDER}


def _build_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary = _empty_status_counts()
    summary["Unknown"] = 0
    by_type: dict[str, dict[str, int]] = {}
    type_totals: dict[str, int] = {}

    for r in rows:
        st = r.get("status") or "Unknown"
        bt = r.get("business_type") or "Unknown"

        if st in summary:
            summary[st] += 1
        else:
            summary["Unknown"] = summary.get("Unknown", 0) + 1

        if bt not in by_type:
            by_type[bt] = _empty_status_counts()
            by_type[bt]["Unknown"] = 0
        if st in by_type[bt]:
            by_type[bt][st] += 1
        else:
            by_type[bt]["Unknown"] = by_type[bt].get("Unknown", 0) + 1
        type_totals[bt] = type_totals.get(bt, 0) + 1

    if summary.get("Unknown") == 0:
        summary.pop("Unknown", None)
    for bt, counts in by_type.items():
        if counts.get("Unknown") == 0:
            counts.pop("Unknown", None)
        counts["total"] = type_totals.get(bt, 0)

    summary["by_business_type"] = by_type
    summary["type_totals"] = type_totals
    return summary


def date_to_iso(d: date | str) -> str:
    if isinstance(d, date):
        return d.isoformat()
    return str(d)[:10]
