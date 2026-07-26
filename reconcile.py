"""Reconcile team tracking sheet vs system document-request snapshot."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

# Canonical document labels used for gap analysis
DOC_CATALOG = [
    ("หนังสือรับรอง", ["หนังสือรับรอง", "น.ส.", "certificate", "dbd"]),
    ("บัตรประชาชน", ["บัตรประชาชน", "สำเนาบัตร", "id card", "citizen"]),
    ("รูปถือบัตร", ["รูปเจ้าของถือบัตร", "ถือบัตรประชาชน", "selfie", "ถือบัตร"]),
    ("ภพ.20", ["ภพ.20", "ภพ. 20", "ภ.พ.20", "vat", "ภพ20"]),
    ("บอจ.5", ["บอจ.5", "บอจ. 5", "บอ.จ.5", "borjor"]),
    ("เอกสารประกอบ", ["เอกสารประกอบ", "มอก", "อย.", "ใบตัวแทน", "มาตรฐาน"]),
]

TEAM_STATUS_NEED_DOCS = "ขอเอกสารเพิ่มเติม"
TEAM_STATUS_COMPLETE = "เอกสารครบถ้วน"
TEAM_STATUS_REJECTED = "ปฏิเสธร้านค้า"

TEAM_TO_EXPECTED_SYSTEM = {
    TEAM_STATUS_NEED_DOCS: {"Requested", "Pending"},  # still in doc flow
    TEAM_STATUS_COMPLETE: {"Pending", "Approved"},  # should have moved on
    TEAM_STATUS_REJECTED: {"Rejected"},
    "อื่นๆ": set(),  # no strict expectation
    "ระบบตรวจสอบไม่ได้": set(),
    "": set(),
}


def normalize_shop_name(name: str | None) -> str:
    s = (name or "").strip().lower()
    # strip common legal suffixes / prefixes
    for token in (
        "บริษัท",
        "จำกัด",
        "มหาชน",
        "ห้างหุ้นส่วนจำกัด",
        "ห้างหุ้นส่วน",
        "หจก",
        "บจก",
        "บมจ",
        "co.,ltd",
        "co.ltd",
        "ltd",
        "limited",
        "company",
    ):
        s = s.replace(token, "")
    s = re.sub(r"[^\w\u0e00-\u0e7f]+", "", s, flags=re.UNICODE)
    return s


def split_docs(text: str | None) -> list[str]:
    if not text:
        return []
    parts = re.split(r"[,;\n|/]+", text)
    return [p.strip() for p in parts if p.strip()]


def detect_docs(text: str | None) -> set[str]:
    """Map free text to canonical document labels."""
    raw = (text or "").lower()
    found: set[str] = set()
    if not raw:
        return found
    for label, keys in DOC_CATALOG:
        for k in keys:
            if k.lower() in raw:
                found.add(label)
                break
    return found


def parse_created_at(value: str | None) -> datetime:
    """Parse ISO created_at; missing/invalid → datetime.min (ถือว่าเก่าสุด)."""
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    s = str(value).strip()
    if not s:
        return datetime.min.replace(tzinfo=timezone.utc)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        # try date-only
        try:
            dt = datetime.fromisoformat(s[:19])
        except ValueError:
            return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _record_time_key(rec: dict[str, Any]) -> tuple:
    """Sort key: created_at (datetime) is the source of truth for new vs old."""
    return (
        parse_created_at(rec.get("created_at")),
        parse_created_at(rec.get("deadline_at")),
        str(rec.get("request_id") or ""),
    )


def pick_latest_record(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the single record with the newest created_at (or None)."""
    if not records:
        return None
    return max(records, key=_record_time_key)


