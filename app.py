"""
Shop Request Status Tracker
อัปโหลด CSV snapshot ตามวันที่ ดูสถานะล่าสุด ย้อนหลัง และเปรียบเทียบช่วงเวลา
ธีมแดง–ขาว
"""
from __future__ import annotations

import base64
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from db import (
    BUSINESS_TYPES,
    STATUS_COLORS,
    STATUS_ORDER,
    delete_snapshot,
    filter_summary_for_type,
    get_record_map,
    get_records,
    init_db,
    list_snapshots,
    save_snapshot,
    snapshot_exists,
    summary_by_type,
    summary_status_counts,
)
from parser import extract_date_from_filename, parse_csv
from reconcile import (
    TEAM_STATUS_NEED_DOCS,
    build_system_candidate_index,
    normalize_no,
    reconcile,
    resolve_latest_system,
)
from team_sheet import (
    DEFAULT_SHEET_ID,
    DEFAULT_SHEET_URL,
    load_team_cache,
    load_team_from_google,
    load_team_from_upload,
    save_team_cache,
)

LOGO_PATH = Path(__file__).parent / "static" / "logo.png"

st.set_page_config(
    page_title="Thaimart · Shop Request Status",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "🏪",
    layout="wide",
    initial_sidebar_state="expanded",
)


def logo_data_uri() -> str:
    if not LOGO_PATH.exists():
        return ""
    b64 = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"

# ── Red–White theme CSS ─────────────────────────────────────────────
THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Thai:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
  font-family: 'IBM Plex Sans Thai', 'Segoe UI', sans-serif;
}

/* Main canvas */
.stApp {
  background: linear-gradient(180deg, #ffffff 0%, #fff8f8 45%, #ffffff 100%);
}
.block-container {
  padding-top: 1.5rem;
  padding-bottom: 2.5rem;
  max-width: 1180px;
}

/* ── Sidebar shell ── */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #8B0000 0%, #C8102E 42%, #9B0D24 100%) !important;
  border-right: none !important;
}
section[data-testid="stSidebar"] > div {
  background: transparent !important;
}
section[data-testid="stSidebar"] * {
  color: #ffffff !important;
}
section[data-testid="stSidebar"] hr {
  border-color: rgba(255,255,255,0.18) !important;
  margin: 0.85rem 0;
}

/* Brand block */
.sb-brand {
  padding: 0.35rem 0.25rem 1rem 0.25rem;
  border-bottom: 1px solid rgba(255,255,255,0.18);
  margin-bottom: 0.85rem;
  text-align: center;
}
.sb-logo-img {
  width: 72px; height: 72px;
  border-radius: 50%;
  background: #ffffff;
  object-fit: contain;
  box-shadow: 0 8px 22px rgba(0,0,0,0.22);
  margin: 0.15rem auto 0.75rem auto;
  display: block;
  border: 3px solid rgba(255,255,255,0.85);
}
.sb-title {
  font-size: 1.2rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  line-height: 1.25;
  margin: 0;
}
.sb-sub {
  font-size: 0.78rem;
  opacity: 0.82;
  margin-top: 0.25rem;
  font-weight: 400;
}
.sb-section {
  font-size: 0.68rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  opacity: 0.7;
  margin: 0.4rem 0 0.55rem 0.35rem;
  font-weight: 600;
}

