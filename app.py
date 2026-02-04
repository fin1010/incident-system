import streamlit as st
import bcrypt
import pandas as pd
from datetime import datetime
from database import cursor, conn
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
import io

# =================================================
# PAGE CONFIG
# =================================================
st.set_page_config(
    page_title="Care Home Incident Recording System",
    layout="wide",
)

# =================================================
# BRAND COLOURS (MATCH UI + PDF)
# =================================================
BRAND_DARK = colors.HexColor("#0f172a")
BRAND_CARD = colors.HexColor("#1e293b")
BRAND_ACCENT = colors.HexColor("#2563eb")
TEXT_LIGHT = colors.white

# =================================================
# GLOBAL DARK UI STYLING
# =================================================
st.markdown(
    """
    <style>
    html, body, [class*="css"] {
        font-family: "Inter", "Segoe UI", Arial, sans-serif;
    }

    .main { background-color: #0f172a; }

    .block-container {
        padding-top: 2rem;
        color: #f8fafc;
    }

    h1, h2, h3 { color: #f8fafc; }

    .app-card {
        background-color: #1e293b;
        padding: 1.2rem 1.5rem;
        border-radius: 10px;
        margin-bottom: 1.2rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.40);
    }

    .stButton > button {
        background-color: #2563eb;
        color: white;
        border-radius: 8px;
        padding: 0.55rem 1rem;
        font-weight: 600;
        border: none;
    }
    .stButton > button:hover {
        background-color: #1d4ed8;
    }

    label { color: #e5e7eb !important; }

    thead tr th {
        background-color: #334155 !important;
        color: white !important;
    }
    tbody tr td {
        background-color: #f8fafc !important;
        color: #0f172a !important;
    }

    .stAlert { border-radius: 10px; }
    </style>
    """,
    unsafe_allow_html=True
)

# =================================================
# HELPERS
# =================================================
def set_user_password(user_id: int, new_password: str) -> None:
    new_hash = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
    cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
    conn.commit()

# =================================================
# SESSION STATE
# =================================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

