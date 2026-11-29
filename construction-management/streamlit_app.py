from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st


# ---------------------------------------------------------------------------
# Configuration and database
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Construction Management",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path(os.getenv("CONSTRUCTION_DB_PATH", "construction_management.db"))


@st.cache_resource
def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    db = get_connection()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            client TEXT DEFAULT '',
            location TEXT DEFAULT '',
            contract_value REAL NOT NULL DEFAULT 0,
            budget REAL NOT NULL DEFAULT 0,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            manager TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'กำลังดำเนินงาน',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            wbs_code TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT DEFAULT 'งานทั่วไป',
            weight REAL NOT NULL DEFAULT 0,
            budget REAL NOT NULL DEFAULT 0,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            responsible TEXT DEFAULT '',
            actual_progress REAL NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_id, wbs_code),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS progress_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER NOT NULL,
            report_date TEXT NOT NULL,
            progress REAL NOT NULL,
            quantity REAL NOT NULL DEFAULT 0,
            unit TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER,
            expense_date TEXT NOT NULL,
            category TEXT NOT NULL,
            vendor TEXT DEFAULT '',
            description TEXT DEFAULT '',
            amount REAL NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'รอจ่าย',
            reference_no TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
        );
        """
    )
    db.commit()


def query_df(sql: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    return pd.read_sql_query(sql, get_connection(), params=params)


def execute(sql: str, params: tuple[Any, ...] = ()) -> None:
    db = get_connection()
    db.execute(sql, params)
    db.commit()


def money(value: float | int | None) -> str:
    return f"฿{float(value or 0):,.0f}"


def pct(value: float | int | None) -> str:
    return f"{float(value or 0):.1f}%"


def planned_progress(start_text: str, end_text: str, as_of: date | None = None) -> float:
    today = as_of or date.today()
    start = date.fromisoformat(start_text)
    end = date.fromisoformat(end_text)
    if end <= start:
        return 100.0 if today >= end else 0.0
    if today <= start:
        return 0.0
    if today >= end:
        return 100.0
    return max(0.0, min(100.0, (today - start).days / (end - start).days * 100))


def project_summary(project: dict[str, Any]) -> dict[str, float]:
    tasks = query_df(
        "SELECT weight, actual_progress, start_date, end_date FROM tasks WHERE project_id = ?",
        (project["id"],),
    )
    if tasks.empty or tasks["weight"].sum() <= 0:
        actual = 0.0
        planned = 0.0
    else:
        weights = tasks["weight"].astype(float)
        actual = float((weights * tasks["actual_progress"].astype(float)).sum() / weights.sum())
        plan_values = [
            planned_progress(row.start_date, row.end_date)
            for row in tasks.itertuples(index=False)
        ]
        planned = float((weights * pd.Series(plan_values, index=tasks.index)).sum() / weights.sum())

    spent_row = query_df(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE project_id = ?",
        (project["id"],),
    )
    spent = float(spent_row.iloc[0]["total"]) if not spent_row.empty else 0.0
    budget = float(project.get("budget", 0) or 0)
    contract = float(project.get("contract_value", 0) or 0)
    eac = spent / (actual / 100) if actual > 0 else budget
    return {
        "actual": actual,
        "planned": planned,
        "variance": actual - planned,
        "spent": spent,
        "budget": budget,
        "remaining": budget - spent,
        "budget_used": (spent / budget * 100) if budget > 0 else 0.0,
        "contract": contract,
        "eac": eac,
        "forecast_margin": contract - eac,
    }


def get_projects() -> list[dict[str, Any]]:
    return query_df("SELECT * FROM projects ORDER BY start_date DESC, id DESC").to_dict("records")


def seed_demo_data() -> None:
    db = get_connection()
    existing = db.execute("SELECT id FROM projects WHERE code = 'DEMO-001'").fetchone()
    if existing:
        return
    start = date.today() - timedelta(days=45)
    end = date.today() + timedelta(days=75)
    cursor = db.execute(
        """INSERT INTO projects
        (code, name, client, location, contract_value, budget, start_date, end_date, manager, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "DEMO-001",
            "โครงการถนนคอนกรีตตัวอย่าง",
            "หน่วยงานตัวอย่าง",
            "อำเภอตัวอย่าง จังหวัดเชียงราย",
            2500000,
            2150000,
            start.isoformat(),
            end.isoformat(),
            "ผู้ควบคุมงานตัวอย่าง",
            "กำลังดำเนินงาน",
        ),
    )
    project_id = cursor.lastrowid
    task_specs = [
        ("1.00", "เตรียมพื้นที่และงานสำรวจ", "งานเตรียมการ", 10, 180000, start, start + timedelta(days=12), "ทีมสำรวจ", 100),
        ("2.00", "งานดินและปรับระดับ", "งานดิน", 20, 430000, start + timedelta(days=7), start + timedelta(days=40), "ทีมงานดิน", 85),
        ("3.00", "งานรองพื้นทาง", "งานทาง", 15, 320000, start + timedelta(days=28), start + timedelta(days=60), "ทีมงานทาง", 55),
        ("4.00", "งานคอนกรีต", "งานคอนกรีต", 45, 1000000, start + timedelta(days=50), end - timedelta(days=10), "ทีมคอนกรีต", 20),
        ("5.00", "งานเก็บรายละเอียดและส่งมอบ", "งานส่งมอบ", 10, 220000, end - timedelta(days=14), end, "โฟร์แมน", 0),
    ]
    task_ids = []
    for spec in task_specs:
        cur = db.execute(
            """INSERT INTO tasks
            (project_id, wbs_code, name, category, weight, budget, start_date, end_date, responsible, actual_progress)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id, spec[0], spec[1], spec[2], spec[3], spec[4],
                spec[5].isoformat(), spec[6].isoformat(), spec[7], spec[8],
            ),
        )
        task_ids.append(cur.lastrowid)
    demo_expenses = [
        (task_ids[0], "ค่าวัสดุ", "ร้านวัสดุตัวอย่าง", "หมุดและวัสดุสำรวจ", 42000, "จ่ายแล้ว"),
        (task_ids[1], "ค่าเครื่องจักร", "ผู้ให้เช่าเครื่องจักร", "ค่าเช่าเครื่องจักรงานดิน", 185000, "จ่ายแล้ว"),
        (task_ids[2], "ค่าวัสดุ", "โรงโม่ตัวอย่าง", "วัสดุรองพื้นทาง", 96000, "จ่ายแล้ว"),
        (task_ids[3], "ค่าแรง", "ทีมช่างคอนกรีต", "ค่าแรงงวดเริ่มต้น", 68000, "รอจ่าย"),
    ]
    for task_id, category, vendor, description, amount, payment in demo_expenses:
        db.execute(
            """INSERT INTO expenses
            (project_id, task_id, expense_date, category, vendor, description, amount, payment_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                project_id, task_id, date.today().isoformat(), category,
                vendor, description, amount, payment,
            ),
        )
    db.commit()


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------
def page_title(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def require_project(project_id: int | None) -> bool:
    if project_id is None:
        st.info("กรุณาเลือกโครงการจากแถบด้านซ้าย หรือสร้างโครงการใหม่ในเมนู “โครงการ”")
        return False
    return True


init_db()
projects = get_projects()

st.sidebar.title("🏗️ Construction Manager")
st.sidebar.caption("ระบบติดตามงานก่อสร้าง")
pages = ["ภาพรวม", "โครงการ", "แผนงาน", "รายงานความก้าวหน้า", "รายจ่าย", "รายงานและส่งออก"]
page = st.sidebar.radio("เมนูหลัก", pages)

project_lookup = {p["id"]: p for p in projects}
selected_id = st.sidebar.selectbox(
    "โครงการที่กำลังดู",
    options=[0] + list(project_lookup.keys()),
    format_func=lambda pid: "ทุกโครงการ" if pid == 0 else f"{project_lookup[pid]['code']} — {project_lookup[pid]['name']}",
)
active_project_id = int(selected_id) if selected_id else None
if active_project_id == 0:
    active_project_id = None
active_project = project_lookup.get(active_project_id) if active_project_id else None

st.sidebar.divider()
st.sidebar.caption("รุ่น MVP • ข้อมูลจัดเก็บใน SQLite")
st.sidebar.caption(f"ฐานข้อมูล: {DB_PATH.name}")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
if page == "ภาพรวม":
    page_title("ภาพรวมโครงการ", "ติดตามความก้าวหน้า ต้นทุน และสถานะโครงการในมุมมองเดียว")

    if not projects:
        st.info("ยังไม่มีข้อมูลโครงการ เริ่มต้นด้วยการเพิ่มโครงการ หรือโหลดข้อมูลตัวอย่างเพื่อทดลองระบบ")
        left, right = st.columns(2)
        with left:
            if st.button("เพิ่มโครงการแรก", type="primary", use_container_width=True):
                st.session_state["go_to_projects"] = True
                st.rerun()
        with right:
            if st.button("โหลดข้อมูลตัวอย่าง", use_container_width=True):
                seed_demo_data()
                st.success("เพิ่มชุดข้อมูลตัวอย่างแล้ว")
                st.rerun()
    else:
        summaries = [(p, project_summary(p)) for p in projects]
        total_contract = sum(s["contract"] for _, s in summaries)
        total_spent = sum(s["spent"] for _, s in summaries)
        total_budget = sum(s["budget"] for _, s in summaries)
        avg_progress = (
            sum(s["actual"] for _, s in summaries) / len(summaries)
            if summaries else 0
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("จำนวนโครงการ", f"{len(projects):,} โครงการ")
        c2.metric("มูลค่าสัญญารวม", money(total_contract))
        c3.metric("ต้นทุนจริงสะสม", money(total_spent), f"งบรวม {money(total_budget)}")
        c4.metric("ความก้าวหน้าเฉลี่ย", pct(avg_progress))

        st.subheader("สถานะรายโครงการ")
        portfolio = []
        for project, summary in summaries:
            portfolio.append({
                "รหัส": project["code"],
                "โครงการ": project["name"],
                "ผู้ว่าจ้าง": project["client"],
                "ผลงานจริง": summary["actual"],
                "ตามแผน": summary["planned"],
                "คลาดเคลื่อน": summary["variance"],
                "ต้นทุนจริง": summary["spent"],
                "งบประมาณ": summary["budget"],
                "สถานะ": project["status"],
            })
        portfolio_df = pd.DataFrame(portfolio)
        st.dataframe(
            portfolio_df.style.format({
                "ผลงานจริง": "{:.1f}%",
                "ตามแผน": "{:.1f}%",
                "คลาดเคลื่อน": "{:+.1f}%",
                "ต้นทุนจริง": "฿{:,.0f}",
                "งบประมาณ": "฿{:,.0f}",
            }),
            use_container_width=True,
            hide_index=True,
        )

        if active_project:
            summary = project_summary(active_project)
            st.divider()
            st.subheader(f"{active_project['code']} — {active_project['name']}")
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("ผลงานจริง", pct(summary["actual"]))
            k2.metric("ผลงานตามแผน", pct(summary["planned"]))
            k3.metric("ช้ากว่า/เร็วกว่าแผน", f"{summary['variance']:+.1f}%")
            k4.metric("ใช้ไปจากงบ", pct(summary["budget_used"]))
            st.progress(min(max(summary["actual"] / 100, 0), 1))
            a, b = st.columns(2)
            with a:
                st.metric("ต้นทุนจริง", money(summary["spent"]), f"คงเหลือ {money(summary['remaining'])}")
                st.metric("มูลค่าสัญญา", money(summary["contract"]))
            with b:
                st.metric("งบประมาณต้นทุน", money(summary["budget"]))
                st.metric("ประมาณการต้นทุนเมื่อจบงาน", money(summary["eac"]))
                st.caption("EAC เป็นค่าประมาณเบื้องต้นจากต้นทุนจริง ÷ ความก้าวหน้า ไม่ใช่ค่ารับรองทางบัญชี")

            task_df = query_df(
                """SELECT wbs_code AS WBS, name AS กิจกรรม, weight AS น้ำหนัก,
                start_date AS เริ่ม, end_date AS สิ้นสุด, actual_progress AS ผลงานจริง
                FROM tasks WHERE project_id = ? ORDER BY wbs_code""",
                (active_project_id,),
            )
            if not task_df.empty:
                fig = px.bar(
                    task_df, x="กิจกรรม", y="ผลงานจริง", color="ผลงานจริง",
                    range_y=[0, 100], title="ความก้าวหน้ารายกิจกรรม (%)",
                    hover_data=["WBS", "น้ำหนัก", "เริ่ม", "สิ้นสุด"],
                )
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("เลือกโครงการจากแถบด้านซ้ายเพื่อดูรายละเอียดความก้าวหน้าและต้นทุน")


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
elif page == "โครงการ":
    page_title("จัดการโครงการ", "เพิ่มโครงการและกำหนดมูลค่าสัญญา งบประมาณ และระยะเวลาดำเนินงาน")

    with st.expander("＋ เพิ่มโครงการใหม่", expanded=not bool(projects)):
        with st.form("new_project_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                code = st.text_input("รหัสโครงการ / เลขที่สัญญา *")
                name = st.text_input("ชื่อโครงการ *")
                client = st.text_input("ผู้ว่าจ้าง")
                location = st.text_input("สถานที่ก่อสร้าง")
                manager = st.text_input("ผู้รับผิดชอบโครงการ")
            with c2:
                contract_value = st.number_input("มูลค่าสัญญา (บาท)", min_value=0.0, step=10000.0)
                budget = st.number_input("งบประมาณต้นทุน (บาท)", min_value=0.0, step=10000.0)
                start_date = st.date_input("วันเริ่มโครงการ", value=date.today())
                end_date = st.date_input("วันสิ้นสุดตามสัญญา", value=date.today() + timedelta(days=90))
                status = st.selectbox("สถานะ", ["กำลังดำเนินงาน", "รอเริ่มงาน", "พักโครงการ", "เสร็จสิ้น"])
            submitted = st.form_submit_button("บันทึกโครงการ", type="primary")
            if submitted:
                if not code.strip() or not name.strip():
                    st.error("กรุณากรอกรหัสโครงการและชื่อโครงการ")
                elif end_date < start_date:
                    st.error("วันสิ้นสุดต้องไม่ก่อนวันเริ่มโครงการ")
                else:
                    try:
                        execute(
                            """INSERT INTO projects
                            (code, name, client, location, contract_value, budget, start_date, end_date, manager, status)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                code.strip(), name.strip(), client.strip(), location.strip(),
                                contract_value, budget, start_date.isoformat(), end_date.isoformat(),
                                manager.strip(), status,
                            ),
                        )
                        st.success("บันทึกโครงการแล้ว")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("รหัสโครงการนี้มีอยู่แล้ว กรุณาใช้รหัสอื่น")

    if projects:
        st.subheader("รายการโครงการ")
        rows = []
        for project in projects:
            summary = project_summary(project)
            rows.append({
                "รหัส": project["code"],
                "ชื่อโครงการ": project["name"],
                "ผู้ว่าจ้าง": project["client"],
                "สถานที่": project["location"],
                "มูลค่าสัญญา": project["contract_value"],
                "งบต้นทุน": project["budget"],
                "ผลงานจริง": summary["actual"],
                "ต้นทุนจริง": summary["spent"],
                "เริ่ม": project["start_date"],
                "สิ้นสุด": project["end_date"],
                "สถานะ": project["status"],
            })
        st.dataframe(
            pd.DataFrame(rows).style.format({
                "มูลค่าสัญญา": "฿{:,.0f}", "งบต้นทุน": "฿{:,.0f}",
                "ผลงานจริง": "{:.1f}%", "ต้นทุนจริง": "฿{:,.0f}",
            }),
            use_container_width=True, hide_index=True,
        )


# ---------------------------------------------------------------------------
# Work plan / WBS
# ---------------------------------------------------------------------------
elif page == "แผนงาน":
    page_title("แผนงานก่อสร้าง (WBS)", "แบ่งงานเป็นกิจกรรม กำหนดน้ำหนัก งบประมาณ ผู้รับผิดชอบ และช่วงเวลาดำเนินงาน")
    if require_project(active_project_id):
        st.subheader(f"{active_project['code']} — {active_project['name']}")
        tasks = query_df(
            """SELECT wbs_code AS WBS, name AS กิจกรรม, category AS หมวดงาน,
            weight AS น้ำหนักร้อยละ, budget AS งบประมาณ, start_date AS วันเริ่ม,
            end_date AS วันสิ้นสุด, responsible AS ผู้รับผิดชอบ,
            actual_progress AS ผลงานจริง
            FROM tasks WHERE project_id = ? ORDER BY wbs_code""",
            (active_project_id,),
        )
        total_weight = float(tasks["น้ำหนักร้อยละ"].sum()) if not tasks.empty else 0
        st.metric("น้ำหนักกิจกรรมรวม", pct(total_weight), "เป้าหมายปกติ 100%")
        if total_weight > 100.001:
            st.warning("น้ำหนักกิจกรรมรวมเกิน 100% ควรตรวจสอบก่อนใช้คำนวณผลงานรวม")
        elif total_weight < 99.999 and not tasks.empty:
            st.info("น้ำหนักกิจกรรมรวมยังไม่ครบ 100% ผลงานรวมจะคำนวณตามน้ำหนักที่บันทึก")

        with st.expander("＋ เพิ่มกิจกรรมในแผนงาน", expanded=tasks.empty):
            with st.form("new_task_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                with c1:
                    wbs = st.text_input("รหัส WBS *", placeholder="เช่น 1.00")
                    task_name = st.text_input("ชื่อกิจกรรม *")
                    category = st.selectbox("หมวดงาน", [
                        "งานเตรียมการ", "งานสำรวจ", "งานดิน", "งานระบายน้ำ",
                        "งานทาง", "งานคอนกรีต", "งานโครงสร้าง", "งานสถาปัตย์",
                        "งานระบบ", "งานส่งมอบ", "งานทั่วไป",
                    ])
                with c2:
                    weight = st.number_input("น้ำหนักกิจกรรม (%)", min_value=0.0, max_value=100.0, step=1.0)
                    task_budget = st.number_input("งบประมาณกิจกรรม (บาท)", min_value=0.0, step=1000.0)
                    responsible = st.text_input("ผู้รับผิดชอบ")
                with c3:
                    task_start = st.date_input("วันเริ่มกิจกรรม", value=date.today(), key="task_start")
                    task_end = st.date_input("วันสิ้นสุดกิจกรรม", value=date.today() + timedelta(days=30), key="task_end")
                save_task = st.form_submit_button("บันทึกกิจกรรม", type="primary")
                if save_task:
                    if not wbs.strip() or not task_name.strip():
                        st.error("กรุณากรอกรหัส WBS และชื่อกิจกรรม")
                    elif task_end < task_start:
                        st.error("วันสิ้นสุดกิจกรรมต้องไม่ก่อนวันเริ่ม")
                    else:
                        try:
                            execute(
                                """INSERT INTO tasks
                                (project_id, wbs_code, name, category, weight, budget, start_date, end_date, responsible)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                (
                                    active_project_id, wbs.strip(), task_name.strip(), category,
                                    weight, task_budget, task_start.isoformat(), task_end.isoformat(),
                                    responsible.strip(),
                                ),
                            )
                            st.success("เพิ่มกิจกรรมแล้ว")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("รหัส WBS นี้มีอยู่แล้วในโครงการ")

        if not tasks.empty:
            st.dataframe(
                tasks.style.format({
                    "น้ำหนักร้อยละ": "{:.1f}%", "งบประมาณ": "฿{:,.0f}",
                    "ผลงานจริง": "{:.1f}%",
                }),
                use_container_width=True, hide_index=True,
            )
            timeline = tasks.rename(columns={
                "วันเริ่ม": "เริ่ม", "วันสิ้นสุด": "สิ้นสุด",
                "กิจกรรม": "กิจกรรม", "หมวดงาน": "หมวดงาน",
            })
            fig = px.timeline(
                timeline, x_start="เริ่ม", x_end="สิ้นสุด", y="กิจกรรม",
                color="หมวดงาน", title="แผนงานตามช่วงเวลา",
            )
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Daily progress
# ---------------------------------------------------------------------------
elif page == "รายงานความก้าวหน้า":
    page_title("บันทึกความก้าวหน้ารายวัน", "บันทึกผลงานสะสมของแต่ละกิจกรรม พร้อมปริมาณงานและหมายเหตุหน้างาน")
    if require_project(active_project_id):
        tasks = query_df(
            "SELECT id, wbs_code, name, actual_progress FROM tasks WHERE project_id = ? ORDER BY wbs_code",
            (active_project_id,),
        )
        if tasks.empty:
            st.info("ยังไม่มีรายการกิจกรรม กรุณาเพิ่ม WBS ในเมนู “แผนงาน” ก่อน")
        else:
            task_records = tasks.to_dict("records")
            task_map = {t["id"]: t for t in task_records}
            with st.form("progress_form", clear_on_submit=True):
                chosen_task = st.selectbox(
                    "กิจกรรม",
                    options=list(task_map.keys()),
                    format_func=lambda tid: f"{task_map[tid]['wbs_code']} — {task_map[tid]['name']}",
                )
                c1, c2, c3 = st.columns(3)
                with c1:
                    report_date = st.date_input("วันที่รายงาน", value=date.today())
                    progress_value = st.number_input(
                        "ผลงานสะสม (%)", min_value=0.0, max_value=100.0,
                        value=float(task_map[chosen_task]["actual_progress"]), step=1.0,
                    )
                with c2:
                    quantity = st.number_input("ปริมาณงานที่ทำได้วันนี้", min_value=0.0, step=1.0)
                    unit = st.text_input("หน่วย", placeholder="เช่น ลบ.ม., ตร.ม., ม.")
                with c3:
                    note = st.text_area("รายละเอียด / ปัญหา / อุปสรรค", height=105)
                save_progress = st.form_submit_button("บันทึกรายงานความก้าวหน้า", type="primary")
                if save_progress:
                    execute(
                        """INSERT INTO progress_logs
                        (project_id, task_id, report_date, progress, quantity, unit, note)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            active_project_id, chosen_task, report_date.isoformat(),
                            progress_value, quantity, unit.strip(), note.strip(),
                        ),
                    )
                    execute(
                        "UPDATE tasks SET actual_progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (progress_value, chosen_task),
                    )
                    st.success("บันทึกความก้าวหน้าแล้ว")
                    st.rerun()

            st.subheader("ประวัติการรายงาน")
            logs = query_df(
                """SELECT l.report_date AS วันที่, t.wbs_code AS WBS,
                t.name AS กิจกรรม, l.progress AS ผลงานสะสม,
                l.quantity AS ปริมาณวันนี้, l.unit AS หน่วย, l.note AS หมายเหตุ
                FROM progress_logs l JOIN tasks t ON t.id = l.task_id
                WHERE l.project_id = ? ORDER BY l.report_date DESC, l.id DESC""",
                (active_project_id,),
            )
            if logs.empty:
                st.caption("ยังไม่มีรายงานความก้าวหน้า")
            else:
                st.dataframe(
                    logs.style.format({"ผลงานสะสม": "{:.1f}%", "ปริมาณวันนี้": "{:,.2f}"}),
                    use_container_width=True, hide_index=True,
                )


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------
elif page == "รายจ่าย":
    page_title("บันทึกรายจ่ายโครงการ", "ควบคุมต้นทุนจริงแยกตามหมวดวัสดุ ค่าแรง เครื่องจักร และผู้ขาย")
    if require_project(active_project_id):
        task_df = query_df(
            "SELECT id, wbs_code, name FROM tasks WHERE project_id = ? ORDER BY wbs_code",
            (active_project_id,),
        )
        task_map = {int(r["id"]): f"{r['wbs_code']} — {r['name']}" for r in task_df.to_dict("records")}
        with st.form("expense_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                expense_date = st.date_input("วันที่เกิดรายจ่าย", value=date.today())
                category = st.selectbox("หมวดค่าใช้จ่าย", [
                    "ค่าวัสดุ", "ค่าแรง", "ค่าเครื่องจักร", "ค่าขนส่ง",
                    "ค่าเช่า", "ค่าทดสอบวัสดุ", "ค่าใช้จ่ายหน้างาน", "อื่น ๆ",
                ])
                amount = st.number_input("จำนวนเงิน (บาท)", min_value=0.0, step=1000.0)
                payment_status = st.selectbox("สถานะการจ่าย", ["จ่ายแล้ว", "รอจ่าย", "วางบิลแล้ว"])
            with c2:
                vendor = st.text_input("ร้านค้า / ผู้ขาย / ผู้รับเหมาย่อย")
                description = st.text_input("รายละเอียดรายการ")
                reference_no = st.text_input("เลขที่ใบเสร็จ / ใบกำกับ / เอกสาร")
                selected_task = st.selectbox(
                    "ผูกกับกิจกรรม (ไม่บังคับ)",
                    options=[0] + list(task_map.keys()),
                    format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_map[tid],
                )
            save_expense = st.form_submit_button("บันทึกรายจ่าย", type="primary")
            if save_expense:
                if amount <= 0:
                    st.error("กรุณาระบุจำนวนเงินมากกว่า 0")
                else:
                    execute(
                        """INSERT INTO expenses
                        (project_id, task_id, expense_date, category, vendor, description, amount, payment_status, reference_no)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            active_project_id, selected_task or None, expense_date.isoformat(),
                            category, vendor.strip(), description.strip(), amount,
                            payment_status, reference_no.strip(),
                        ),
                    )
                    st.success("บันทึกรายจ่ายแล้ว")
                    st.rerun()

        st.subheader("รายการรายจ่าย")
        expenses = query_df(
            """SELECT e.expense_date AS วันที่, e.category AS หมวด, e.vendor AS ผู้ขาย,
            e.description AS รายละเอียด, e.amount AS จำนวนเงิน,
            e.payment_status AS สถานะจ่าย, e.reference_no AS เลขที่เอกสาร,
            t.wbs_code AS WBS
            FROM expenses e LEFT JOIN tasks t ON t.id = e.task_id
            WHERE e.project_id = ? ORDER BY e.expense_date DESC, e.id DESC""",
            (active_project_id,),
        )
        total = float(expenses["จำนวนเงิน"].sum()) if not expenses.empty else 0.0
        st.metric("รายจ่ายสะสม", money(total))
        if expenses.empty:
            st.caption("ยังไม่มีรายการรายจ่าย")
        else:
            st.dataframe(
                expenses.style.format({"จำนวนเงิน": "฿{:,.2f}"}),
                use_container_width=True, hide_index=True,
            )
            by_category = expenses.groupby("หมวด", as_index=False)["จำนวนเงิน"].sum()
            fig = px.pie(by_category, names="หมวด", values="จำนวนเงิน", hole=0.45, title="สัดส่วนต้นทุนตามหมวด")
            st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Reports and exports
# ---------------------------------------------------------------------------
elif page == "รายงานและส่งออก":
    page_title("รายงานและส่งออกข้อมูล", "ดาวน์โหลดข้อมูลโครงการ แผนงาน ความก้าวหน้า และรายจ่าย เพื่อนำไปวิเคราะห์ต่อใน Excel")
    if not projects:
        st.info("ยังไม่มีโครงการให้จัดทำรายงาน")
    else:
        report_projects = [active_project] if active_project else projects
        for project in report_projects:
            summary = project_summary(project)
            with st.expander(f"{project['code']} — {project['name']}", expanded=(active_project is not None)):
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("ผลงานจริง", pct(summary["actual"]))
                c2.metric("ผลงานตามแผน", pct(summary["planned"]))
                c3.metric("ต้นทุนจริง", money(summary["spent"]))
                c4.metric("งบประมาณ", money(summary["budget"]))

                tasks_report = query_df(
                    """SELECT wbs_code AS WBS, name AS กิจกรรม, category AS หมวดงาน,
                    weight AS น้ำหนัก, budget AS งบกิจกรรม, start_date AS วันเริ่ม,
                    end_date AS วันสิ้นสุด, responsible AS ผู้รับผิดชอบ,
                    actual_progress AS ผลงานจริง
                    FROM tasks WHERE project_id = ? ORDER BY wbs_code""",
                    (project["id"],),
                )
                expenses_report = query_df(
                    """SELECT expense_date AS วันที่, category AS หมวด, vendor AS ผู้ขาย,
                    description AS รายละเอียด, amount AS จำนวนเงิน,
                    payment_status AS สถานะจ่าย, reference_no AS เลขที่เอกสาร
                    FROM expenses WHERE project_id = ? ORDER BY expense_date""",
                    (project["id"],),
                )
                logs_report = query_df(
                    """SELECT l.report_date AS วันที่, t.wbs_code AS WBS,
                    t.name AS กิจกรรม, l.progress AS ผลงานสะสม,
                    l.quantity AS ปริมาณวันนี้, l.unit AS หน่วย, l.note AS หมายเหตุ
                    FROM progress_logs l JOIN tasks t ON t.id = l.task_id
                    WHERE l.project_id = ? ORDER BY l.report_date""",
                    (project["id"],),
                )
                st.download_button(
                    "ดาวน์โหลดแผนงาน CSV",
                    tasks_report.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"{project['code']}_work_plan.csv",
                    mime="text/csv",
                    key=f"tasks_{project['id']}",
                )
                st.download_button(
                    "ดาวน์โหลดรายจ่าย CSV",
                    expenses_report.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"{project['code']}_expenses.csv",
                    mime="text/csv",
                    key=f"expenses_{project['id']}",
                )
                st.download_button(
                    "ดาวน์โหลดความก้าวหน้า CSV",
                    logs_report.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"{project['code']}_progress.csv",
                    mime="text/csv",
                    key=f"logs_{project['id']}",
                )

st.divider()
st.caption(
    "หมายเหตุ: ระบบรุ่น MVP ใช้สำหรับติดตามและประมาณการภายใน ข้อมูลตัวอย่างไม่ใช่ข้อมูลจริง "
    "ควรตรวจสอบสูตร น้ำหนักงาน และยอดต้นทุนกับ BOQ/สัญญาของโครงการก่อนใช้ตัดสินใจ"
)