/* Nav as vertical menu cards (hide default radio look) */
section[data-testid="stSidebar"] div[role="radiogroup"] {
  gap: 0.4rem !important;
  display: flex;
  flex-direction: column;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label {
  background: rgba(255,255,255,0.08) !important;
  border: 1px solid rgba(255,255,255,0.12) !important;
  border-radius: 12px !important;
  padding: 0.72rem 0.9rem !important;
  margin: 0 !important;
  transition: all 0.18s ease;
  cursor: pointer;
  box-shadow: none !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
  background: rgba(255,255,255,0.16) !important;
  border-color: rgba(255,255,255,0.28) !important;
  transform: translateX(3px);
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"],
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
  background: #ffffff !important;
  border-color: #ffffff !important;
  box-shadow: 0 8px 22px rgba(0,0,0,0.18) !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"] p,
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p,
section[data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"] span,
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) span {
  color: #C8102E !important;
  font-weight: 700 !important;
}
/* hide radio circle */
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {
  display: none !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label p {
  font-size: 0.95rem !important;
  font-weight: 500;
}

/* Sidebar stats card */
.sb-card {
  background: rgba(255,255,255,0.12);
  border: 1px solid rgba(255,255,255,0.18);
  border-radius: 14px;
  padding: 0.9rem 1rem;
  margin-top: 0.35rem;
  backdrop-filter: blur(6px);
}
.sb-card .k {
  font-size: 0.72rem;
  opacity: 0.78;
  margin-bottom: 0.15rem;
}
.sb-card .v {
  font-size: 1.05rem;
  font-weight: 700;
  margin-bottom: 0.55rem;
}
.sb-card .v:last-child { margin-bottom: 0; }

/* Page headers */
.page-hero {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  margin-bottom: 1.1rem;
  padding-bottom: 0.9rem;
  border-bottom: 2px solid #f3d0d5;
}
.page-hero .icon {
  width: 46px; height: 46px;
  border-radius: 12px;
  background: linear-gradient(135deg, #C8102E, #8B0000);
  color: white;
  display: flex; align-items: center; justify-content: center;
  font-size: 1.25rem;
  box-shadow: 0 6px 16px rgba(200,16,46,0.28);
  flex-shrink: 0;
}
.page-hero h1 {
  margin: 0;
  font-size: 1.55rem;
  font-weight: 700;
  color: #1a1a1a;
  line-height: 1.2;
}
.page-hero p {
  margin: 0.2rem 0 0 0;
  color: #7a4a52;
  font-size: 0.9rem;
}

/* Metrics — allow full label wrap, no clipping */
div[data-testid="stMetric"] {
  background: #ffffff;
  border: 1px solid #f0c9cf;
  border-radius: 14px;
  padding: 14px 16px;
  box-shadow: 0 2px 10px rgba(200,16,46,0.06);
  min-height: 110px;
  height: 100%;
  overflow: visible !important;
}
div[data-testid="stMetric"] label {
  color: #8B0000 !important;
  font-weight: 600 !important;
  white-space: normal !important;
  overflow: visible !important;
  text-overflow: unset !important;
  line-height: 1.35 !important;
  height: auto !important;
  min-height: 2.6em;
}
div[data-testid="stMetric"] [data-testid="stMetricValue"] {
  color: #1a1a1a !important;
  font-weight: 700 !important;
  overflow: visible !important;
  white-space: nowrap !important;
  font-size: 1.55rem !important;
}
div[data-testid="stMetric"] [data-testid="stMetricDelta"] {
  overflow: visible !important;
}
/* Streamlit sometimes clips metric labels via nested overflow */
div[data-testid="stMetric"] > div,
div[data-testid="metric-container"],
[data-testid="stMetricLabel"] {
  overflow: visible !important;
  white-space: normal !important;
  text-overflow: unset !important;
}

/* Custom summary cards (team compare page) */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin: 0.4rem 0 1.1rem 0;
}
.stat-card {
  background: #ffffff;
  border: 1px solid #f0c9cf;
  border-radius: 14px;
  padding: 14px 16px 16px 16px;
  box-shadow: 0 2px 10px rgba(200,16,46,0.06);
  min-height: 108px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.stat-card.warn {
  border-color: #e8a070;
  background: #fffaf5;
}
.stat-card.danger {
  border-color: #e8a0a8;
  background: #fff7f8;
}
.stat-card.ok {
  border-color: #b8dcc0;
  background: #f7fcf8;
}
.stat-card .stat-label {
  color: #8B0000;
  font-weight: 600;
  font-size: 0.88rem;
  line-height: 1.4;
  white-space: normal;
  word-break: break-word;
  margin-bottom: 0.55rem;
}
.stat-card .stat-value {
  color: #1a1a1a;
  font-weight: 800;
  font-size: 1.7rem;
  line-height: 1.1;
  letter-spacing: -0.02em;
}
.stat-card .stat-hint {
  color: #8a6a70;
  font-size: 0.75rem;
  margin-top: 0.4rem;
  line-height: 1.35;
  white-space: normal;
}

/* Primary buttons */
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
  background: linear-gradient(135deg, #C8102E, #9B0D24) !important;
  border: none !important;
  color: white !important;
  border-radius: 10px !important;
  font-weight: 600 !important;
  box-shadow: 0 4px 14px rgba(200,16,46,0.28);
}
.stButton > button[kind="primary"]:hover {
  filter: brightness(1.05);
  box-shadow: 0 6px 18px rgba(200,16,46,0.36);
}
.stButton > button {
  border-radius: 10px !important;
  border-color: #e8a8b0 !important;
  color: #8B0000 !important;
  font-weight: 500 !important;
}
.stButton > button:hover {
  border-color: #C8102E !important;
  color: #C8102E !important;
  background: #fff5f5 !important;
}

/* Tabs */
button[data-baseweb="tab"] {
  font-weight: 600 !important;
  color: #7a4a52 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
  color: #C8102E !important;
}
div[data-baseweb="tab-highlight"] {
  background-color: #C8102E !important;
}

/* Inputs / file uploader */
[data-testid="stFileUploader"] {
  background: #fffafa;
  border: 1.5px dashed #e09aa5;
  border-radius: 14px;
  padding: 0.5rem;
}
[data-testid="stFileUploader"]:hover {
  border-color: #C8102E;
  background: #fff5f5;
}

/* Cards / containers */
div[data-testid="stVerticalBlockBorderWrapper"] > div {
  border-color: #f0c9cf !important;
  border-radius: 14px !important;
  background: #ffffff;
}

/* Expander */
details[data-testid="stExpander"] {
  background: #ffffff;
  border: 1px solid #f0c9cf !important;
  border-radius: 12px !important;
}

/* Success / info */
.stSuccess { border-left: 4px solid #C8102E; }

/* Upload file row card */
.file-row {
  background: #ffffff;
  border: 1px solid #f0c9cf;
  border-radius: 12px;
  padding: 0.75rem 1rem;
  margin-bottom: 0.5rem;
}
.file-row .name {
  font-weight: 600;
  color: #1a1a1a;
}
.file-row .hint {
  font-size: 0.8rem;
  color: #8a6a70;
}

/* Hide default radio label "เมนู" if present via accessibility */
section[data-testid="stSidebar"] label[data-testid="stWidgetLabel"] {
  display: none !important;
}
</style>
"""

MENU = [
    ("ภาพรวม", "📊", "dashboard"),
    ("อัปโหลด", "⬆️", "upload"),
    ("ดูข้อมูล Sheet", "📋", "sheet"),
    ("ขอเอกสาร vs ระบบ", "📎", "need_docs"),
    ("เปรียบเทียบ", "⚖️", "compare"),
    ("เทียบข้อมูลกับระบบ manual", "🔍", "team"),
    ("แนวโน้ม", "📈", "trends"),
    ("ประวัติ", "🗂️", "history"),
]


def inject_styles() -> None:
    st.markdown(THEME_CSS, unsafe_allow_html=True)


def page_hero(icon: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="page-hero">
          <div class="icon">{icon}</div>
          <div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def stat_cards(items: list[dict]) -> None:
    """
    Render summary cards that fully show long Thai labels.
    each item: label, value, optional hint, optional tone (ok|warn|danger)
    """
    cards = []
    for it in items:
        tone = it.get("tone") or ""
        hint = it.get("hint") or ""
        hint_html = f'<div class="stat-hint">{hint}</div>' if hint else ""
        cards.append(
            f"""
            <div class="stat-card {tone}">
              <div class="stat-label">{it.get("label", "")}</div>
              <div class="stat-value">{it.get("value", "—")}</div>
              {hint_html}
            </div>
            """
        )
    st.markdown(
        f'<div class="stat-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def fmt_date(iso: str) -> str:
    try:
        d = date.fromisoformat(iso[:10])
        return d.strftime("%d %b %Y")
    except ValueError:
        return iso


def style_plotly(fig) -> None:
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0.6)",
        font=dict(family="IBM Plex Sans Thai, sans-serif", color="#1a1a1a"),
        title_font=dict(color="#8B0000", size=15),
        legend=dict(bgcolor="rgba(255,255,255,0.7)"),
        colorway=["#C8102E", "#8B0000", "#e57373", "#b71c1c", "#ffcdd2"],
    )
    fig.update_xaxes(gridcolor="#f5e0e3", zerolinecolor="#f0c9cf")
    fig.update_yaxes(gridcolor="#f5e0e3", zerolinecolor="#f0c9cf")


def status_badge_counts(summary: dict, business_type: str | None = None) -> None:
    counts = filter_summary_for_type(summary, business_type)
    cols = st.columns(len(STATUS_ORDER) + 1)
    total = sum(int(counts.get(s, 0) or 0) for s in STATUS_ORDER)
    cols[0].metric("ทั้งหมด", f"{total:,}")
    for i, s in enumerate(STATUS_ORDER):
        cols[i + 1].metric(s, f"{int(counts.get(s, 0) or 0):,}")


def business_type_selector(key: str = "biz_filter") -> str:
    options = ["ทั้งหมด", *BUSINESS_TYPES]
    return st.radio(
        "Business Type",
        options,
        horizontal=True,
        key=key,
        help="Individual = บุคคลธรรมดา · Corporate = นิติบุคคล",
    )


def biz_filter_value(label: str) -> str | None:
    if label in ("ทั้งหมด", "All", None, ""):
        return None
    return label


def show_type_totals(summary: dict) -> None:
    by_type = summary_by_type(summary)
    if not by_type:
        st.caption("ไฟล์นี้ยังไม่มีข้อมูล business type — อัปโหลดไฟล์เวอร์ชันใหม่ที่มีคอลัมน์ businessType")
        return
    cols = st.columns(max(len(by_type), 1))
    for i, (bt, counts) in enumerate(sorted(by_type.items())):
        total = int(counts.get("total") or sum(int(counts.get(s, 0) or 0) for s in STATUS_ORDER))
        with cols[i % len(cols)]:
            st.metric(bt, f"{total:,}")


def load_folder_default() -> Path:
    return Path(r"C:\Users\wirit\OneDrive\Desktop\Shop request status")


def _guess_date(filename: str, year: int) -> date:
    guessed = extract_date_from_filename(filename, default_year=year)
    return guessed or date.today()


# ── Upload ──────────────────────────────────────────────────────────


def page_upload() -> None:
    page_hero(
        "⬆️",
        "อัปโหลด Snapshot",
        "เลือกวันที่ของไฟล์เองได้ — ไม่ต้องพึ่งชื่อไฟล์ถ้าชื่อไม่ตรง",
    )

    year = date.today().year
    tab1, tab2 = st.tabs(["📁 อัปโหลดจากเครื่อง", "📂 โหลดจากโฟลเดอร์"])

    with tab1:
        st.markdown("##### 1) เลือกไฟล์ CSV")
        files = st.file_uploader(
            "ลากไฟล์มาวาง หรือกด Browse",
            type=["csv"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )

        if not files:
            st.info("เลือกอย่างน้อย 1 ไฟล์ CSV เพื่อกำหนดวันที่ snapshot")
        else:
            st.markdown("##### 2) กำหนดวันที่ของแต่ละไฟล์")
            st.caption(
                "ระบบจะเดาวันที่จากชื่อไฟล์ให้ก่อน (เช่น 2007 = 20 ก.ค.) "
                "แก้ในช่องวันที่ได้เลยถ้าชื่อไฟล์ไม่ตรง"
            )

            date_mode = st.radio(
                "โหมดวันที่",
                ["กำหนดทีละไฟล์", "ใช้วันที่เดียวกันทุกไฟล์"],
                horizontal=True,
                key="upload_date_mode",
            )

            file_dates: dict[str, date] = {}

            if date_mode == "ใช้วันที่เดียวกันทุกไฟล์":
                shared = st.date_input(
                    "วันที่ snapshot",
                    value=_guess_date(files[0].name, year),
                    key="shared_upload_date",
                    format="DD/MM/YYYY",
                )
                for f in files:
                    file_dates[f.name] = shared
                st.caption(f"จะบันทึกไฟล์ทั้งหมดเป็นวันที่ **{shared.strftime('%d %b %Y')}**")
            else:
                for idx, f in enumerate(files):
                    guessed = _guess_date(f.name, year)
                    c1, c2, c3 = st.columns([3, 2, 1.2])
                    with c1:
                        st.markdown(f"**`{f.name}`**")
                        if extract_date_from_filename(f.name, year):
                            st.caption(f"เดาจากชื่อไฟล์ → {guessed.strftime('%d %b %Y')}")
                        else:
                            st.caption("อ่านวันที่จากชื่อไฟล์ไม่ได้ — เลือกเอง")
                    with c2:
                        d = st.date_input(
                            "วันที่",
                            value=guessed,
                            key=f"file_date_{idx}_{f.name}",
                            format="DD/MM/YYYY",
                            label_visibility="collapsed",
                        )
                        file_dates[f.name] = d
                    with c3:
                        st.caption(f"{getattr(f, 'size', 0) / 1024:.0f} KB")

            overwrite = st.checkbox(
                "แทนที่ snapshot เดิมถ้ามีวันที่ซ้ำ",
                value=True,
                key="ow1",
            )
            if st.button("บันทึก snapshot", type="primary", key="btn_upload", use_container_width=False):
                _import_uploaded(files, file_dates, overwrite)

    with tab2:
        st.markdown("##### โหลด CSV ทั้งโฟลเดอร์")
        default = str(load_folder_default())
        folder = st.text_input("พาธโฟลเดอร์", value=default)

        if "folder_scan" not in st.session_state:
            st.session_state.folder_scan = []

        col_a, col_b = st.columns([1, 3])
        with col_a:
            if st.button("สแกนโฟลเดอร์", use_container_width=True):
                path = Path(folder)
                if not path.is_dir():
                    st.error(f"ไม่พบโฟลเดอร์: {folder}")
                    st.session_state.folder_scan = []
                else:
                    st.session_state.folder_scan = sorted(path.glob("*.csv"))
                    if not st.session_state.folder_scan:
                        st.warning("ไม่พบไฟล์ .csv")

        paths: list[Path] = st.session_state.folder_scan
        if paths:
            st.markdown(f"พบ **{len(paths)}** ไฟล์ — ตรวจ/แก้วันที่ก่อนบันทึก")

            date_mode2 = st.radio(
                "โหมดวันที่",
                ["กำหนดทีละไฟล์", "ใช้วันที่เดียวกันทุกไฟล์"],
                horizontal=True,
                key="folder_date_mode",
            )

            folder_dates: dict[str, date] = {}
            if date_mode2 == "ใช้วันที่เดียวกันทุกไฟล์":
                shared2 = st.date_input(
                    "วันที่ snapshot",
                    value=_guess_date(paths[0].name, year),
                    key="shared_folder_date",
                    format="DD/MM/YYYY",
                )
                for p in paths:
                    folder_dates[str(p)] = shared2
            else:
                for idx, p in enumerate(paths):
                    guessed = _guess_date(p.name, year)
                    c1, c2 = st.columns([3, 2])
                    with c1:
                        st.markdown(f"**`{p.name}`**")
                        if extract_date_from_filename(p.name, year):
                            st.caption(f"เดาจากชื่อไฟล์ → {guessed.strftime('%d %b %Y')}")
                        else:
                            st.caption("อ่านวันที่จากชื่อไฟล์ไม่ได้ — เลือกเอง")
                    with c2:
                        d = st.date_input(
                            "วันที่",
                            value=guessed,
                            key=f"folder_date_{idx}_{p.name}",
                            format="DD/MM/YYYY",
                            label_visibility="collapsed",
                        )
                        folder_dates[str(p)] = d

            overwrite2 = st.checkbox(
                "แทนที่ snapshot เดิมถ้ามีวันที่ซ้ำ",
                value=True,
                key="ow2",
            )
            if st.button("บันทึกทั้งหมด", type="primary", key="btn_folder"):
                _import_paths(paths, folder_dates, overwrite2)


def _import_uploaded(files, file_dates: dict[str, date], overwrite: bool) -> None:
    progress = st.progress(0)
    ok, skip, err = 0, 0, []
    for i, f in enumerate(files):
        try:
            snap_date = file_dates.get(f.name) or date.today()
            _, rows, meta = parse_csv(
                f.getvalue(),
                filename=f.name,
                snapshot_date=snap_date,
            )
            iso = snap_date.isoformat()
            if snapshot_exists(iso) and not overwrite:
                skip += 1
                st.info(f"ข้าม {f.name} — มี snapshot วันที่ {fmt_date(iso)} แล้ว")
            else:
                save_snapshot(iso, f.name, rows, replace=True)
                ok += 1
                biz = meta.get("business_type_counts") or {}
                st.success(
                    f"บันทึก **{fmt_date(iso)}** จาก `{f.name}` "
                    f"— {meta['total']:,} รายการ | สถานะ {meta['status_counts']}"
                    + (f" | ประเภท {biz}" if biz else "")
                )
        except Exception as e:  # noqa: BLE001
            err.append(f"{f.name}: {e}")
        progress.progress((i + 1) / len(files))
    if err:
        for e in err:
            st.error(e)
    st.toast(f"สำเร็จ {ok} · ข้าม {skip} · error {len(err)}")


def _import_paths(paths: list[Path], folder_dates: dict[str, date], overwrite: bool) -> None:
    progress = st.progress(0)
    ok, skip, err = 0, 0, []
    for i, p in enumerate(paths):
        try:
            snap_date = folder_dates.get(str(p)) or date.today()
            _, rows, meta = parse_csv(
                str(p),
                filename=p.name,
                snapshot_date=snap_date,
            )
            iso = snap_date.isoformat()
            if snapshot_exists(iso) and not overwrite:
                skip += 1
                st.info(f"ข้าม {p.name} — มี snapshot วันที่ {fmt_date(iso)} แล้ว")
            else:
                save_snapshot(iso, p.name, rows, replace=True)
                ok += 1
                biz = meta.get("business_type_counts") or {}
                st.success(
                    f"บันทึก **{fmt_date(iso)}** จาก `{p.name}` "
                    f"— {meta['total']:,} รายการ | สถานะ {meta['status_counts']}"
                    + (f" | ประเภท {biz}" if biz else "")
                )
        except Exception as e:  # noqa: BLE001
            err.append(f"{p.name}: {e}")
        progress.progress((i + 1) / len(paths))
    if err:
        for e in err:
            st.error(e)
    st.toast(f"สำเร็จ {ok} · ข้าม {skip} · error {len(err)}")


# ── Dashboard ───────────────────────────────────────────────────────


def page_dashboard() -> None:
    page_hero("📊", "ภาพรวมสถานะ", "ดูสถานะล่าสุดของร้านค้าตามวันที่ · แยก Individual / Corporate")
    snaps = list_snapshots()
    if not snaps:
        st.info("ยังไม่มีข้อมูล — ไปที่เมนู **อัปโหลด** เพื่อโหลดไฟล์ครั้งแรก")
        return

    dates = [s["snapshot_date"] for s in snaps]
    top1, top2 = st.columns([2, 2])
    with top1:
        selected = st.selectbox(
            "เลือกวันที่ snapshot",
            dates,
            format_func=fmt_date,
            index=0,
        )
    with top2:
        biz_label = business_type_selector("dash_biz")
    biz = biz_filter_value(biz_label)

    snap = next(s for s in snaps if s["snapshot_date"] == selected)

    c1, c2, c3 = st.columns([2, 2, 2])
    c1.markdown(f"**วันที่:** {fmt_date(selected)}")
    c2.markdown(f"**ไฟล์ต้นทาง:** `{snap['source_filename']}`")
    c3.markdown(f"**อัปโหลดเมื่อ:** {snap['uploaded_at']}")

    st.subheader("แยกตาม Business Type")
    show_type_totals(snap["summary"])

    filter_note = f" · {biz}" if biz else " · ทั้งหมด"
    st.subheader(f"สรุปสถานะ{filter_note}")
    status_badge_counts(snap["summary"], biz)

    older = [s for s in snaps if s["snapshot_date"] < selected]
    if older:
        prev = max(older, key=lambda x: x["snapshot_date"])
        st.subheader(f"เทียบกับครั้งก่อน ({fmt_date(prev['snapshot_date'])}){filter_note}")
        prev_counts = filter_summary_for_type(prev["summary"], biz)
        cur_counts = filter_summary_for_type(snap["summary"], biz)
        prev_total = sum(prev_counts.values())
        cur_total = sum(cur_counts.values())
        _show_delta_metrics(prev_counts, cur_counts, prev_total, cur_total)

    counts = filter_summary_for_type(snap["summary"], biz)
    chart_df = pd.DataFrame(
        {
            "status": [s for s in STATUS_ORDER if counts.get(s, 0)],
            "count": [counts.get(s, 0) for s in STATUS_ORDER if counts.get(s, 0)],
        }
    )

    # business type breakdown chart (when viewing all)
    col_a, col_b = st.columns(2)
    with col_a:
        if not chart_df.empty:
            fig = px.pie(
                chart_df,
                names="status",
                values="count",
                color="status",
                color_discrete_map=STATUS_COLORS,
                hole=0.45,
                title=f"สัดส่วนสถานะ{filter_note}",
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(margin=dict(t=40, b=0, l=0, r=0), height=360)
            style_plotly(fig)
            st.plotly_chart(fig, use_container_width=True)
    with col_b:
        by_type = summary_by_type(snap["summary"])
        if by_type and not biz:
            rows_bt = []
            for bt, sub in by_type.items():
                for s in STATUS_ORDER:
                    rows_bt.append(
                        {"business_type": bt, "status": s, "count": int(sub.get(s, 0) or 0)}
                    )
            bdf = pd.DataFrame(rows_bt)
            fig_bt = px.bar(
                bdf,
                x="business_type",
                y="count",
                color="status",
                color_discrete_map=STATUS_COLORS,
                barmode="stack",
                title="สถานะแยก Individual / Corporate",
                text="count",
            )
            fig_bt.update_traces(texttemplate="%{text:,}", textposition="inside")
            fig_bt.update_layout(height=360, yaxis_title="จำนวน", xaxis_title="")
            style_plotly(fig_bt)
            st.plotly_chart(fig_bt, use_container_width=True)
        elif not chart_df.empty:
            fig2 = px.bar(
                chart_df,
                x="status",
                y="count",
                color="status",
                color_discrete_map=STATUS_COLORS,
                title=f"จำนวนตามสถานะ{filter_note}",
                text="count",
            )
            fig2.update_traces(texttemplate="%{text:,}", textposition="outside")
            fig2.update_layout(
                showlegend=False,
                margin=dict(t=40, b=0, l=0, r=0),
                height=360,
                yaxis_title="จำนวน",
                xaxis_title="",
            )
            style_plotly(fig2)
            st.plotly_chart(fig2, use_container_width=True)

    with st.expander("ดูรายการร้านค้า", expanded=True):
        records = get_records(selected, business_type=biz)
        df = pd.DataFrame(records)
        if not df.empty:
            # เลข No จากไฟล์ระบบ (คอลัมน์ No)
            if "row_no" not in df.columns:
                df["row_no"] = ""
            df["row_no"] = df["row_no"].fillna("").astype(str).replace({"None": "", "nan": ""})
            df = df.rename(
                columns={
                    "row_no": "เลข No",
                    "request_id": "Request ID",
                    "shop_id": "Shop ID",
                    "shop_name": "ชื่อร้าน",
                    "is_verified": "Verified",
                    "status": "สถานะ",
                    "business_type": "Business Type",
                    "created_at": "สร้างเมื่อ",
                    "deadline_at": "Deadline",
                }
            )
            # คอลัมน์แรก = เลข No แล้วตามด้วยชื่อร้าน
            front = [c for c in ["เลข No", "ชื่อร้าน"] if c in df.columns]
            rest = [c for c in df.columns if c not in front and c != "detail"]
            df = df[front + rest]

            # เรียงตามเลข No
            if "เลข No" in df.columns:
                no_num = pd.to_numeric(df["เลข No"], errors="coerce")
                df = (
                    df.assign(_nosort=no_num)
                    .sort_values(by=["_nosort", "ชื่อร้าน"], na_position="last")
                    .drop(columns=["_nosort"])
                    .reset_index(drop=True)
                )

            status_filter = st.multiselect(
                "กรองสถานะ",
                STATUS_ORDER,
                default=STATUS_ORDER,
            )
            view = df[df["สถานะ"].isin(status_filter)] if status_filter else df
            search = st.text_input("ค้นหา เลข No / ชื่อร้าน / ID")
            if search:
                q = search.lower()
                cols_search = [c for c in ["เลข No", "ชื่อร้าน", "Request ID", "Shop ID"] if c in view.columns]
                mask = False
                for c in cols_search:
                    mask = mask | view[c].fillna("").astype(str).str.lower().str.contains(q, na=False)
                view = view[mask]
            st.dataframe(
                view.drop(columns=["detail"], errors="ignore"),
                use_container_width=True,
                hide_index=True,
                height=420,
                column_config={
                    "เลข No": st.column_config.TextColumn(
                        "เลข No",
                        help="คอลัมน์ No จากไฟล์ CSV ที่อัปโหลด",
                        width="small",
                    ),
                    "ชื่อร้าน": st.column_config.TextColumn("ชื่อร้าน", width="medium"),
                },
            )
            st.caption(f"แสดง {len(view):,} / {len(df):,} รายการ · คอลัมน์แรก = เลข No จากไฟล์ระบบ")


def _show_delta_metrics(prev_sum: dict, cur_sum: dict, prev_total: int, cur_total: int) -> None:
    cols = st.columns(len(STATUS_ORDER) + 1)
    d_total = cur_total - prev_total
    cols[0].metric("ทั้งหมด", f"{cur_total:,}", delta=f"{d_total:+,}")
    for i, s in enumerate(STATUS_ORDER):
        cur = int(cur_sum.get(s, 0) or 0)
        prev = int(prev_sum.get(s, 0) or 0)
        cols[i + 1].metric(s, f"{cur:,}", delta=f"{cur - prev:+,}")


# ── Compare ─────────────────────────────────────────────────────────


def page_compare() -> None:
    page_hero("⚖️", "เปรียบเทียบช่วงเวลา", "ดูการเพิ่ม–ลดสถานะ · กรอง Individual / Corporate ได้")
    snaps = list_snapshots()
    if len(snaps) < 2:
        st.warning("ต้องมีอย่างน้อย 2 snapshot เพื่อเปรียบเทียบ — ไปอัปโหลดไฟล์เพิ่ม")
        return

    dates = sorted([s["snapshot_date"] for s in snaps])
    c1, c2, c3 = st.columns(3)
    with c1:
        base = st.selectbox(
            "วันที่ฐาน (เก่ากว่า)",
            dates,
            index=0,
            format_func=fmt_date,
            key="cmp_base",
        )
    with c2:
        target = st.selectbox(
            "วันที่เปรียบเทียบ (ใหม่กว่า)",
            dates,
            index=len(dates) - 1,
            format_func=fmt_date,
            key="cmp_target",
        )
    with c3:
        biz_label = business_type_selector("cmp_biz")
    biz = biz_filter_value(biz_label)
    filter_note = f" · {biz}" if biz else " · ทั้งหมด"

    if base == target:
        st.info("เลือกคนละวันที่เพื่อเปรียบเทียบ")
        return
    if base > target:
        st.warning("วันที่ฐานควรเก่ากว่าวันที่เปรียบเทียบ — สลับให้อัตโนมัติ")
        base, target = target, base

    snap_map = {s["snapshot_date"]: s for s in snaps}
    base_snap, tgt_snap = snap_map[base], snap_map[target]
    base_counts = filter_summary_for_type(base_snap["summary"], biz)
    tgt_counts = filter_summary_for_type(tgt_snap["summary"], biz)
    base_total = sum(base_counts.values())
    tgt_total = sum(tgt_counts.values())

    st.subheader(f"สรุปจำนวนตามสถานะ{filter_note}")
    _show_delta_metrics(base_counts, tgt_counts, base_total, tgt_total)

    # type totals delta when viewing all
    if not biz:
        st.markdown("**Business Type**")
        tc1, tc2 = st.columns(2)
        for i, bt in enumerate(BUSINESS_TYPES):
            b = filter_summary_for_type(base_snap["summary"], bt)
            t = filter_summary_for_type(tgt_snap["summary"], bt)
            bt_base = sum(b.values())
            bt_tgt = sum(t.values())
            with (tc1 if i == 0 else tc2):
                st.metric(bt, f"{bt_tgt:,}", delta=f"{bt_tgt - bt_base:+,}")

    rows = []
    for s in STATUS_ORDER:
        rows.append({"status": s, "period": fmt_date(base), "count": base_counts.get(s, 0)})
        rows.append({"status": s, "period": fmt_date(target), "count": tgt_counts.get(s, 0)})
    cdf = pd.DataFrame(rows)
    fig = px.bar(
        cdf,
        x="status",
        y="count",
        color="period",
        barmode="group",
        text="count",
        title=f"เปรียบเทียบ {fmt_date(base)} vs {fmt_date(target)}{filter_note}",
        color_discrete_sequence=["#c4a0a5", "#C8102E"],
    )
    fig.update_traces(texttemplate="%{text:,}", textposition="outside")
    fig.update_layout(height=400, yaxis_title="จำนวน", xaxis_title="")
    style_plotly(fig)
    st.plotly_chart(fig, use_container_width=True)

    st.subheader(f"การเปลี่ยนแปลงรายร้าน / รายคำขอ{filter_note}")
    base_map = get_record_map(base)
    tgt_map = get_record_map(target)

    def _match_biz(rec: dict) -> bool:
        if not biz:
            return True
        return (rec.get("business_type") or "Unknown") == biz

    if biz:
        base_map = {k: v for k, v in base_map.items() if _match_biz(v)}
        tgt_map = {k: v for k, v in tgt_map.items() if _match_biz(v)}

    base_ids = set(base_map)
    tgt_ids = set(tgt_map)

    new_ids = tgt_ids - base_ids
    gone_ids = base_ids - tgt_ids
    common = base_ids & tgt_ids

    changed = []
    unchanged = 0
    for rid in common:
        old_s = base_map[rid]["status"]
        new_s = tgt_map[rid]["status"]
        if old_s != new_s:
            changed.append(
                {
                    "Request ID": rid,
                    "Shop ID": tgt_map[rid].get("shop_id"),
                    "ชื่อร้าน": tgt_map[rid].get("shop_name"),
                    "Business Type": tgt_map[rid].get("business_type"),
                    "สถานะเดิม": old_s,
                    "สถานะใหม่": new_s,
                    "เปลี่ยนเป็น": f"{old_s} → {new_s}",
                }
            )
        else:
            unchanged += 1

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("รายการใหม่", f"{len(new_ids):,}")
    m2.metric("หายไปจาก snapshot ใหม่", f"{len(gone_ids):,}")
    m3.metric("เปลี่ยนสถานะ", f"{len(changed):,}")
    m4.metric("สถานะเดิม", f"{unchanged:,}")

    if changed:
        tdf = pd.DataFrame(changed)
        matrix = (
            tdf.groupby(["สถานะเดิม", "สถานะใหม่"])
            .size()
            .reset_index(name="count")
        )
        pivot = matrix.pivot(index="สถานะเดิม", columns="สถานะใหม่", values="count").fillna(0)
        st.markdown("**เมทริกซ์การเปลี่ยนสถานะ**")
        st.dataframe(pivot.astype(int), use_container_width=True)

        flow_fig = px.bar(
            matrix,
            x="สถานะเดิม",
            y="count",
            color="สถานะใหม่",
            color_discrete_map=STATUS_COLORS,
            barmode="stack",
            title="ทิศทางการเปลี่ยนสถานะ",
            text="count",
        )
        flow_fig.update_layout(height=360)
        style_plotly(flow_fig)
        st.plotly_chart(flow_fig, use_container_width=True)

        st.markdown("**รายการที่เปลี่ยนสถานะ**")
        st.dataframe(tdf, use_container_width=True, hide_index=True, height=320)

    if new_ids:
        with st.expander(f"รายการใหม่ ({len(new_ids):,})", expanded=False):
            new_rows = [
                {
                    "Request ID": rid,
                    "Shop ID": tgt_map[rid].get("shop_id"),
                    "ชื่อร้าน": tgt_map[rid].get("shop_name"),
                    "Business Type": tgt_map[rid].get("business_type"),
                    "สถานะ": tgt_map[rid].get("status"),
                    "สร้างเมื่อ": tgt_map[rid].get("created_at"),
                }
                for rid in sorted(new_ids)
            ]
            ndf = pd.DataFrame(new_rows)
            st.write(ndf["สถานะ"].value_counts().rename_axis("สถานะ").reset_index(name="จำนวน"))
            st.dataframe(ndf, use_container_width=True, hide_index=True, height=280)

    if gone_ids:
        with st.expander(f"รายการที่หายไป ({len(gone_ids):,})", expanded=False):
            gone_rows = [
                {
                    "Request ID": rid,
                    "Shop ID": base_map[rid].get("shop_id"),
                    "ชื่อร้าน": base_map[rid].get("shop_name"),
                    "Business Type": base_map[rid].get("business_type"),
                    "สถานะเดิม": base_map[rid].get("status"),
                }
                for rid in sorted(gone_ids)
            ]
            st.dataframe(pd.DataFrame(gone_rows), use_container_width=True, hide_index=True, height=280)


# ── Trends ──────────────────────────────────────────────────────────


def page_trends() -> None:
    page_hero("📈", "แนวโน้มตามเวลา", "ติดตามสถานะและ Business Type ทุก snapshot")
    snaps = list_snapshots()
    if not snaps:
        st.info("ยังไม่มีข้อมูล")
        return

    biz_label = business_type_selector("trend_biz")
    biz = biz_filter_value(biz_label)
    filter_note = f" · {biz}" if biz else " · ทั้งหมด"

    ordered = sorted(snaps, key=lambda s: s["snapshot_date"])
    series = []
    type_series = []
    for s in ordered:
        counts = filter_summary_for_type(s["summary"], biz)
        total = sum(counts.values())
        for status in STATUS_ORDER:
            series.append(
                {
                    "date": s["snapshot_date"],
                    "label": fmt_date(s["snapshot_date"]),
                    "status": status,
                    "count": int(counts.get(status, 0) or 0),
                    "total": total,
                }
            )
        by_type = summary_by_type(s["summary"])
        for bt in BUSINESS_TYPES:
            sub = by_type.get(bt) or {}
            type_series.append(
                {
                    "label": fmt_date(s["snapshot_date"]),
                    "business_type": bt,
                    "count": int(sub.get("total") or sum(int(sub.get(x, 0) or 0) for x in STATUS_ORDER)),
                }
            )
    df = pd.DataFrame(series)

    fig = px.line(
        df,
        x="label",
        y="count",
        color="status",
        markers=True,
        color_discrete_map=STATUS_COLORS,
        title=f"จำนวนแต่ละสถานะตาม snapshot{filter_note}",
    )
    fig.update_layout(height=420, xaxis_title="วันที่", yaxis_title="จำนวน")
    style_plotly(fig)
    st.plotly_chart(fig, use_container_width=True)

    if not biz and type_series:
        tdf = pd.DataFrame(type_series)
        fig_t = px.line(
            tdf,
            x="label",
            y="count",
            color="business_type",
            markers=True,
            color_discrete_map={"Individual": "#C8102E", "Corporate": "#8B0000"},
            title="แนวโน้ม Individual vs Corporate",
        )
        fig_t.update_layout(height=360, xaxis_title="วันที่", yaxis_title="จำนวน")
        style_plotly(fig_t)
        st.plotly_chart(fig_t, use_container_width=True)

    totals = (
        df.groupby(["date", "label"], as_index=False)["total"]
        .first()
        .sort_values("date")
    )
    fig2 = go.Figure(
        go.Scatter(
            x=totals["label"],
            y=totals["total"],
            mode="lines+markers+text",
            text=totals["total"],
            textposition="top center",
            line=dict(color="#C8102E", width=3),
            fill="tozeroy",
            fillcolor="rgba(200,16,46,0.10)",
            marker=dict(size=9, color="#8B0000"),
        )
    )
    fig2.update_layout(
        title=f"จำนวนคำขอทั้งหมดตามเวลา{filter_note}",
        height=360,
        yaxis_title="จำนวน",
        xaxis_title="วันที่",
    )
    style_plotly(fig2)
    st.plotly_chart(fig2, use_container_width=True)

    pivot = df.pivot_table(index="label", columns="status", values="count", aggfunc="sum")
    labels_order = [fmt_date(s["snapshot_date"]) for s in ordered]
    pivot = pivot.reindex(labels_order)
    fig3 = go.Figure()
    for status in STATUS_ORDER:
        if status in pivot.columns:
            fig3.add_trace(
                go.Scatter(
                    x=pivot.index,
                    y=pivot[status],
                    name=status,
                    mode="lines",
                    stackgroup="one",
                    line=dict(width=0.5, color=STATUS_COLORS[status]),
                    fillcolor=STATUS_COLORS[status],
                )
            )
    fig3.update_layout(
        title=f"สัดส่วนสถานะแบบ stacked{filter_note}",
        height=400,
        yaxis_title="จำนวน",
    )
    style_plotly(fig3)
    st.plotly_chart(fig3, use_container_width=True)

    st.subheader("ตารางสรุปทุก snapshot")
    table_rows = []
    for s in ordered:
        counts = filter_summary_for_type(s["summary"], biz)
        by_type = summary_by_type(s["summary"])
        row = {
            "วันที่": fmt_date(s["snapshot_date"]),
            "ทั้งหมด": sum(counts.values()),
            **{stt: counts.get(stt, 0) for stt in STATUS_ORDER},
            "Individual": int((by_type.get("Individual") or {}).get("total") or 0),
            "Corporate": int((by_type.get("Corporate") or {}).get("total") or 0),
            "ไฟล์": s["source_filename"],
        }
        table_rows.append(row)
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)


# ── History ─────────────────────────────────────────────────────────


def page_team_compare() -> None:
    page_hero(
        "🔍",
        "เทียบข้อมูลกับระบบ manual",
        "เทียบชีตติดตามงานทีม (Recheck Approved) กับ snapshot จากระบบ — หาจุดต่างและเอกสารที่ขาด",
    )

    snaps = list_snapshots()
    if not snaps:
        st.warning("ยังไม่มี snapshot จากระบบ — ไปเมนู **อัปโหลด** ก่อน")
        return

    # ── load team sheet ──
    st.subheader("1) โหลดชีตทีม (Google Sheet)")
    st.caption(
        "ดึงแท็บ **Individual** + **Corporation** · ใช้คอลัมน์ **Status** มาเทียบ · "
        "Primary key = **No**"
    )
    cached = load_team_cache()
    if cached:
        st.caption(
            f"มี cache: **{cached[1].get('total', 0):,}** แถว · "
            f"โหลดเมื่อ {cached[1].get('loaded_at', '—')} · "
            f"sheets {cached[1].get('per_sheet')} · "
            f"sheet_id `{cached[1].get('sheet_id', '—')}`"
        )

    src = st.radio(
        "แหล่งข้อมูลทีม",
        ["ดึงจาก Google Sheet", "ใช้ cache ล่าสุด", "อัปโหลด CSV"],
        horizontal=True,
        key="team_src",
    )

    team_rows: list = []
    team_meta: dict = {}

    if src == "ดึงจาก Google Sheet":
        url = st.text_input("ลิงก์ Google Sheet", value=DEFAULT_SHEET_URL)
        st.caption(
            "ค่าเริ่มต้นเป็นชีตใหม่ของทีม · ชีตต้องแชร์ **Anyone with the link (Viewer)**"
        )
        if st.button("ดึงข้อมูลจาก Google Sheet", type="primary", key="btn_pull_team"):
            with st.spinner("กำลังดึง Individual + Corporation (Status, No) ..."):
                try:
                    team_rows, team_meta = load_team_from_google(url)
                    save_team_cache(team_rows, team_meta)
                    st.session_state["team_rows"] = team_rows
                    st.session_state["team_meta"] = team_meta
                    st.success(
                        f"โหลดแล้ว **{team_meta['total']:,}** แถว · {team_meta.get('per_sheet')}"
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"ดึงชีตไม่สำเร็จ: {e}")
                    st.info(
                        "ถ้าชีตเป็น private — แชร์เป็น Anyone with the link "
                        "หรือ Export CSV จาก Individual/Corporation แล้วอัปโหลดแทน"
                    )
        if "team_rows" in st.session_state:
            team_rows = st.session_state["team_rows"]
            team_meta = st.session_state.get("team_meta") or {}
        elif cached:
            team_rows, team_meta = cached

    elif src == "ใช้ cache ล่าสุด":
        if not cached:
            st.warning("ยังไม่มี cache — ดึงจาก Google Sheet หรืออัปโหลด CSV ก่อน")
        else:
            team_rows, team_meta = cached
            st.success(f"ใช้ cache {team_meta.get('total', 0):,} แถว")

    else:
        ups = st.file_uploader(
            "อัปโหลด CSV จากชีตทีม (Individual / Corporation)",
            type=["csv"],
            accept_multiple_files=True,
            key="team_csv_up",
        )
        if ups and st.button("โหลด CSV ทีม", type="primary", key="btn_team_csv"):
            all_rows = []
            for f in ups:
                all_rows.extend(load_team_from_upload(f.getvalue(), filename=f.name))
            team_meta = {
                "total": len(all_rows),
                "loaded_at": datetime.now().isoformat(timespec="seconds"),
                "source": "upload",
                "files": [f.name for f in ups],
            }
            save_team_cache(all_rows, team_meta)
            st.session_state["team_rows"] = all_rows
            st.session_state["team_meta"] = team_meta
            team_rows = all_rows
            st.success(f"โหลด {len(all_rows):,} แถวจาก {len(ups)} ไฟล์")
        elif "team_rows" in st.session_state:
            team_rows = st.session_state["team_rows"]
            team_meta = st.session_state.get("team_meta") or {}
        elif cached:
            team_rows, team_meta = cached

    if not team_rows:
        st.info("โหลดชีตทีมเพื่อเริ่มเทียบ — กด **ดึงข้อมูลจาก Google Sheet**")
        return

    # ── แสดงสรุป Status จากชีตทีม ──
    st.subheader("สรุป Status จากชีตทีม (manual)")
    tdf = pd.DataFrame(team_rows)
    status_counts = (
        tdf["status"]
        .fillna("(ว่าง)")
        .replace("", "(ว่าง)")
        .value_counts()
        .rename_axis("Status")
        .reset_index(name="จำนวน")
    )
    c_s1, c_s2 = st.columns([1, 1])
    with c_s1:
        st.dataframe(status_counts, use_container_width=True, hide_index=True)
        if "business_type" in tdf.columns:
            by_biz = (
                tdf.groupby(["business_type", tdf["status"].fillna("(ว่าง)").replace("", "(ว่าง)")])
                .size()
                .reset_index(name="จำนวน")
                .rename(columns={"status": "Status", "business_type": "ประเภท"})
            )
            st.markdown("**แยก Individual / Corporate**")
            st.dataframe(by_biz, use_container_width=True, hide_index=True)
    with c_s2:
        if not status_counts.empty:
            fig_s = px.bar(
                status_counts,
                x="Status",
                y="จำนวน",
                text="จำนวน",
                color_discrete_sequence=["#C8102E"],
                title="จำนวนตาม Status (ชีตทีม)",
            )
            fig_s.update_traces(textposition="outside")
            fig_s.update_layout(height=360, xaxis_title="", yaxis_title="จำนวน")
            style_plotly(fig_s)
            st.plotly_chart(fig_s, use_container_width=True)

    with st.expander("ดูตัวอย่างข้อมูลจากชีตทีม (No · ชื่อร้าน · Status)", expanded=False):
        preview = tdf.rename(
            columns={
                "no": "เลข No",
                "shop_name": "ชื่อร้าน",
                "status": "Status",
                "business_type": "Business Type",
                "docs_requested": "เอกสารที่ขอ",
                "pic": "PIC",
                "remark": "Remark",
                "sheet": "ชีต",
            }
        )
        show_cols = [
            c
            for c in [
                "เลข No",
                "ชื่อร้าน",
                "Status",
                "Business Type",
                "เอกสารที่ขอ",
                "PIC",
                "Remark",
                "ชีต",
            ]
            if c in preview.columns
        ]
        st.dataframe(
            preview[show_cols].head(500),
            use_container_width=True,
            hide_index=True,
            height=360,
        )
        st.caption(f"แสดง 500 แถวแรก จากทั้งหมด {len(preview):,} · จับคู่กับระบบด้วยเลข No")

    # ── pick system snapshot ──
    st.subheader("2) เลือก snapshot ระบบ")
    dates = [s["snapshot_date"] for s in snaps]
    c1, c2 = st.columns(2)
    with c1:
        selected = st.selectbox(
            "วันที่ระบบ",
            dates,
            format_func=fmt_date,
            index=0,
            key="team_sys_date",
        )
    with c2:
        biz_label = business_type_selector("team_biz")
    biz = biz_filter_value(biz_label)

    sys_records = get_records(selected, business_type=biz)

    with st.spinner("กำลังเทียบข้อมูล..."):
        result = reconcile(team_rows, sys_records, business_type=biz)

    summary = result["summary"]
    st.subheader("3) สรุปความต่าง")

    biz_note = biz if biz else "ทั้งหมด"
    lines = [
        "สรุปความต่าง  ทีม (manual)  ↔  ระบบ",
        "─" * 48,
        f"วันที่ระบบ          : {fmt_date(selected)}",
        f"Business Type      : {biz_note}",
        f"ชีตทีมทั้งหมด       : {summary['team_total']:,}",
        f"รายการในระบบ (ดิบ) : {summary.get('system_raw_total', summary['system_total']):,}",
        f"ใช้เทียบ (ล่าสุด/No): {summary['system_total']:,}"
        + (
            f"  (ตัดเคสเก่า {summary.get('system_deduped', 0):,})"
            if summary.get("system_deduped")
            else ""
        ),
        "หมายเหตุ: จับคู่ด้วยเลข No เป็นหลัก · ต่อ 1 No ใช้ created_at ล่าสุด",
        "─" * 48,
        f"จับคู่ชื่อร้านได้              {summary['matched']:>8,}",
        f"สถานะไม่ตรงกัน               {summary['mismatch_count']:>8,}",
        f"ทีมขอเอกสาร (ในระบบ)         {summary['need_docs_count']:>8,}",
        f"ทีมครบ แต่ระบบยัง Requested  {summary['complete_but_requested_count']:>8,}",
        f"ทีมขอเอกสาร แต่ระบบ Approved {summary['need_but_approved_count']:>8,}",
        f"มีในระบบ ไม่เจอในชีตทีม       {summary['only_system']:>8,}",
        f"ทีมขอเอกสาร นอก export ระบบ  {summary['only_team_need_docs']:>8,}",
        "─" * 48,
    ]

    # status cross as compact code table
    pairs = summary.get("pair_counts") or []
    if pairs:
        lines.append("ตารางไขว้สถานะ (ทีม × ระบบ)")
        lines.append(f"{'ทีม':<22} {'ระบบ':<12} {'จำนวน':>8}")
        lines.append("─" * 48)
        for p in pairs:
            team_s = str(p.get("team") or "(ว่าง)")
            sys_s = str(p.get("system") or "-")
            cnt = int(p.get("count") or 0)
            if len(team_s) > 20:
                team_s = team_s[:19] + "…"
            lines.append(f"{team_s:<22} {sys_s:<12} {cnt:>8,}")
        lines.append("─" * 48)

    doc_counts = summary.get("doc_counts") or {}
    if doc_counts:
        lines.append("เอกสารที่ทีมระบุว่าขาด (ในระบบ + ขอเอกสาร)")
        lines.append(f"{'เอกสาร':<28} {'จำนวนร้าน':>10}")
        lines.append("─" * 48)
        for doc, cnt in doc_counts.items():
            d = doc if len(doc) <= 26 else doc[:25] + "…"
            lines.append(f"{d:<28} {int(cnt):>10,}")
        lines.append("─" * 48)

    report = "\n".join(lines)
    st.code(report, language=None)

    # ── PIC error charts ──
    st.subheader("3.1) PIC ที่ข้อมูลไม่ตรงเยอะสุด")
    st.caption("นับจากรายการที่จับคู่ชื่อร้านได้ · PIC ว่าง = (ไม่ระบุ)")

    def _pic_name(row: dict) -> str:
        p = (row.get("pic") or "").strip()
        return p if p else "(ไม่ระบุ)"

    def _pic_counts(rows: list[dict], top_n: int = 15) -> pd.DataFrame:
        c = {}
        for r in rows:
            p = _pic_name(r)
            c[p] = c.get(p, 0) + 1
        items = sorted(c.items(), key=lambda x: (-x[1], x[0]))[:top_n]
        return pd.DataFrame(items, columns=["PIC", "จำนวน"])

    def _pic_bar(df: pd.DataFrame, title: str, color: str = "#C8102E"):
        if df.empty:
            st.info(f"ไม่มีข้อมูล — {title}")
            return
        fig = px.bar(
            df.sort_values("จำนวน", ascending=True),
            x="จำนวน",
            y="PIC",
            orientation="h",
            text="จำนวน",
            title=title,
            color_discrete_sequence=[color],
        )
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(
            height=max(320, 28 * len(df) + 100),
            margin=dict(l=10, r=40, t=50, b=10),
            xaxis_title="จำนวนร้าน",
            yaxis_title="",
            yaxis=dict(categoryorder="total ascending"),
        )
        style_plotly(fig)
        st.plotly_chart(fig, use_container_width=True)

    pic_categories = [
        {
            "key": "complete_req",
            "title": "ทีมครบ แต่ระบบยัง Requested",
            "color": "#e57373",
            "rows": result["complete_but_requested"],
        },
        {
            "key": "need_appr",
            "title": "ทีมขอเอกสาร แต่ระบบ Approved",
            "color": "#8B0000",
            "rows": result["need_but_approved"],
        },
    ]

    # stacked overview: top PICs by category totals
    error_rows = []
    for cat in pic_categories:
        for r in cat["rows"]:
            error_rows.append({"PIC": _pic_name(r), "หมวด": cat["title"]})

    if error_rows:
        edf = pd.DataFrame(error_rows)
        top_pics = (
            edf.groupby("PIC")
            .size()
            .sort_values(ascending=False)
            .head(12)
            .index.tolist()
        )
        edf_top = edf[edf["PIC"].isin(top_pics)]
        stack = (
            edf_top.groupby(["PIC", "หมวด"])
            .size()
            .reset_index(name="จำนวน")
        )
        order = (
            stack.groupby("PIC")["จำนวน"]
            .sum()
            .sort_values(ascending=True)
            .index.tolist()
        )
        fig_stack = px.bar(
            stack,
            x="จำนวน",
            y="PIC",
            color="หมวด",
            orientation="h",
            title="Top PIC ตามจำนวนข้อมูลไม่ตรง (แยกหมวด)",
            color_discrete_map={
                "ทีมครบ แต่ระบบยัง Requested": "#e57373",
                "ทีมขอเอกสาร แต่ระบบ Approved": "#8B0000",
            },
            category_orders={"PIC": order},
        )
        fig_stack.update_layout(
            height=max(380, 32 * len(order) + 120),
            margin=dict(l=10, r=20, t=50, b=10),
            xaxis_title="จำนวนร้าน",
            yaxis_title="",
            legend_title="",
            barmode="stack",
        )
        style_plotly(fig_stack)
        st.plotly_chart(fig_stack, use_container_width=True)

        # ranking table
        rank = (
            edf.groupby("PIC")
            .size()
            .reset_index(name="รวมไม่ตรง")
            .sort_values("รวมไม่ตรง", ascending=False)
        )
        for cat in pic_categories:
            sub = _pic_counts(cat["rows"], top_n=999)
            sub = sub.rename(columns={"จำนวน": cat["title"]})
            rank = rank.merge(sub, on="PIC", how="left")
        rank = rank.fillna(0)
        for c in rank.columns:
            if c != "PIC":
                rank[c] = rank[c].astype(int)
        st.markdown("**จัดอันดับ PIC (ข้อมูลไม่ตรง)**")
        st.dataframe(rank, use_container_width=True, hide_index=True, height=320)
        st.download_button(
            "ดาวน์โหลดอันดับ PIC (CSV)",
            rank.to_csv(index=False).encode("utf-8-sig"),
            file_name="pic_mismatch_ranking.csv",
            mime="text/csv",
            key="dl_pic_rank",
        )
    else:
        st.info("ไม่พบรายการข้อมูลไม่ตรงในหมวดที่เลือก — ยังไม่มีกราฟ PIC")

    # per-category charts
    st.markdown("**กราฟแยกแต่ละหมวด (Top 15 PIC)**")
    g1, g2 = st.columns(2)
    for i, cat in enumerate(pic_categories):
        with (g1 if i == 0 else g2):
            _pic_bar(
                _pic_counts(cat["rows"], top_n=15),
                f"{cat['title']} ({len(cat['rows']):,})",
                color=cat["color"],
            )

    # detail tabs
    st.subheader("4) รายละเอียด")
    st.caption(
        "จับคู่ด้วย **เลข No เป็นหลัก** (ชื่อร้านเปลี่ยนยังเทียบได้) · "
        "สถานะระบบใช้คำขอที่ **created_at ใหม่สุด** ต่อ No เท่านั้น"
    )
    t1, t2, t3, t4, t5 = st.tabs(
        [
            f"❗ สถานะไม่ตรง ({summary['mismatch_count']:,})",
            f"📎 เอกสารที่ขาด ({summary['need_docs_count']:,})",
            f"⚠️ ทีมครบ/ระบบ Requested ({summary['complete_but_requested_count']:,})",
            f"🆕 ระบบอย่างเดียว ({summary['only_system']:,})",
            f"📋 ทีมขอเอกสารนอก export ({summary['only_team_need_docs']:,})",
        ]
    )

    def _show_df(rows: list, cols: list[str] | None = None, key: str = "df") -> None:
        if not rows:
            st.info("ไม่มีรายการ")
            return

        # build rows with explicit first columns: เลข No | ชื่อร้าน
        display_rows = []
        for r in rows:
            no_val = r.get("No")
            if no_val is None or no_val == "":
                no_val = r.get("no") or r.get("NO") or ""
            item = {
                "เลข No": str(no_val).strip() if no_val is not None else "",
                "ชื่อร้าน": r.get("shop_name") or "",
            }
            # remaining fields in fixed friendly order
            mapping = [
                ("business_type", "Business Type"),
                ("team_status", "สถานะทีม"),
                ("system_shop_name", "ชื่อร้านในระบบ"),
                ("system_status", "สถานะระบบ (ล่าสุด)"),
                ("system_created_at", "created_at ล่าสุด"),
                ("match_by", "จับคู่ด้วย"),
                ("system_request_count", "จำนวนคำขอในระบบ"),
                ("system_older_skipped", "เคสเก่าที่ตัดทิ้ง"),
                ("reason", "เหตุผล"),
                ("missing_docs", "เอกสารที่ขาด"),
                ("team_docs_raw", "เอกสารที่ขอ (ทีม)"),
                ("docs_not_in_system_msg", "เอกสารทีมที่ระบบไม่ระบุ"),
                ("system_docs", "เอกสารในระบบ"),
                ("remark", "Remark"),
                ("pic", "PIC"),
                ("tel", "Tel"),
                ("request_id", "Request ID"),
                ("shop_id", "Shop ID"),
                ("team_sheet", "ชีตทีม"),
            ]
            allowed = set(cols) if cols else None
            for src, label in mapping:
                if allowed is not None and src not in allowed:
                    continue
                val = r.get(src, "")
                if isinstance(val, list):
                    val = ", ".join(str(x) for x in val)
                item[label] = val if val is not None else ""
            display_rows.append(item)

        df = pd.DataFrame(display_rows)

        # sort by เลข No numeric
        no_num = pd.to_numeric(df["เลข No"], errors="coerce")
        df = (
            df.assign(_no_sort=no_num)
            .sort_values(by=["_no_sort", "ชื่อร้าน"], na_position="last")
            .drop(columns=["_no_sort"])
            .reset_index(drop=True)
        )

        # force column order: เลข No first, ชื่อร้าน second
        front = ["เลข No", "ชื่อร้าน"]
        rest = [c for c in df.columns if c not in front]
        df = df[front + rest]

        search = st.text_input("ค้นหา เลข No / ชื่อร้าน / PIC", key=f"search_{key}")
        if search:
            q = search.lower()
            mask = (
                df.astype(str)
                .apply(lambda col: col.str.lower().str.contains(q, na=False))
                .any(axis=1)
            )
            df = df[mask]

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            height=440,
            column_config={
                "เลข No": st.column_config.TextColumn(
                    "เลข No",
                    help="เลข No จากชีตทีม (manual)",
                    width="small",
                ),
                "ชื่อร้าน": st.column_config.TextColumn(
                    "ชื่อร้าน",
                    width="medium",
                ),
            },
        )
        st.caption(f"{len(df):,} รายการ · คอลัมน์แรก = เลข No · คอลัมน์สอง = ชื่อร้าน")
        st.download_button(
            "ดาวน์โหลด CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"team_vs_system_{key}.csv",
            mime="text/csv",
            key=f"dl_{key}",
        )

    with t1:
        st.caption("จุดที่สถานะทีมกับระบบไม่สอดคล้องกัน — ควรไล่เช็คก่อน")
        _show_df(
            result["mismatches"],
            [
                "No",
                "shop_name",
                "system_shop_name",
                "business_type",
                "team_status",
                "system_status",
                "system_created_at",
                "match_by",
                "system_request_count",
                "system_older_skipped",
                "reason",
                "team_docs_raw",
                "missing_docs",
                "remark",
                "pic",
                "request_id",
            ],
            key="mismatch",
        )

    with t2:
        st.caption(
            "ร้านที่ทีมติดสถานะ **ขอเอกสารเพิ่มเติม** และอยู่ในระบบ — "
            "คอลัมน์เอกสารที่ขาด / เอกสารที่ขอ (ทีม) บอกว่าขาดอะไร"
        )
        _show_df(
            result["need_docs"],
            [
                "No",
                "shop_name",
                "system_shop_name",
                "business_type",
                "team_status",
                "system_status",
                "system_created_at",
                "match_by",
                "system_request_count",
                "system_older_skipped",
                "missing_docs",
                "team_docs_raw",
                "docs_not_in_system_msg",
                "system_docs",
                "remark",
                "pic",
                "tel",
                "request_id",
            ],
            key="need_docs",
        )

    with t3:
        st.caption(
            "ทีมติ๊กว่าเอกสารครบแล้ว แต่ระบบยังเป็น Requested — "
            "อาจยังไม่ sync หรือยังไม่ได้กดอัปเดตในระบบ"
        )
        _show_df(
            result["complete_but_requested"],
            [
                "No",
                "shop_name",
                "business_type",
                "team_status",
                "system_status",
                "system_created_at",
                "system_request_count",
                "system_older_skipped",
                "pic",
                "remark",
                "request_id",
                "shop_id",
            ],
            key="complete_req",
        )

    with t4:
        st.caption("มีใน export ระบบ แต่หาชื่อร้านไม่เจอในชีตทีม (ชื่อสะกดคนละแบบ / ยังไม่ลงชีต)")
        _show_df(
            result["only_system"],
            [
                "No",
                "shop_name",
                "business_type",
                "system_status",
                "system_docs",
                "shop_id",
                "request_id",
            ],
            key="only_system",
        )

    with t5:
        st.caption(
            "ทีมยังขอเอกสาร แต่ไม่มีใน snapshot ระบบที่เลือก — "
            "อาจปิดเคสในระบบแล้ว / อยู่วันอื่น / ชื่อคนละแบบ"
        )
        rows = result["only_team_need_docs"]
        if len(rows) > 5000:
            st.warning(f"มี {len(rows):,} รายการ — แสดง 5,000 แรก")
            rows = rows[:5000]
        _show_df(
            rows,
            [
                "No",
                "shop_name",
                "business_type",
                "team_status",
                "missing_docs",
                "team_docs_raw",
                "remark",
                "pic",
                "tel",
            ],
            key="only_team",
        )


def page_sheet_browse() -> None:
    """เมนูใหม่: ดึง Google Sheet มาดูอย่างเดียว (ไม่เทียบระบบ)"""
    page_hero(
        "📋",
        "ดูข้อมูล Sheet",
        "ดึง Individual + Corporation จาก Google Sheet มาดูว่าร้านไหนสถานะอะไร · Primary key = No",
    )

    st.markdown(
        f"ชีตเริ่มต้น: [{DEFAULT_SHEET_ID[:12]}…]({DEFAULT_SHEET_URL})"
    )

    cached = load_team_cache()
    url = st.text_input("ลิงก์ Google Sheet", value=DEFAULT_SHEET_URL, key="sheet_browse_url")
    st.caption("ดึงแท็บ **Individual** + **Corporation** · ต้องแชร์ Anyone with the link (Viewer)")

    col_btn1, col_btn2, _ = st.columns([1, 1, 2])
    with col_btn1:
        pull = st.button("ดึงข้อมูลจาก Sheet", type="primary", key="btn_sheet_browse_pull", use_container_width=True)
    with col_btn2:
        use_cache = st.button("ใช้ cache ล่าสุด", key="btn_sheet_browse_cache", use_container_width=True)

    rows: list = []
    meta: dict = {}

    if pull:
        with st.spinner("กำลังดึง Individual + Corporation ..."):
            try:
                rows, meta = load_team_from_google(url)
                save_team_cache(rows, meta)
                st.session_state["sheet_browse_rows"] = rows
                st.session_state["sheet_browse_meta"] = meta
                # sync กับเมนูเทียบ manual ด้วย
                st.session_state["team_rows"] = rows
                st.session_state["team_meta"] = meta
                st.success(f"ดึงสำเร็จ **{meta['total']:,}** แถว · {meta.get('per_sheet')}")
            except Exception as e:  # noqa: BLE001
                st.error(f"ดึงชีตไม่สำเร็จ: {e}")
                st.info("แชร์ชีตเป็น Anyone with the link หรือ Export CSV แล้วอัปโหลดในเมนูเทียบ manual")
                return
    elif use_cache:
        if not cached:
            st.warning("ยังไม่มี cache — กดดึงจาก Sheet ก่อน")
            return
        rows, meta = cached
        st.session_state["sheet_browse_rows"] = rows
        st.session_state["sheet_browse_meta"] = meta
        st.info(f"ใช้ cache {meta.get('total', 0):,} แถว · โหลดเมื่อ {meta.get('loaded_at', '—')}")
    elif "sheet_browse_rows" in st.session_state:
        rows = st.session_state["sheet_browse_rows"]
        meta = st.session_state.get("sheet_browse_meta") or {}
    elif cached:
        rows, meta = cached
        st.caption(f"แสดง cache ล่าสุด · {meta.get('total', 0):,} แถว · {meta.get('loaded_at', '—')}")

    if not rows:
        st.info("กด **ดึงข้อมูลจาก Sheet** เพื่อดูรายการร้านค้า")
        return

    df = pd.DataFrame(rows)
    # normalize columns for display
    df = df.rename(
        columns={
            "no": "เลข No",
            "shop_name": "ชื่อร้าน",
            "status": "Status",
            "business_type": "Business Type",
            "docs_requested": "เอกสารที่ขอ",
            "remark": "Remark",
            "pic": "PIC",
            "tel": "Tel",
            "note": "Note",
            "sheet": "ชีต",
        }
    )
    if "เลข No" in df.columns:
        df["เลข No"] = df["เลข No"].fillna("").astype(str)
    if "Status" in df.columns:
        df["Status"] = df["Status"].fillna("").replace("", "(ว่าง)")

    # summary metrics
    st.subheader("สรุป")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("ร้านทั้งหมด", f"{len(df):,}")
    if "Business Type" in df.columns:
        m2.metric("Individual", f"{(df['Business Type'] == 'Individual').sum():,}")
        m3.metric("Corporate", f"{(df['Business Type'] == 'Corporate').sum():,}")
    with_no = (df["เลข No"].astype(str).str.strip() != "").sum() if "เลข No" in df.columns else 0
    m4.metric("มีเลข No", f"{with_no:,}")

    # status breakdown
    st.markdown("**จำนวนตาม Status**")
    if "Status" in df.columns:
        sc = (
            df["Status"]
            .value_counts()
            .rename_axis("Status")
            .reset_index(name="จำนวน")
        )
        c1, c2 = st.columns([1, 1])
        with c1:
            st.dataframe(sc, use_container_width=True, hide_index=True)
            if "Business Type" in df.columns:
                cross = (
                    df.groupby(["Business Type", "Status"])
                    .size()
                    .reset_index(name="จำนวน")
                )
                st.markdown("**Status × ประเภท**")
                st.dataframe(cross, use_container_width=True, hide_index=True)
        with c2:
            fig = px.bar(
                sc,
                x="Status",
                y="จำนวน",
                text="จำนวน",
                color_discrete_sequence=["#C8102E"],
                title="Status จาก Google Sheet",
            )
            fig.update_traces(textposition="outside")
            fig.update_layout(height=360, xaxis_title="", yaxis_title="จำนวน")
            style_plotly(fig)
            st.plotly_chart(fig, use_container_width=True)

    # filters
    st.subheader("รายการร้านค้า")
    f1, f2, f3 = st.columns(3)
    with f1:
        biz_opts = ["ทั้งหมด"]
        if "Business Type" in df.columns:
            biz_opts += sorted(df["Business Type"].dropna().unique().tolist())
        biz_sel = st.selectbox("Business Type", biz_opts, key="sheet_biz")
    with f2:
        st_opts = ["ทั้งหมด"]
        if "Status" in df.columns:
            st_opts += sorted(df["Status"].dropna().unique().tolist())
        st_sel = st.selectbox("Status", st_opts, key="sheet_status")
    with f3:
        pic_opts = ["ทั้งหมด"]
        if "PIC" in df.columns:
            pics = sorted({str(p).strip() for p in df["PIC"].fillna("") if str(p).strip()})
            pic_opts += pics
        pic_sel = st.selectbox("PIC", pic_opts, key="sheet_pic")

    search = st.text_input("ค้นหา เลข No / ชื่อร้าน / Tel", key="sheet_search")

    view = df.copy()
    if biz_sel != "ทั้งหมด" and "Business Type" in view.columns:
        view = view[view["Business Type"] == biz_sel]
    if st_sel != "ทั้งหมด" and "Status" in view.columns:
        view = view[view["Status"] == st_sel]
    if pic_sel != "ทั้งหมด" and "PIC" in view.columns:
        view = view[view["PIC"].fillna("").astype(str).str.strip() == pic_sel]
    if search:
        q = search.lower()
        cols = [c for c in ["เลข No", "ชื่อร้าน", "Tel", "PIC", "Status"] if c in view.columns]
        mask = False
        for c in cols:
            mask = mask | view[c].fillna("").astype(str).str.lower().str.contains(q, na=False)
        view = view[mask]

    # sort by No
    if "เลข No" in view.columns:
        no_num = pd.to_numeric(view["เลข No"], errors="coerce")
        view = (
            view.assign(_n=no_num)
            .sort_values(by=["_n", "ชื่อร้าน"] if "ชื่อร้าน" in view.columns else ["_n"], na_position="last")
            .drop(columns=["_n"])
            .reset_index(drop=True)
        )

    show_cols = [
        c
        for c in [
            "เลข No",
            "ชื่อร้าน",
            "Status",
            "Business Type",
            "เอกสารที่ขอ",
            "Remark",
            "PIC",
            "Tel",
            "ชีต",
        ]
        if c in view.columns
    ]

    st.dataframe(
        view[show_cols],
        use_container_width=True,
        hide_index=True,
        height=480,
        column_config={
            "เลข No": st.column_config.TextColumn("เลข No", width="small"),
            "ชื่อร้าน": st.column_config.TextColumn("ชื่อร้าน", width="medium"),
            "Status": st.column_config.TextColumn("Status", width="medium"),
        },
    )
    st.caption(f"แสดง {len(view):,} / {len(df):,} รายการ")

    st.download_button(
        "ดาวน์โหลด CSV (ตามตัวกรอง)",
        view[show_cols].to_csv(index=False).encode("utf-8-sig"),
        file_name="sheet_shops.csv",
        mime="text/csv",
        key="dl_sheet_browse",
    )


def _load_sheet_rows_for_page() -> tuple[list, dict]:
    """Get team/sheet rows from session or cache (shared with ดูข้อมูล Sheet)."""
    if "sheet_browse_rows" in st.session_state and st.session_state["sheet_browse_rows"]:
        return (
            st.session_state["sheet_browse_rows"],
            st.session_state.get("sheet_browse_meta") or {},
        )
    if "team_rows" in st.session_state and st.session_state["team_rows"]:
        return st.session_state["team_rows"], st.session_state.get("team_meta") or {}
    cached = load_team_cache()
    if cached:
        return cached[0], cached[1]
    return [], {}


def page_need_docs_vs_system() -> None:
    """
    เมนู: ร้านที่ชีต = ขอเอกสารเพิ่มเติม เทียบกับ snapshot ระบบ (primary key = No)
    """
    page_hero(
        "📎",
        "ขอเอกสาร vs ระบบ",
        "เอาเฉพาะร้าน Status = ขอเอกสารเพิ่มเติม จาก Sheet มาเทียบกับไฟล์ที่อัปโหลด · จับคู่ด้วยเลข No",
    )

    # ── 1) Sheet data ──
    st.subheader("1) ข้อมูลจาก Sheet")
    sheet_rows, sheet_meta = _load_sheet_rows_for_page()

    c1, c2, c3 = st.columns([1, 1, 2])
    with c1:
        if st.button("ดึง Sheet ใหม่", type="primary", key="btn_need_pull"):
            with st.spinner("กำลังดึง Individual + Corporation ..."):
                try:
                    sheet_rows, sheet_meta = load_team_from_google(DEFAULT_SHEET_URL)
                    save_team_cache(sheet_rows, sheet_meta)
                    st.session_state["sheet_browse_rows"] = sheet_rows
                    st.session_state["sheet_browse_meta"] = sheet_meta
                    st.session_state["team_rows"] = sheet_rows
                    st.session_state["team_meta"] = sheet_meta
                    st.success(f"ดึงแล้ว {sheet_meta.get('total', 0):,} แถว")
                except Exception as e:  # noqa: BLE001
                    st.error(f"ดึงไม่สำเร็จ: {e}")
                    return
    with c2:
        if st.button("ใช้ cache Sheet", key="btn_need_cache"):
            cached = load_team_cache()
            if not cached:
                st.warning("ยังไม่มี cache — ไปเมนูดูข้อมูล Sheet หรือกดดึง Sheet ใหม่")
            else:
                sheet_rows, sheet_meta = cached
                st.session_state["sheet_browse_rows"] = sheet_rows
                st.session_state["sheet_browse_meta"] = sheet_meta
                st.info(f"cache {sheet_meta.get('total', 0):,} แถว")

    sheet_rows, sheet_meta = _load_sheet_rows_for_page()
    if not sheet_rows:
        st.warning(
            "ยังไม่มีข้อมูล Sheet — กด **ดึง Sheet ใหม่** หรือไปเมนู **ดูข้อมูล Sheet** ดึงก่อน"
        )
        return

    need_rows = [
        r
        for r in sheet_rows
        if (r.get("status") or "").strip() == TEAM_STATUS_NEED_DOCS
    ]
    st.caption(
        f"Sheet ทั้งหมด **{len(sheet_rows):,}** แถว · "
        f"Status = ขอเอกสารเพิ่มเติม **{len(need_rows):,}** ร้าน · "
        f"โหลดเมื่อ {sheet_meta.get('loaded_at', '—')}"
    )
    if not need_rows:
        st.info("ใน Sheet ไม่มีร้านที่ Status = ขอเอกสารเพิ่มเติม")
        return

    # ── 2) System snapshot ──
    st.subheader("2) เลือกข้อมูลระบบที่อัปโหลด")
    snaps = list_snapshots()
    if not snaps:
        st.warning("ยังไม่มี snapshot ระบบ — ไปเมนู **อัปโหลด** ก่อน")
        return

    dates = [s["snapshot_date"] for s in snaps]
    d1, d2 = st.columns(2)
    with d1:
        selected = st.selectbox(
            "วันที่ snapshot ระบบ",
            dates,
            format_func=fmt_date,
            index=0,
            key="need_sys_date",
        )
    with d2:
        biz_label = business_type_selector("need_biz")
    biz = biz_filter_value(biz_label)

    if biz:
        need_rows = [r for r in need_rows if (r.get("business_type") or "") == biz]

    sys_records = get_records(selected, business_type=biz)
    if not sys_records:
        st.warning("snapshot นี้ไม่มีรายการ (หรือกรอง Business Type แล้วว่าง)")
        return

    # ── 3) Match by No ──
    by_shop_id, by_name, by_no = build_system_candidate_index(sys_records)

    found: list[dict] = []
    not_found: list[dict] = []
    no_no: list[dict] = []  # sheet rows without No

    for team in need_rows:
        no = normalize_no(team.get("no") or team.get("No"))
        if not no:
            no_no.append(
                {
                    "เลข No": "",
                    "ชื่อร้าน (Sheet)": team.get("shop_name") or "",
                    "Status Sheet": team.get("status") or "",
                    "Business Type": team.get("business_type") or "",
                    "PIC": team.get("pic") or "",
                    "เอกสารที่ขอ": team.get("docs_requested") or "",
                    "ชีต": team.get("sheet") or "",
                    "หมายเหตุ": "ไม่มีเลข No ใน Sheet",
                }
            )
            continue

        rec, candidates, match_by = resolve_latest_system(
            team.get("shop_name"),
            None,
            no,
            by_shop_id,
            by_name,
            by_no,
        )
        if not rec or match_by != "No":
            # บังคับ primary = No เท่านั้น (ไม่ fallback ชื่อ ถ้าระบุ No แล้วไม่เจอ)
            if no not in by_no:
                not_found.append(
                    {
                        "เลข No": no,
                        "ชื่อร้าน (Sheet)": team.get("shop_name") or "",
                        "Status Sheet": TEAM_STATUS_NEED_DOCS,
                        "Business Type": team.get("business_type") or "",
                        "PIC": team.get("pic") or "",
                        "Tel": team.get("tel") or "",
                        "เอกสารที่ขอ": team.get("docs_requested") or "",
                        "Remark": team.get("remark") or "",
                        "ชีต": team.get("sheet") or "",
                    }
                )
                continue
            # มีใน by_no แต่ resolve ไม่ได้ (ไม่ควรเกิด)
            rec = max(by_no[no], key=lambda r: r.get("created_at") or "")
            match_by = "No"
            candidates = by_no[no]

        found.append(
            {
                "เลข No": no,
                "ชื่อร้าน (Sheet)": team.get("shop_name") or "",
                "ชื่อร้าน (ระบบ)": rec.get("shop_name") or "",
                "Status Sheet": TEAM_STATUS_NEED_DOCS,
                "Status ระบบ": rec.get("status") or "",
                "Business Type": rec.get("business_type")
                or team.get("business_type")
                or "",
                "created_at ระบบ": rec.get("created_at") or "",
                "จับคู่ด้วย": match_by,
                "PIC": team.get("pic") or "",
                "เอกสารที่ขอ (Sheet)": team.get("docs_requested") or "",
                "Request ID": rec.get("request_id") or "",
                "Shop ID": rec.get("shop_id") or "",
            }
        )

    # ── 4) Summary ──
    st.subheader("3) สรุปผลเทียบ")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("ขอเอกสารใน Sheet", f"{len(need_rows):,}")
    m2.metric("เจอในระบบ (No ตรง)", f"{len(found):,}")
    m3.metric("หาไม่เจอในระบบ", f"{len(not_found):,}")
    m4.metric("Sheet ไม่มีเลข No", f"{len(no_no):,}")

    if found:
        st.markdown("**สถานะในระบบ ของร้านที่เจอ (ขอเอกสารใน Sheet)**")
        status_df = (
            pd.DataFrame(found)["Status ระบบ"]
            .value_counts()
            .rename_axis("Status ระบบ")
            .reset_index(name="จำนวน")
        )
        g1, g2 = st.columns([1, 1])
        with g1:
            st.dataframe(status_df, use_container_width=True, hide_index=True)
        with g2:
            fig = px.bar(
                status_df,
                x="Status ระบบ",
                y="จำนวน",
                text="จำนวน",
                color="Status ระบบ",
                color_discrete_map=STATUS_COLORS,
                title="Status ระบบ (จับคู่ด้วย No)",
            )
            fig.update_traces(textposition="outside")
            fig.update_layout(height=340, showlegend=False, xaxis_title="", yaxis_title="จำนวน")
            style_plotly(fig)
            st.plotly_chart(fig, use_container_width=True)

    # ── 5) Detail tables ──
    st.subheader("4) รายละเอียด")
    t_found, t_miss, t_nono = st.tabs(
        [
            f"✅ เจอในระบบ ({len(found):,})",
            f"❌ หาไม่เจอ ({len(not_found):,})",
            f"⚠️ Sheet ไม่มี No ({len(no_no):,})",
        ]
    )

    def _table(data: list[dict], key: str) -> None:
        if not data:
            st.info("ไม่มีรายการ")
            return
        df = pd.DataFrame(data)
        if "เลข No" in df.columns:
            nn = pd.to_numeric(df["เลข No"], errors="coerce")
            sort_cols = ["_n"] + (["ชื่อร้าน (Sheet)"] if "ชื่อร้าน (Sheet)" in df.columns else [])
            df = (
                df.assign(_n=nn)
                .sort_values(by=sort_cols, na_position="last")
                .drop(columns=["_n"])
                .reset_index(drop=True)
            )
        q = st.text_input("ค้นหา No / ชื่อร้าน / PIC", key=f"need_q_{key}")
        if q:
            ql = q.lower()
            mask = df.astype(str).apply(
                lambda c: c.str.lower().str.contains(ql, na=False)
            ).any(axis=1)
            df = df[mask]
        st.dataframe(df, use_container_width=True, hide_index=True, height=440)
        st.caption(f"{len(df):,} รายการ")
        st.download_button(
            "ดาวน์โหลด CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"need_docs_{key}.csv",
            mime="text/csv",
            key=f"dl_need_{key}",
        )

    with t_found:
        st.caption("ร้านที่ Sheet = ขอเอกสารเพิ่มเติม และมีเลข No ตรงกับระบบ · แสดง Status ปัจจุบันในระบบ")
        # filter by system status
        if found:
            sys_statuses = sorted({r["Status ระบบ"] for r in found if r.get("Status ระบบ")})
            pick = st.multiselect(
                "กรอง Status ระบบ",
                sys_statuses,
                default=sys_statuses,
                key="need_sys_status_filter",
            )
            filtered = [r for r in found if r.get("Status ระบบ") in pick] if pick else found
        else:
            filtered = found
        _table(filtered, "found")

    with t_miss:
        st.caption("มีใน Sheet (ขอเอกสารเพิ่มเติม) แต่ **ไม่มีเลข No นี้** ใน snapshot ระบบที่เลือก")
        _table(not_found, "missing")

    with t_nono:
        st.caption("แถวใน Sheet ที่ Status = ขอเอกสารเพิ่มเติม แต่ไม่มีค่า No — เทียบด้วย No ไม่ได้")
        _table(no_no, "no_no")


def page_history() -> None:
    page_hero("🗂️", "ประวัติ Snapshot", "จัดการและย้อนดูไฟล์ที่อัปโหลดไว้")
    snaps = list_snapshots()
    if not snaps:
        st.info("ยังไม่มี snapshot")
        return

    for s in snaps:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2, 2, 3, 1])
            c1.markdown(f"### {fmt_date(s['snapshot_date'])}")
            c2.markdown(f"**{s['total_rows']:,}** รายการ")
            c3.caption(f"`{s['source_filename']}` · อัปโหลด {s['uploaded_at']}")
            if c4.button("ลบ", key=f"del_{s['snapshot_date']}", type="secondary"):
                delete_snapshot(s["snapshot_date"])
                st.rerun()
            counts = summary_status_counts(s["summary"])
            parts = [f"**{stt}:** {counts.get(stt, 0):,}" for stt in STATUS_ORDER]
            by_type = summary_by_type(s["summary"])
            if by_type:
                type_parts = [
                    f"**{bt}:** {int((by_type.get(bt) or {}).get('total') or 0):,}"
                    for bt in BUSINESS_TYPES
                    if bt in by_type
                ]
                if type_parts:
                    parts.append(" | ".join(type_parts))
            st.markdown(" · ".join(parts))


# ── Shell ───────────────────────────────────────────────────────────


def render_sidebar() -> str:
    with st.sidebar:
        uri = logo_data_uri()
        logo_html = (
            f'<img class="sb-logo-img" src="{uri}" alt="Thaimart" />'
            if uri
            else '<div class="sb-logo-img" style="display:flex;align-items:center;justify-content:center;color:#C8102E;font-weight:800;">TM</div>'
        )
        st.markdown(
            f"""
            <div class="sb-brand">
              {logo_html}
              <p class="sb-title">Thaimart</p>
              <p class="sb-sub">Shop Request Status · ติดตามสถานะร้านค้า</p>
            </div>
            <div class="sb-section">เมนูหลัก</div>
            """,
            unsafe_allow_html=True,
        )

        labels = [f"{icon}  {name}" for name, icon, _ in MENU]
        if "nav_page" not in st.session_state:
            st.session_state.nav_page = labels[0]

        page_label = st.radio(
            "เมนู",
            labels,
            key="nav_page",
            label_visibility="collapsed",
        )

        snaps = list_snapshots()
        st.markdown("---")
        latest = fmt_date(snaps[0]["snapshot_date"]) if snaps else "—"
        total = f"{snaps[0]['total_rows']:,}" if snaps else "—"
        st.markdown(
            f"""
            <div class="sb-card">
              <div class="k">Snapshot ทั้งหมด</div>
              <div class="v">{len(snaps)}</div>
              <div class="k">ล่าสุด</div>
              <div class="v">{latest}</div>
              <div class="k">จำนวนรายการ</div>
              <div class="v">{total}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # map label back to page key
    for name, icon, key in MENU:
        if page_label == f"{icon}  {name}":
            return key
    return "dashboard"


def main() -> None:
    init_db()
    inject_styles()
    page = render_sidebar()

    if page == "dashboard":
        page_dashboard()
    elif page == "upload":
        page_upload()
    elif page == "sheet":
        page_sheet_browse()
    elif page == "need_docs":
        page_need_docs_vs_system()
    elif page == "compare":
        page_compare()
    elif page == "team":
        page_team_compare()
    elif page == "trends":
        page_trends()
    else:
        page_history()


if __name__ == "__main__":
    main()