# =================================================
# LOGIN
# =================================================
if not st.session_state.logged_in:
    st.markdown(
        """
        <div class="app-card">
            <h2 style="margin:0">Care Home Incident Recording System</h2>
            <p style="margin:0.25rem 0 0;color:#cbd5f5">
                Secure incident recording, management review and inspection evidence
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Log in"):
        cursor.execute(
            "SELECT id, care_home_id, password_hash, role FROM users WHERE username = ?",
            (username.strip(),)
        )
        user = cursor.fetchone()

        if user and bcrypt.checkpw(password.encode(), user[2].encode()):
            st.session_state.logged_in = True
            st.session_state.user_id = user[0]
            st.session_state.care_home_id = user[1]
            st.session_state.role = user[3]
            st.rerun()
        else:
            st.error("Invalid username or password")

    with st.expander("Forgot password?", expanded=False):
        st.write("If you cannot access your account, contact your care home manager or support.")
        st.caption("Support: support@yourcompany.co.uk")

# =================================================
# MAIN APP
# =================================================
else:
    st.markdown(
        """
        <div class="app-card">
            <h2 style="margin:0">Incident Management</h2>
            <p style="margin:0.25rem 0 0;color:#cbd5f5">
                Recording, management review and inspection governance
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    # ------------------------------
    # HOW TO USE
    # ------------------------------
    with st.expander("How to use this system", expanded=False):
        st.markdown(
            """
            ### Purpose
            This system supports recording, management review, and inspection-ready evidence for clinical and safety incidents.

            **Staff workflow**
            1. Record incidents promptly and factually  
            2. Ensure resident details and description are accurate  
            3. Save for manager review  

            **Manager workflow**
            1. Review incidents regularly  
            2. Document learning and outcomes  
            3. Sign off to lock records  
            4. Generate inspection evidence PDF as required  

            **Important**
            - Reviewed incidents are locked and cannot be edited  
            - Each care home retains ownership of its data  
            """
        )

    if st.session_state.role == "staff":
        st.info("You are logged in as staff. Please record incidents accurately and promptly.")
    else:
        st.info("You are logged in as a manager. Please review and sign off incidents to maintain governance.")

    # =================================================
    # INCIDENT FORM (WITH RESIDENT DETAILS SECTION)
    # =================================================
    with st.expander("Record Clinical / Safety Incident", expanded=True):
        with st.form("incident_form"):
            st.markdown("### Resident details")
            resident_name = st.text_input("Resident full name")
            resident_dob = st.date_input("Resident date of birth")
            resident_id = st.text_input("Resident identifier (e.g. care home ID / NHS number)")

            st.markdown("---")
            st.markdown("### Incident details")

            incident_datetime = st.datetime_input("Date and time of incident", value=datetime.now())

            category = st.selectbox(
                "Incident category",
                [
                    "Fall",
                    "Medication-related incident",
                    "Behaviour / aggression",
                    "Injury",
                    "Safeguarding concern",
                    "Other",
                ],
            )

            location = st.text_input("Location of incident")
            description = st.text_area(
                "Description of incident",
                help="Provide a clear, factual account. Avoid opinion or assumption.",
            )
            action_taken = st.text_area("Immediate action taken")

            col1, col2 = st.columns(2)
            with col1:
                medical = st.radio("Was medical advice sought?", ["Yes", "No"])
            with col2:
                family = st.radio("Was the family or representative informed?", ["Yes", "No", "Not required"])

            outcome = st.text_input("Outcome / resident status following the incident")

            submitted = st.form_submit_button("Save incident record")

        if submitted:
            if not resident_name.strip():
                st.error("Please enter the resident's full name.")
            else:
                cursor.execute(
                    """
                    INSERT INTO incidents (
                        care_home_id,
                        incident_datetime,
                        resident_name,
                        resident_dob,
                        resident_id,
                        category,
                        location,
                        description,
                        action_taken,
                        medical_advice,
                        family_informed,
                        outcome,
                        reviewed
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        st.session_state.care_home_id,
                        incident_datetime.isoformat(),
                        resident_name.strip(),
                        resident_dob.isoformat(),
                        resident_id.strip(),
                        category,
                        location.strip(),
                        description.strip(),
                        action_taken.strip(),
                        medical,
                        family,
                        outcome.strip(),
                    ),
                )
                conn.commit()
                st.success("Incident recorded successfully. A manager will review and sign off this record.")
                st.rerun()

    st.markdown("---")

    # =================================================
    # INCIDENT LOG + FILTERS
    # =================================================
    st.subheader("Incident Log")

    f1, f2, f3, f4 = st.columns(4)
    with f1:
        status_filter = st.selectbox("Status", ["All", "Pending", "Reviewed"])
    with f2:
        category_filter = st.selectbox(
            "Category",
            ["All", "Fall", "Medication-related incident", "Behaviour / aggression", "Injury", "Safeguarding concern", "Other"],
        )
    with f3:
        resident_search = st.text_input("Resident name contains")
    with f4:
        resident_id_search = st.text_input("Resident ID equals")

    sql = """
    SELECT id, incident_datetime, resident_name, resident_dob, resident_id, category, location, reviewed
    FROM incidents
    WHERE care_home_id = ?
    """
    params = [st.session_state.care_home_id]

    if status_filter == "Pending":
        sql += " AND reviewed = 0"
    elif status_filter == "Reviewed":
        sql += " AND reviewed = 1"

    if category_filter != "All":
        sql += " AND category = ?"
        params.append(category_filter)

    if resident_search.strip():
        sql += " AND resident_name LIKE ?"
        params.append(f"%{resident_search.strip()}%")

    if resident_id_search.strip():
        sql += " AND resident_id = ?"
        params.append(resident_id_search.strip())

    sql += " ORDER BY incident_datetime DESC"

    cursor.execute(sql, tuple(params))
    rows = cursor.fetchall()

    if rows:
        df = pd.DataFrame(
            rows,
            columns=["ID", "Date and Time", "Resident Name", "DOB", "Resident ID", "Category", "Location", "Reviewed"],
        )
        df["Date and Time"] = pd.to_datetime(df["Date and Time"])
        df["Reviewed"] = df["Reviewed"].apply(lambda x: "Reviewed" if x == 1 else "Pending")
        st.dataframe(df, use_container_width=True)
        st.caption("Reviewed incidents are locked and cannot be edited. This supports audit integrity and inspection compliance.")
    else:
        st.info("No incidents recorded yet (or none match your filters).")

    # =================================================
    # MANAGER: REVIEW & LOCK + RESET STAFF PASSWORDS
    # =================================================
    if st.session_state.role == "manager":
        st.markdown("---")
        st.markdown("<div class='app-card'><strong>Manager-only section</strong></div>", unsafe_allow_html=True)

        # -------- Review
        st.subheader("Management Review and Sign-off")

        # Get unreviewed incidents for this care home
        cursor.execute(
            """
            SELECT id, incident_datetime, resident_name, category
            FROM incidents
            WHERE care_home_id = ? AND reviewed = 0
            ORDER BY incident_datetime DESC
            """,
            (st.session_state.care_home_id,),
        )
        unreviewed_rows = cursor.fetchall()

        if unreviewed_rows:
            options = {
                f"{r[1]} — {r[2]} — {r[3]} (ID {r[0]})": r[0]
                for r in unreviewed_rows
            }
            selected_label = st.selectbox("Select incident to review", list(options.keys()))
            incident_id = options[selected_label]

            reviewed_by = st.text_input("Reviewed by (manager name)")
            review_notes = st.text_area("Management review, learning, and outcome")
            further_action = st.radio("Is further action required?", ["No", "Yes"])

            if st.button("Manager sign-off and lock record"):
                cursor.execute(
                    """
                    UPDATE incidents
                    SET reviewed = 1,
                        reviewed_by = ?,
                        review_date = ?,
                        review_notes = ?,
                        further_action = ?
                    WHERE id = ? AND care_home_id = ?
                    """,
                    (
                        reviewed_by.strip(),
                        datetime.now().isoformat(),
                        review_notes.strip(),
                        further_action,
                        incident_id,
                        st.session_state.care_home_id,
                    ),
                )
                conn.commit()
                st.success("Incident reviewed and locked.")
                st.rerun()
        else:
            st.success("There are no incidents awaiting review.")

        # -------- Reset staff passwords
        with st.expander("Reset a staff password", expanded=False):
            cursor.execute(
                "SELECT id, username FROM users WHERE care_home_id = ? AND role = 'staff' ORDER BY username",
                (st.session_state.care_home_id,),
            )
            staff_rows = cursor.fetchall()

            if not staff_rows:
                st.info("No staff accounts found for this care home.")
            else:
                staff_map = {u: i for (i, u) in staff_rows}
                staff_user = st.selectbox("Select staff user", list(staff_map.keys()))
                new_pw = st.text_input("New temporary password", type="password")
                new_pw2 = st.text_input("Confirm temporary password", type="password")

                if st.button("Reset staff password"):
                    if len(new_pw) < 8:
                        st.error("Password must be at least 8 characters.")
                    elif new_pw != new_pw2:
                        st.error("Passwords do not match.")
                    else:
                        set_user_password(staff_map[staff_user], new_pw)
                        st.success("Password reset successfully.")

    # =================================================
    # PDF EXPORT — BRANDED (MANAGER ONLY)
    # =================================================
    if st.session_state.role == "manager":
        st.markdown("---")
        st.subheader("CQC Inspection Evidence Pack")

        start_date = st.date_input("From date")
        end_date = st.date_input("To date")

        if st.button("Generate Inspection PDF"):
            cursor.execute(
                """
                SELECT incident_datetime,
                       resident_name, resident_dob, resident_id,
                       category, location, description,
                       action_taken, outcome,
                       reviewed_by, review_notes, review_date
                FROM incidents
                WHERE care_home_id = ?
                  AND reviewed = 1
                  AND date(incident_datetime) BETWEEN ? AND ?
                ORDER BY incident_datetime ASC
                """,
                (
                    st.session_state.care_home_id,
                    start_date.isoformat(),
                    end_date.isoformat(),
                ),
            )
            incidents = cursor.fetchall()

            if not incidents:
                st.warning("No reviewed incidents found for this date range.")
            else:
                buffer = io.BytesIO()
                pdf = canvas.Canvas(buffer, pagesize=A4)
                width, height = A4

                # Header bar
                pdf.setFillColor(BRAND_DARK)
                pdf.rect(0, height - 80, width, 80, fill=1, stroke=0)

                pdf.setFillColor(TEXT_LIGHT)
                pdf.setFont("Helvetica-Bold", 18)
                pdf.drawString(40, height - 50, "Incident Evidence Pack")

                pdf.setFont("Helvetica", 10)
                pdf.drawString(
                    40,
                    height - 70,
                    f"Date range: {start_date} to {end_date} | Generated: {datetime.now().strftime('%d %b %Y')}",
                )

                y = height - 110

                for idx, inc in enumerate(incidents, start=1):
                    if y < 170:
                        pdf.showPage()
                        y = height - 60

                    # Incident card header
                    pdf.setFillColor(BRAND_CARD)
                    pdf.rect(30, y - 15, width - 60, 22, fill=1, stroke=0)

                    pdf.setFillColor(TEXT_LIGHT)
                    pdf.setFont("Helvetica-Bold", 11)
                    pdf.drawString(40, y, f"Incident {idx}")
                    y -= 30

                    labels = [
                        ("Incident date", inc[0]),
                        ("Resident name", inc[1]),
                        ("Date of birth", inc[2]),
                        ("Resident ID", inc[3]),
                        ("Category", inc[4]),
                        ("Location", inc[5]),
                        ("Description", inc[6]),
                        ("Action taken", inc[7]),
                        ("Outcome", inc[8]),
                        ("Reviewed by", inc[9]),
                        ("Review notes", inc[10]),
                        ("Review date", inc[11]),
                    ]

                    for label, value in labels:
                        pdf.setFillColor(BRAND_ACCENT)
                        pdf.setFont("Helvetica-Bold", 9)
                        pdf.drawString(40, y, f"{label}:")

                        pdf.setFillColor(colors.black)
                        pdf.setFont("Helvetica", 9)
                        pdf.drawString(150, y, str(value) if value is not None else "")
                        y -= 12

                    y -= 15

                pdf.save()
                buffer.seek(0)

                st.download_button(
                    "Download Inspection Evidence PDF",
                    data=buffer,
                    file_name="incident_evidence_pack.pdf",
                    mime="application/pdf",
                )

    # =================================================
    # DATA & PRIVACY (Confidence)
    # =================================================
    st.markdown("---")
    st.subheader("Data Protection & Privacy")
    st.markdown(
        """
        **Your data ownership**  
        Each care home retains full ownership of its data. Records are only accessible to authorised users of your care home.

        **Security**  
        Passwords are securely hashed and never stored in plain text. Access is restricted by user role (staff / manager).  
        Reviewed incidents are locked to preserve audit integrity.

        **Retention and deletion**  
        Data is retained for operational and regulatory purposes. A care home may request deletion of its data at any time.

        **Use of data**  
        Data is not shared with third parties and is not used for marketing or training.
        """
    )
    st.caption("For data access or deletion requests, please contact support.")

    # =================================================
    # ACCOUNT: CHANGE PASSWORD (ALL USERS)
    # =================================================
    st.markdown("---")
    st.subheader("Account")
    with st.expander("Change password", expanded=False):
        current_pw = st.text_input("Current password", type="password")
        new_pw = st.text_input("New password (min 8 characters)", type="password")
        new_pw2 = st.text_input("Confirm new password", type="password")

        if st.button("Update password"):
            cursor.execute("SELECT password_hash FROM users WHERE id = ?", (st.session_state.user_id,))
            row = cursor.fetchone()

            if not row or not bcrypt.checkpw(current_pw.encode(), row[0].encode()):
                st.error("Current password is incorrect.")
            elif len(new_pw) < 8:
                st.error("New password must be at least 8 characters.")
            elif new_pw != new_pw2:
                st.error("New password and confirmation do not match.")
            else:
                set_user_password(st.session_state.user_id, new_pw)
                st.success("Password updated successfully.")

    # =================================================
    # LOG OUT
    # =================================================
    st.markdown("---")
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()