def normalize_no(value: object) -> str:
    """Normalize team/system No so 10985 / '10985' / '10985.0' match."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s or s.lower() in ("nan", "none"):
        return ""
    if s.endswith(".0") and s[:-2].lstrip("-").isdigit():
        s = s[:-2]
    # strip leading zeros only if pure digits and longer? keep as-is for safety
    return s


def build_system_candidate_index(
    records: list[dict[str, Any]],
) -> tuple[
    dict[str, list[dict[str, Any]]],
    dict[str, list[dict[str, Any]]],
    dict[str, list[dict[str, Any]]],
]:
    """
    Index ALL system rows (including old ones) for lookup.
    Latest is chosen at resolve time via max(created_at).

    Returns (by_shop_id, by_name, by_no).
    Primary key for manual compare = No (row_no).
    """
    by_shop_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_no: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        shop_id = (r.get("shop_id") or "").strip()
        name_key = normalize_shop_name(r.get("shop_name"))
        no_key = normalize_no(r.get("row_no") or r.get("No") or r.get("no"))
        if shop_id:
            by_shop_id[shop_id].append(r)
        if name_key:
            by_name[name_key].append(r)
        if no_key:
            by_no[no_key].append(r)
    return by_shop_id, by_name, by_no


def build_system_latest_maps(
    records: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Newest system request maps by shop_id / name / No (max created_at)."""
    by_id_list, by_name_list, by_no_list = build_system_candidate_index(records)
    by_shop_id = {
        k: pick_latest_record(v)  # type: ignore[misc]
        for k, v in by_id_list.items()
        if pick_latest_record(v)
    }
    by_name = {
        k: pick_latest_record(v)  # type: ignore[misc]
        for k, v in by_name_list.items()
        if pick_latest_record(v)
    }
    by_no = {
        k: pick_latest_record(v)  # type: ignore[misc]
        for k, v in by_no_list.items()
        if pick_latest_record(v)
    }
    return by_shop_id, by_name, by_no


def format_older_skipped(candidates: list[dict[str, Any]], latest: dict[str, Any]) -> str:
    """Human-readable list of older request rows that were NOT used for compare."""
    lid = latest.get("request_id")
    older = [
        c
        for c in candidates
        if c.get("request_id") != lid and _record_time_key(c) < _record_time_key(latest)
    ]
    if not older:
        return ""
    older_sorted = sorted(older, key=_record_time_key, reverse=True)
    parts = []
    for c in older_sorted[:5]:
        ca = (c.get("created_at") or "")[:10]
        parts.append(f"{c.get('status') or '?'}@{ca}")
    extra = len(older_sorted) - 5
    if extra > 0:
        parts.append(f"+{extra} more")
    return ", ".join(parts)


