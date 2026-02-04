# app.py
# Streamlit Care Home Incident System (Staff + Manager) with Governance Nudges
# Includes:
# - Login with bcrypt-hashed passwords and roles (staff/manager)
# - Resident details section
# - Incident logging (staff)
# - Manager review + sign-off (locks record)
# - Governance prompts (role-specific guidance, “what next” nudges, footer reassurance)
# - Optional PDF export of a reviewed incident (ReportLab)

import os
import sqlite3
from datetime import datetime
from typing import Optional

import streamlit as st
import bcrypt

# Optional but recommended (used for tables)
try:
    import pandas as pd
except Exception:
    pd = None

# Optional (used for PDF export)
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
except Exception:
    canvas = None  # If reportlab not installed, PDF export will be disabled.

APP_TITLE = "Incident System"
DB_PATH = os.path.join(os.path.dirname(__file__), "incident_system.db")

# -----------------------------
# Database helpers
# -----------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    # Users table: username unique, bcrypt hash, role
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash BLOB NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('staff','manager')),
            created_at TEXT NOT NULL
        )
        """
    )

    # Residents table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS residents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            dob TEXT,
            nhs_number TEXT,
            room TEXT,
            notes TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    # Incidents table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resident_id INTEGER,
            resident_name_snapshot TEXT NOT NULL,
            incident_datetime TEXT NOT NULL,
            location TEXT,
            category TEXT,
            description TEXT NOT NULL,
            immediate_actions TEXT,
            severity TEXT,
            reported_by TEXT NOT NULL,
            created_at TEXT NOT NULL,

            reviewed INTEGER NOT NULL DEFAULT 0,
            reviewed_by TEXT,
            reviewed_at TEXT,
            learning TEXT,
            actions TEXT,

            FOREIGN KEY (resident_id) REFERENCES residents(id)
        )
        """
    )

    conn.commit()
    conn.close()


def seed_admin_if_empty():
    """Create a default manager if no users exist. Change credentials after first run."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM users")
    count = cur.fetchone()["c"]
    if count == 0:
        default_username = "admin"
        default_password = "admin123"  # CHANGE AFTER FIRST LOGIN
        password_hash = bcrypt.hashpw(default_password.encode("utf-8"), bcrypt.gensalt())
        cur.execute(
            """
            INSERT INTO users (username, password_hash, role, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (default_username, password_hash, "manager", datetime.utcnow().isoformat()),
        )
        conn.commit()
    conn.close()


# -----------------------------
# Auth helpers
# -----------------------------
def verify_login(username: str, password: str) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = ?", (username.strip(),))
    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    stored_hash = row["password_hash"]
    if bcrypt.checkpw(password.encode("utf-8"), stored_hash):
        return {"username": row["username"], "role": row["role"]}
    return None


def ensure_session_defaults():
    if "is_authed" not in st.session_state:
        st.session_state.is_authed = False
    if "username" not in st.session_state:
        st.session_state.username = None
    if "role" not in st.session_state:
        st.session_state.role = None


def do_logout():
    st.session_state.is_authed = False
    st.session_state.username = None
    st.session_state.role = None
    st.rerun()


# -----------------------------
# Data access
# -----------------------------
def add_resident(full_name: str, dob: str, nhs_number: str, room: str, notes: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO residents (full_name, dob, nhs_number, room, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (full_name.strip(), dob.strip() or None, nhs_number.strip() or None, room.strip() or None, notes.strip() or None, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


def list_residents():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM residents ORDER BY full_name ASC")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_resident(resident_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM residents WHERE id = ?", (resident_id,))
    row = cur.fetchone()
    conn.close()
    return row


def create_incident(
    resident_id: Optional[int],
    resident_name_snapshot: str,
    incident_datetime: str,
    location: str,
    category: str,
    description: str,
    immediate_actions: str,
    severity: str,
    reported_by: str,
):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO incidents (
            resident_id, resident_name_snapshot, incident_datetime,
            location, category, description, immediate_actions,
            severity, reported_by, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            resident_id,
            resident_name_snapshot.strip(),
            incident_datetime,
            location.strip() or None,
            category.strip() or None,
            description.strip(),
            immediate_actions.strip() or None,
            severity.strip() or None,
            reported_by.strip(),
            datetime.utcnow().isoformat(),
        ),
    )
    conn.commit()
    conn.close()


def list_incidents(limit: int = 200):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM incidents
        ORDER BY datetime(incident_datetime) DESC
        LIMIT ?
        """,
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def list_unreviewed_incidents():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM incidents
        WHERE reviewed = 0
        ORDER BY datetime(incident_datetime) DESC
        """
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def review_incident(incident_id: int, reviewed_by: str, learning: str, actions: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE incidents
        SET reviewed = 1,
            reviewed_by = ?,
            reviewed_at = ?,
            learning = ?,
            actions = ?
        WHERE id = ? AND reviewed = 0
        """,
        (
            reviewed_by,
            datetime.utcnow().isoformat(),
            learning.strip() or None,
            actions.strip() or None,
            incident_id,
        ),
    )
    conn.commit()
    conn.close()


def get_incident(incident_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,))
    row = cur.fetchone()
    conn.close()
    return row


# -----------------------------
# PDF export (optional)
# -----------------------------
def incident_to_pdf_bytes(incident_row) -> Optional[bytes]:
    if canvas is None:
        return None

    from io import BytesIO

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    y = height - 50
    line_gap = 16

    def draw_line(label, value):
        nonlocal y
        c.setFont("Helvetica-Bold", 10)
        c.drawString(50, y, f"{label}:")
        c.setFont("Helvetica", 10)
        text = (value or "").strip()
        c.drawString(170, y, text[:120])
        y -= line_gap

    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "Incident Record (Reviewed)")
    y -= 30

    draw_line("Incident ID", str(incident_row["id"]))
    draw_line("Resident", incident_row["resident_name_snapshot"])
    draw_line("Incident date/time", incident_row["incident_datetime"])
    draw_line("Location", incident_row["location"])
    draw_line("Category", incident_row["category"])
    draw_line("Severity", incident_row["severity"])
    draw_line("Reported by", incident_row["reported_by"])
    y -= 10

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Description")
    y -= 18
    c.setFont("Helvetica", 10)
    for chunk in wrap_text((incident_row["description"] or "").strip(), 95):
        c.drawString(50, y, chunk)
        y -= 14
        if y < 80:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Immediate actions")
    y -= 18
    c.setFont("Helvetica", 10)
    for chunk in wrap_text((incident_row["immediate_actions"] or "").strip(), 95):
        c.drawString(50, y, chunk)
        y -= 14
        if y < 80:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Manager review")
    y -= 18
    draw_line("Reviewed", "Yes")
    draw_line("Reviewed by", incident_row["reviewed_by"])
    draw_line("Reviewed at", incident_row["reviewed_at"])

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Learning")
    y -= 18
    c.setFont("Helvetica", 10)
    for chunk in wrap_text((incident_row["learning"] or "").strip(), 95):
        c.drawString(50, y, chunk)
        y -= 14
        if y < 80:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

    y -= 10
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Actions")
    y -= 18
    c.setFont("Helvetica", 10)
    for chunk in wrap_text((incident_row["actions"] or "").strip(), 95):
        c.drawString(50, y, chunk)
        y -= 14
        if y < 80:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

    c.showPage()
    c.save()
    return buf.getvalue()


def wrap_text(text: str, max_chars: int):
    if not text:
        return [""]
    words = text.split()
    lines = []
    cur = []
    cur_len = 0
    for w in words:
        add = len(w) + (1 if cur else 0)
        if cur_len + add <= max_chars:
            cur.append(w)
            cur_len += add
        else:
            lines.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
    if cur:
        lines.append(" ".join(cur))
    return lines


# -----------------------------
# UI
# -----------------------------
def login_ui():
    st.subheader("Login")

    with st.form("login_form"):
        username = st.text_input("Username", autocomplete="username")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Log in")

    if submitted:
        auth = verify_login(username, password)
        if not auth:
            st.error("Invalid username or password.")
            return
        st.session_state.is_authed = True
        st.session_state.username = auth["username"]
        st.session_state.role = auth["role"]
        st.rerun()

    st.caption("Default manager (first run): username `admin` / password `admin123` (change after login).")


def header_ui():
    st.title(APP_TITLE)
    st.caption("Clinician-designed incident logging to support safety, audit integrity, and inspection readiness.")


def role_guidance_ui():
    # --- STEP 3.2 — ROLE-SPECIFIC GUIDANCE (as requested) ---
    if st.session_state.get("role") == "staff":
        st.info(
            "You are logged in as staff. "
            "Please record incidents accurately and promptly. "
            "Incidents cannot be edited once reviewed by a manager."
        )

    if st.session_state.get("role") == "manager":
        st.info(
            "You are logged in as a manager. "
            "Please review incidents regularly, record learning, and sign off to lock records. "
            "Reviewed incidents are used for inspection evidence."
        )


def resident_section_ui():
    st.subheader("Resident details")

    residents = list_residents()
    resident_options = [("— Select resident —", None)]
    for r in residents:
        label = f"{r['full_name']}  ·  Room {r['room'] or '-'}  ·  DOB {r['dob'] or '-'}"
        resident_options.append((label, r["id"]))

    selected_label = st.selectbox("Choose resident", options=[x[0] for x in resident_options], index=0)
    selected_id = dict(resident_options).get(selected_label)

    with st.expander("Add a new resident", expanded=False):
        with st.form("add_resident_form"):
            full_name = st.text_input("Full name *")
            dob = st.text_input("DOB (e.g. 1940-06-12)")
            nhs = st.text_input("NHS number")
            room = st.text_input("Room")
            notes = st.text_area("Notes")
            add = st.form_submit_button("Add resident")

        if add:
            if not full_name.strip():
                st.error("Full name is required.")
            else:
                add_resident(full_name, dob, nhs, room, notes)
                st.success("Resident added.")
                st.rerun()

    # Show resident snapshot
    resident_name_snapshot = ""
    if selected_id:
        r = get_resident(selected_id)
        resident_name_snapshot = r["full_name"]
        st.caption(f"Selected: **{r['full_name']}** (Room {r['room'] or '-'})")
    else:
        resident_name_snapshot = st.text_input("Resident name (if not on list) *")

    return selected_id, resident_name_snapshot


def incident_form_ui():
    st.subheader("Record an incident")

    resident_id, resident_name_snapshot = resident_section_ui()

    with st.form("incident_form"):
        col1, col2 = st.columns(2)
        with col1:
            incident_date = st.date_input("Incident date *")
        with col2:
            incident_time = st.time_input("Incident time *")

        location = st.text_input("Location (e.g. Room 12, Dining area)")
        category = st.selectbox(
            "Category",
            ["", "Fall", "Medication", "Safeguarding", "Behaviour", "Pressure area", "Infection", "Other"],
        )
        severity = st.selectbox("Severity", ["", "Low", "Moderate", "High", "Critical"])
        description = st.text_area("Description *", placeholder="What happened? Include factual details and observed symptoms.")
        immediate_actions = st.text_area("Immediate actions", placeholder="What was done immediately? e.g. first aid, escalation, family informed.")

        submit = st.form_submit_button("Submit incident")

    if submit:
        if not resident_name_snapshot or not resident_name_snapshot.strip():
            st.error("Resident name is required (select resident or type name).")
            return

        if not description.strip():
            st.error("Description is required.")
            return

        dt_str = datetime.combine(incident_date, incident_time).strftime("%Y-%m-%d %H:%M:%S")

        create_incident(
            resident_id=resident_id,
            resident_name_snapshot=resident_name_snapshot,
            incident_datetime=dt_str,
            location=location,
            category=category,
            description=description,
            immediate_actions=immediate_actions,
            severity=severity,
            reported_by=st.session_state.username,
        )

        # --- STEP 3.3A — “WHAT TO DO NEXT” PROMPT (as requested) ---
        st.success(
            "Incident recorded successfully. "
            "A manager will review and sign off this record."
        )


def incidents_table_ui():
    st.subheader("Recent incidents")
    rows = list_incidents(limit=200)

    if not rows:
        st.info("No incidents recorded yet.")
        return

    # If pandas is available, show a nicer table
    if pd is not None:
        df = pd.DataFrame([dict(r) for r in rows])
        # Keep the display clean
        show_cols = [
            "id",
            "incident_datetime",
            "resident_name_snapshot",
            "category",
            "severity",
            "location",
            "reported_by",
            "reviewed",
            "reviewed_by",
        ]
        show_cols = [c for c in show_cols if c in df.columns]
        st.dataframe(df[show_cols], use_container_width=True, hide_index=True)
    else:
        # Fallback without pandas
        for r in rows[:50]:
            st.write(
                f"#{r['id']} · {r['incident_datetime']} · {r['resident_name_snapshot']} · "
                f"{r['category'] or '-'} · Severity {r['severity'] or '-'} · "
                f"Reported by {r['reported_by']} · Reviewed: {'Yes' if r['reviewed'] else 'No'}"
            )


def manager_review_ui():
    st.subheader("Manager review")

    rows = list_unreviewed_incidents()

    if not rows:
        # --- STEP 3.3B — “WHAT TO DO NEXT” PROMPT (as requested) ---
        st.success(
            "There are no incidents awaiting review. "
            "Please ensure incidents are reviewed regularly to maintain compliance."
        )
        return

    st.warning(f"{len(rows)} incident(s) awaiting review.")

    incident_labels = [f"#{r['id']} · {r['incident_datetime']} · {r['resident_name_snapshot']} · {r['category'] or '—'}" for r in rows]
    selected = st.selectbox("Select incident to review", options=incident_labels, index=0)
    incident_id = int(selected.split("·")[0].strip().replace("#", ""))

    incident = get_incident(incident_id)
    st.markdown("### Incident details")
    st.write(f"**Resident:** {incident['resident_name_snapshot']}")
    st.write(f"**Date/time:** {incident['incident_datetime']}")
    st.write(f"**Location:** {incident['location'] or '-'}")
    st.write(f"**Category:** {incident['category'] or '-'}")
    st.write(f"**Severity:** {incident['severity'] or '-'}")
    st.write(f"**Reported by:** {incident['reported_by']}")
    st.write("**Description:**")
    st.write(incident["description"])
    st.write("**Immediate actions:**")
    st.write(incident["immediate_actions"] or "-")

    st.markdown("### Review & sign-off")
    with st.form("review_form"):
        learning = st.text_area("Learning / reflection (for governance)", placeholder="What can we learn? Any systems issues, training needs, or prevention opportunities?")
        actions = st.text_area("Actions taken / follow-up", placeholder="What actions were taken? e.g. GP review, falls plan, equipment changes, staff briefing, family updated.")
        signoff = st.form_submit_button("Sign off (lock record)")

    if signoff:
        review_incident(
            incident_id=incident_id,
            reviewed_by=st.session_state.username,
            learning=learning,
            actions=actions,
        )
        st.success("Signed off. This record is now locked.")
        st.rerun()


def reviewed_incident_export_ui():
    if canvas is None:
        st.caption("PDF export is disabled (install `reportlab` to enable).")
        return

    st.subheader("Export reviewed incident (PDF)")
    # list reviewed incidents
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, incident_datetime, resident_name_snapshot
        FROM incidents
        WHERE reviewed = 1
        ORDER BY datetime(incident_datetime) DESC
        LIMIT 200
        """
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        st.info("No reviewed incidents available for export yet.")
        return

    labels = [f"#{r['id']} · {r['incident_datetime']} · {r['resident_name_snapshot']}" for r in rows]
    selected = st.selectbox("Select reviewed incident", options=labels, index=0, key="pdf_select")
    incident_id = int(selected.split("·")[0].strip().replace("#", ""))

    incident = get_incident(incident_id)
    pdf_bytes = incident_to_pdf_bytes(incident)
    if not pdf_bytes:
        st.error("Could not generate PDF. Ensure reportlab is installed.")
        return

    st.download_button(
        label="Download PDF",
        data=pdf_bytes,
        file_name=f"incident_{incident_id}_reviewed.pdf",
        mime="application/pdf",
    )


def logout_and_footer_ui():
    # --- STEP 3.4 — FOOTER REASSURANCE (as requested) ---
    st.caption(
        "This system supports clinical governance, audit integrity, and inspection readiness."
    )

    st.divider()
    cols = st.columns([1, 1, 2])
    with cols[0]:
        if st.button("Log out"):
            do_logout()


# -----------------------------
# App entry
# -----------------------------
def main():
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    init_db()
    seed_admin_if_empty()
    ensure_session_defaults()

    header_ui()

    if not st.session_state.is_authed:
        login_ui()
        return

    # Welcome panel
    st.markdown(
        f"**Welcome, {st.session_state.username}**  ·  Role: **{st.session_state.role}**"
    )

    # --- STEP 3.2 guidance goes just below welcome ---
    role_guidance_ui()

    # Navigation
    if st.session_state.role == "manager":
        tabs = st.tabs(["Record incident", "Manager review", "Recent incidents", "Export (PDF)"])
        with tabs[0]:
            incident_form_ui()
        with tabs[1]:
            manager_review_ui()
        with tabs[2]:
            incidents_table_ui()
        with tabs[3]:
            reviewed_incident_export_ui()
    else:
        tabs = st.tabs(["Record incident", "Recent incidents"])
        with tabs[0]:
            incident_form_ui()
        with tabs[1]:
            incidents_table_ui()

    logout_and_footer_ui()


if __name__ == "__main__":
    main()