def resolve_latest_system(
    shop_name: str | None,
    shop_id: str | None,
    row_no: str | None,
    by_shop_id_all: dict[str, list[dict[str, Any]]],
    by_name_all: dict[str, list[dict[str, Any]]],
    by_no_all: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    """
    Resolve the newest system row for a shop.

    Primary key = No (row_no) — ชื่อร้านเปลี่ยนยังจับคู่ได้
    Fallback = shop_id, then shop name (ถ้าไม่มี No)
    Among candidates → max(created_at).

    Returns (latest_record, all_candidates, match_method).
    """
    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    match_method = ""

    def _add(rows: list[dict[str, Any]]) -> None:
        for r in rows:
            rid = str(r.get("request_id") or id(r))
            if rid in seen_ids:
                continue
            seen_ids.add(rid)
            candidates.append(r)

    no_key = normalize_no(row_no)
    if no_key and no_key in by_no_all:
        _add(by_no_all[no_key])
        match_method = "No"
    else:
        sid = (shop_id or "").strip()
        if sid and sid in by_shop_id_all:
            _add(by_shop_id_all[sid])
            match_method = "shop_id"
        nk = normalize_shop_name(shop_name)
        if nk and nk in by_name_all:
            _add(by_name_all[nk])
            if not match_method:
                match_method = "shop_name"
            elif match_method == "shop_id":
                match_method = "shop_id+name"

    latest = pick_latest_record(candidates)
    if not latest:
        match_method = ""
    return latest, candidates, match_method


def build_team_index(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Index team rows by No (primary). Rows without No fall back to name key."""
    idx: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        no_key = normalize_no(r.get("no") or r.get("No"))
        if no_key:
            key = f"no:{no_key}"
        else:
            name_key = normalize_shop_name(r.get("shop_name"))
            if not name_key:
                continue
            key = f"name:{name_key}"
        idx.setdefault(key, []).append(r)
    return idx


def pick_team_row(team_hits: list[dict[str, Any]]) -> dict[str, Any]:
    """Prefer a team row that has status filled in."""
    return next((t for t in team_hits if t.get("status")), team_hits[0])


def classify_status_pair(team_status: str, system_status: str) -> str:
    """
    Return alignment bucket:
      aligned | mismatch | team_empty | unclear
    """
    ts = (team_status or "").strip()
    ss = (system_status or "").strip()
    if not ts:
        return "team_empty"
    expected = TEAM_TO_EXPECTED_SYSTEM.get(ts)
    if expected is None:
        expected = set()
    if not expected:
        return "unclear"
    if ss in expected:
        return "aligned"
    # special cases with clearer labels
    if ts == "ขอเอกสารเพิ่มเติม" and ss == "Approved":
        return "mismatch"  # system approved but team still needs docs
    if ts == "เอกสารครบถ้วน" and ss == "Requested":
        return "mismatch"  # team complete but system still requesting
    if ts == "ปฏิเสธร้านค้า" and ss != "Rejected":
        return "mismatch"
    if ss not in expected:
        return "mismatch"
    return "aligned"


def mismatch_reason(team_status: str, system_status: str) -> str:
    ts = (team_status or "").strip()
    ss = (system_status or "").strip()
    if ts == "ขอเอกสารเพิ่มเติม" and ss == "Approved":
        return "ทีมยังขอเอกสาร แต่ระบบเป็น Approved"
    if ts == "ขอเอกสารเพิ่มเติม" and ss == "Rejected":
        return "ทีมยังขอเอกสาร แต่ระบบ Rejected"
    if ts == "เอกสารครบถ้วน" and ss == "Requested":
        return "ทีมบอกเอกสารครบ แต่ระบบยัง Requested (ยังขอเอกสาร)"
    if ts == "เอกสารครบถ้วน" and ss == "Rejected":
        return "ทีมบอกเอกสารครบ แต่ระบบ Rejected"
    if ts == "ปฏิเสธร้านค้า" and ss != "Rejected":
        return f"ทีมปฏิเสธ แต่ระบบเป็น {ss}"
    if ts == "ขอเอกสารเพิ่มเติม" and ss == "Pending":
        return "ทีมยังติดตามเอกสาร · ระบบ Pending (รอตรวจ) — ใกล้เคียง อาจไม่ผิด"
    return f"ทีม: {ts or '-'} ↔ ระบบ: {ss or '-'}"


def _build_match_row(
    team: dict[str, Any],
    rec: dict[str, Any],
    candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One team row vs one latest system row — used in detail tables."""
    align = classify_status_pair(team.get("status") or "", rec.get("status") or "")
    team_docs = detect_docs(team.get("docs_requested"))
    raw_docs = split_docs(team.get("docs_requested"))
    sys_docs = detect_docs(rec.get("detail"))
    missing_docs = sorted(team_docs) if team.get("status") == TEAM_STATUS_NEED_DOCS else []
    not_in_system_msg = sorted(team_docs - sys_docs) if team_docs else []
    not_in_team = sorted(sys_docs - team_docs) if sys_docs and not team_docs else []
    cands = candidates or [rec]
    older = format_older_skipped(cands, rec)
    team_no = normalize_no(team.get("no") or team.get("No"))
    sys_no = normalize_no(rec.get("row_no") or rec.get("No"))
    return {
        "No": team_no or sys_no or "",
        "shop_name": team.get("shop_name") or rec.get("shop_name"),
        "system_shop_name": rec.get("shop_name") or "",
        "shop_id": rec.get("shop_id"),
        "request_id": rec.get("request_id"),
        "business_type": rec.get("business_type") or team.get("business_type"),
        "team_status": team.get("status") or "",
        "system_status": rec.get("status") or "",
        "system_created_at": rec.get("created_at") or "",
        "system_request_count": len(cands),
        "system_older_skipped": older,
        "match_by": "",  # filled by caller
        "alignment": align,
        "reason": mismatch_reason(team.get("status") or "", rec.get("status") or ""),
        "team_docs_raw": team.get("docs_requested") or "",
        "team_docs": sorted(team_docs) if team_docs else raw_docs,
        "system_detail": rec.get("detail") or "",
        "system_docs": sorted(sys_docs),
        "missing_docs": missing_docs,
        "docs_not_in_system_msg": not_in_system_msg,
        "docs_only_in_system": not_in_team,
        "remark": team.get("remark") or "",
        "pic": team.get("pic") or "",
        "tel": team.get("tel") or "",
        "team_sheet": team.get("sheet") or "",
    }


def reconcile(
    team_rows: list[dict[str, Any]],
    system_records: list[dict[str, Any]],
    business_type: str | None = None,
) -> dict[str, Any]:
    """
    Compare team sheet vs system snapshot for detail tables.

    Primary key = No (เลขจากไฟล์ระบบ / ชีตทีม)
    ต่อ 1 No ใช้เฉพาะแถวระบบที่ created_at ใหม่สุด
    """
    if business_type and business_type not in ("All", "ทั้งหมด"):
        team_rows = [
            r
            for r in team_rows
            if (r.get("business_type") or "") == business_type
        ]
        system_records = [
            r
            for r in system_records
            if (r.get("business_type") or "") == business_type
        ]

    raw_system_total = len(system_records)
    by_shop_id_all, by_name_all, by_no_all = build_system_candidate_index(system_records)
    _, latest_by_name, latest_by_no = build_system_latest_maps(system_records)
    deduped_count = raw_system_total - max(len(latest_by_no), len(latest_by_name))

    team_idx = build_team_index(team_rows)

    matched_rows: list[dict[str, Any]] = []
    only_system: list[dict[str, Any]] = []
    only_team_need_docs: list[dict[str, Any]] = []

    used_team_keys: set[str] = set()
    used_system_nos: set[str] = set()
    used_system_names: set[str] = set()

    # ── ตารางรายละเอียด: ชีตทีม → จับคู่ No ก่อน แล้วเอา created_at ล่าสุด ──
    for key, team_hits in team_idx.items():
        team = pick_team_row(team_hits)
        rec, candidates, match_by = resolve_latest_system(
            team.get("shop_name"),
            None,
            team.get("no") or team.get("No"),
            by_shop_id_all,
            by_name_all,
            by_no_all,
        )
        if not rec:
            if (team.get("status") or "") == TEAM_STATUS_NEED_DOCS:
                docs = detect_docs(team.get("docs_requested"))
                only_team_need_docs.append(
                    {
                        "No": normalize_no(team.get("no") or team.get("No")),
                        "shop_name": team.get("shop_name"),
                        "business_type": team.get("business_type"),
                        "team_status": team.get("status"),
                        "team_docs_raw": team.get("docs_requested") or "",
                        "missing_docs": sorted(docs)
                        if docs
                        else split_docs(team.get("docs_requested")),
                        "remark": team.get("remark") or "",
                        "pic": team.get("pic") or "",
                        "tel": team.get("tel") or "",
                        "team_sheet": team.get("sheet") or "",
                    }
                )
            continue

        used_team_keys.add(key)
        no_used = normalize_no(rec.get("row_no") or team.get("no"))
        if no_used:
            used_system_nos.add(no_used)
        used_system_names.add(normalize_shop_name(rec.get("shop_name")))
        row = _build_match_row(team, rec, candidates)
        row["match_by"] = match_by
        matched_rows.append(row)

    # ระบบมี (ล่าสุดตาม No) แต่ไม่เจอในชีตทีม
    for no_key, rec in latest_by_no.items():
        if no_key in used_system_nos:
            continue
        name_key = normalize_shop_name(rec.get("shop_name"))
        if name_key and name_key in used_system_names:
            continue
        only_system.append(
            {
                "No": no_key,
                "shop_name": rec.get("shop_name"),
                "shop_id": rec.get("shop_id"),
                "request_id": rec.get("request_id"),
                "system_status": rec.get("status"),
                "system_created_at": rec.get("created_at") or "",
                "business_type": rec.get("business_type"),
                "system_detail": rec.get("detail"),
                "system_docs": sorted(detect_docs(rec.get("detail"))),
            }
        )
    # system rows without No that only match by name and weren't used
    for name_key, rec in latest_by_name.items():
        no_key = normalize_no(rec.get("row_no"))
        if no_key and no_key in used_system_nos:
            continue
        if name_key in used_system_names:
            continue
        # skip if already added via latest_by_no
        if no_key and no_key in latest_by_no:
            continue
        only_system.append(
            {
                "No": no_key,
                "shop_name": rec.get("shop_name"),
                "shop_id": rec.get("shop_id"),
                "request_id": rec.get("request_id"),
                "system_status": rec.get("status"),
                "system_created_at": rec.get("created_at") or "",
                "business_type": rec.get("business_type"),
                "system_detail": rec.get("detail"),
                "system_docs": sorted(detect_docs(rec.get("detail"))),
            }
        )

    align_counts = Counter(r["alignment"] for r in matched_rows)
    team_status_counts = Counter(r["team_status"] or "(ว่าง)" for r in matched_rows)
    system_status_counts = Counter(r["system_status"] for r in matched_rows)
    pair_counts = Counter(
        (r["team_status"] or "(ว่าง)", r["system_status"]) for r in matched_rows
    )

    # document frequency among need-docs matched
    doc_counter = Counter()
    for r in matched_rows:
        if r["team_status"] == TEAM_STATUS_NEED_DOCS:
            for d in r["missing_docs"] or r["team_docs"] or []:
                doc_counter[d] += 1

    mismatches = [r for r in matched_rows if r["alignment"] == "mismatch"]
    need_docs = [r for r in matched_rows if r["team_status"] == TEAM_STATUS_NEED_DOCS]
    complete_but_requested = [
        r
        for r in matched_rows
        if r["team_status"] == TEAM_STATUS_COMPLETE and r["system_status"] == "Requested"
    ]
    need_but_approved = [
        r
        for r in matched_rows
        if r["team_status"] == TEAM_STATUS_NEED_DOCS and r["system_status"] == "Approved"
    ]

    return {
        "matched": matched_rows,
        "mismatches": mismatches,
        "need_docs": need_docs,
        "complete_but_requested": complete_but_requested,
        "need_but_approved": need_but_approved,
        "only_system": only_system,
        "only_team_need_docs": only_team_need_docs,
        "summary": {
            "team_total": len(team_rows),
            "system_total": len(latest_by_no) or len(latest_by_name),
            "system_raw_total": raw_system_total,
            "system_deduped": deduped_count,
            "match_primary_key": "No",
            "matched": len(matched_rows),
            "only_system": len(only_system),
            "only_team_need_docs": len(only_team_need_docs),
            "alignment": dict(align_counts),
            "team_status_counts": dict(team_status_counts),
            "system_status_counts": dict(system_status_counts),
            "pair_counts": [
                {"team": a, "system": b, "count": c}
                for (a, b), c in pair_counts.most_common()
            ],
            "doc_counts": dict(doc_counter.most_common()),
            "mismatch_count": len(mismatches),
            "need_docs_count": len(need_docs),
            "complete_but_requested_count": len(complete_but_requested),
            "need_but_approved_count": len(need_but_approved),
        },
    }
