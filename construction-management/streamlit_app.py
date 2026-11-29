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

        CREATE TABLE IF NOT EXISTS boq_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER,
            item_code TEXT NOT NULL,
            description TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT '',
            quantity REAL NOT NULL DEFAULT 0,
            estimated_unit_price REAL NOT NULL DEFAULT 0,
            contract_unit_price REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_id, item_code),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER,
            boq_item_id INTEGER,
            expense_date TEXT NOT NULL,
            due_date TEXT,
            payment_date TEXT,
            category TEXT NOT NULL,
            vendor TEXT DEFAULT '',
            description TEXT DEFAULT '',
            amount REAL NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'รอจ่าย',
            reference_no TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL,
            FOREIGN KEY(boq_item_id) REFERENCES boq_items(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS material_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            boq_item_id INTEGER,
            item_code TEXT NOT NULL,
            name TEXT NOT NULL,
            unit TEXT NOT NULL,
            minimum_stock REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_id, item_code),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(boq_item_id) REFERENCES boq_items(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS material_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            material_id INTEGER NOT NULL,
            task_id INTEGER,
            movement_date TEXT NOT NULL,
            movement_type TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit_price REAL NOT NULL DEFAULT 0,
            supplier TEXT DEFAULT '',
            reference_no TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(material_id) REFERENCES material_items(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS labor_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER,
            work_date TEXT NOT NULL,
            crew_name TEXT NOT NULL,
            worker_count REAL NOT NULL,
            hours_per_worker REAL NOT NULL,
            wage_per_hour REAL NOT NULL,
            total_cost REAL NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'รอจ่าย',
            note TEXT DEFAULT '',
            expense_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL,
            FOREIGN KEY(expense_id) REFERENCES expenses(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS equipment_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            task_id INTEGER,
            work_date TEXT NOT NULL,
            equipment_name TEXT NOT NULL,
            machine_count REAL NOT NULL,
            hours REAL NOT NULL,
            rate_per_hour REAL NOT NULL,
            total_cost REAL NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'รอจ่าย',
            note TEXT DEFAULT '',
            expense_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL,
            FOREIGN KEY(expense_id) REFERENCES expenses(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS cash_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            invoice_no TEXT DEFAULT '',
            description TEXT NOT NULL,
            invoice_date TEXT NOT NULL,
            due_date TEXT,
            received_date TEXT,
            amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'วางบิลแล้ว',
            reference_no TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        """
    )
    # Lightweight schema migration for databases created by earlier MVP versions.
    existing_columns = {row["name"] for row in db.execute("PRAGMA table_info(expenses)").fetchall()}
    for column_name, column_sql in [
        ("boq_item_id", "INTEGER REFERENCES boq_items(id) ON DELETE SET NULL"),
        ("due_date", "TEXT"),
        ("payment_date", "TEXT"),
    ]:
        if column_name not in existing_columns:
            db.execute(f"ALTER TABLE expenses ADD COLUMN {column_name} {column_sql}")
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
pages = ["ภาพรวม", "โครงการ", "แผนงาน", "รายงานความก้าวหน้า", "รายจ่าย", "BOQ & Cost Control", "Material Management", "Labor & Equipment", "Cash Flow", "Project Performance", "รายงานและส่งออก"]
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
            boq_for_expense = query_df(
                "SELECT id, item_code, description FROM boq_items WHERE project_id = ? ORDER BY item_code",
                (active_project_id,),
            )
            boq_expense_map = {
                int(row["id"]): f"{row['item_code']} — {row['description']}"
                for row in boq_for_expense.to_dict("records")
            }
            with c1:
                expense_date = st.date_input("วันที่เกิดรายจ่าย", value=date.today())
                due_date = st.date_input("วันครบกำหนดจ่าย", value=date.today() + timedelta(days=30))
                category = st.selectbox("หมวดค่าใช้จ่าย", [
                    "ค่าวัสดุ", "ค่าแรง", "ค่าเครื่องจักร", "ค่าขนส่ง",
                    "ค่าเช่า", "ค่าทดสอบวัสดุ", "ค่าใช้จ่ายหน้างาน", "อื่น ๆ",
                ])
                amount = st.number_input("จำนวนเงิน (บาท)", min_value=0.0, step=1000.0)
                payment_status = st.selectbox("สถานะการจ่าย", ["รอจ่าย", "วางบิลแล้ว", "จ่ายแล้ว"])
            with c2:
                vendor = st.text_input("ร้านค้า / ผู้ขาย / ผู้รับเหมาย่อย")
                description = st.text_input("รายละเอียดรายการ")
                reference_no = st.text_input("เลขที่ใบเสร็จ / ใบกำกับ / เอกสาร")
                selected_task = st.selectbox(
                    "ผูกกับกิจกรรม (ไม่บังคับ)",
                    options=[0] + list(task_map.keys()),
                    format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_map[tid],
                )
                selected_boq = st.selectbox(
                    "ผูกกับรายการ BOQ (ไม่บังคับ)",
                    options=[0] + list(boq_expense_map.keys()),
                    format_func=lambda bid: "ไม่ระบุ" if bid == 0 else boq_expense_map[bid],
                )
            save_expense = st.form_submit_button("บันทึกรายจ่าย", type="primary")
            if save_expense:
                if amount <= 0:
                    st.error("กรุณาระบุจำนวนเงินมากกว่า 0")
                else:
                    payment_date = expense_date.isoformat() if payment_status == "จ่ายแล้ว" else None
                    execute(
                        """INSERT INTO expenses
                        (project_id, task_id, boq_item_id, expense_date, due_date, payment_date,
                         category, vendor, description, amount, payment_status, reference_no)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            active_project_id, selected_task or None, selected_boq or None,
                            expense_date.isoformat(), due_date.isoformat(), payment_date,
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


# ---------------------------------------------------------------------------
# BOQ and cost control
# ---------------------------------------------------------------------------
elif page == "BOQ & Cost Control":
    page_title("BOQ & Cost Control", "เปรียบเทียบต้นทุนประมาณการ ราคาตามสัญญา และต้นทุนจริงรายรายการ")
    if require_project(active_project_id):
        task_rows = query_df(
            "SELECT id, wbs_code, name FROM tasks WHERE project_id = ? ORDER BY wbs_code",
            (active_project_id,),
        )
        task_options = {int(r["id"]): f"{r['wbs_code']} — {r['name']}" for r in task_rows.to_dict("records")}
        with st.expander("＋ เพิ่มรายการ BOQ", expanded=False):
            with st.form("boq_item_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    item_code = st.text_input("รหัสรายการ *", placeholder="เช่น 1.1")
                    item_description = st.text_input("รายละเอียดงาน *")
                    item_unit = st.text_input("หน่วย", placeholder="ลบ.ม., ตร.ม., ม., กก.")
                    item_qty = st.number_input("ปริมาณตาม BOQ", min_value=0.0, step=1.0)
                with c2:
                    estimate_rate = st.number_input("ต้นทุนประมาณการต่อหน่วย (บาท)", min_value=0.0, step=10.0)
                    contract_rate = st.number_input("ราคาตามสัญญาต่อหน่วย (บาท)", min_value=0.0, step=10.0)
                    boq_task = st.selectbox(
                        "ผูกกับกิจกรรม WBS",
                        options=[0] + list(task_options.keys()),
                        format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_options[tid],
                    )
                save_boq = st.form_submit_button("บันทึกรายการ BOQ", type="primary")
                if save_boq:
                    if not item_code.strip() or not item_description.strip():
                        st.error("กรุณาระบุรหัสและรายละเอียด BOQ")
                    elif item_qty <= 0:
                        st.error("ปริมาณ BOQ ต้องมากกว่า 0")
                    else:
                        try:
                            execute(
                                """INSERT INTO boq_items
                                (project_id, task_id, item_code, description, unit, quantity,
                                 estimated_unit_price, contract_unit_price)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                (
                                    active_project_id, boq_task or None, item_code.strip(),
                                    item_description.strip(), item_unit.strip(), item_qty,
                                    estimate_rate, contract_rate,
                                ),
                            )
                            st.success("เพิ่มรายการ BOQ แล้ว")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("รหัสรายการนี้มีอยู่แล้วในโครงการ")

        boq_table = query_df(
            """SELECT b.id, b.item_code AS รหัส, b.description AS รายการ, b.unit AS หน่วย,
            b.quantity AS ปริมาณ, b.estimated_unit_price AS ต้นทุนประมาณการต่อหน่วย,
            b.contract_unit_price AS ราคาสัญญาต่อหน่วย,
            b.quantity * b.estimated_unit_price AS ต้นทุนประมาณการ,
            b.quantity * b.contract_unit_price AS มูลค่าตามสัญญา,
            COALESCE(SUM(e.amount), 0) AS ต้นทุนจริง
            FROM boq_items b LEFT JOIN expenses e ON e.boq_item_id = b.id
            WHERE b.project_id = ?
            GROUP BY b.id ORDER BY b.item_code""",
            (active_project_id,),
        )
        if boq_table.empty:
            st.info("ยังไม่มี BOQ เพิ่มรายการเพื่อเริ่มควบคุมต้นทุน")
        else:
            estimate_total = float(boq_table["ต้นทุนประมาณการ"].sum())
            contract_total = float(boq_table["มูลค่าตามสัญญ"].sum())
            actual_total = float(boq_table["ต้นทุนจริง"].sum())
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("ต้นทุนประมาณการ", money(estimate_total))
            c2.metric("มูลค่าตาม BOQ สัญญา", money(contract_total))
            c3.metric("ต้นทุนจริงที่ผูก BOQ", money(actual_total))
            c4.metric("ต้นทุนจริงเทียบประมาณการ", money(actual_total - estimate_total), f"{((actual_total / estimate_total - 1) * 100):+.1f}%" if estimate_total else "ยังไม่มีฐานประมาณการ")
            display_boq = boq_table.drop(columns=["id"]).copy()
            st.dataframe(
                display_boq.style.format({
                    "ปริมาณ": "{:,.2f}",
                    "ต้นทุนประมาณการต่อหน่วย": "฿{:,.2f}",
                    "ราคาสัญญาต่อหน่วย": "฿{:,.2f}",
                    "ต้นทุนประมาณการ": "฿{:,.2f}",
                    "มูลค่าตามสัญญา": "฿{:,.2f}",
                    "ต้นทุนจริง": "฿{:,.2f}",
                }),
                use_container_width=True, hide_index=True,
            )
            unlinked_actual = query_df(
                "SELECT COALESCE(SUM(amount),0) AS total FROM expenses WHERE project_id = ? AND boq_item_id IS NULL",
                (active_project_id,),
            ).iloc[0]["total"]
            st.caption(f"มีต้นทุนที่ยังไม่ได้ผูก BOQ อีก {money(unlinked_actual)} ซึ่งไม่รวมในต้นทุนจริงรายรายการด้านบน")


# ---------------------------------------------------------------------------
# Material management
# ---------------------------------------------------------------------------
elif page == "Material Management":
    page_title("Material Management", "ทะเบียนวัสดุ ควบคุมรับเข้า–เบิกใช้ และแจ้งเตือนวัสดุต่ำกว่าระดับขั้นต่ำ")
    if require_project(active_project_id):
        boq_rows = query_df(
            "SELECT id, item_code, description FROM boq_items WHERE project_id = ? ORDER BY item_code",
            (active_project_id,),
        )
        boq_options = {int(r["id"]): f"{r['item_code']} — {r['description']}" for r in boq_rows.to_dict("records")}
        with st.expander("＋ เพิ่มวัสดุเข้าทะเบียน", expanded=False):
            with st.form("material_item_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    material_code = st.text_input("รหัสวัสดุ *")
                    material_name = st.text_input("ชื่อวัสดุ *", placeholder="เช่น ปูนซีเมนต์ปอร์ตแลนด์")
                    material_unit = st.text_input("หน่วยนับ", placeholder="ถุง, กก., ลบ.ม., เส้น")
                with c2:
                    min_stock = st.number_input("ปริมาณคงเหลือขั้นต่ำ", min_value=0.0, step=1.0)
                    linked_boq = st.selectbox(
                        "ผูกกับ BOQ (ไม่บังคับ)",
                        options=[0] + list(boq_options.keys()),
                        format_func=lambda bid: "ไม่ระบุ" if bid == 0 else boq_options[bid],
                    )
                save_material = st.form_submit_button("บันทึกทะเบียนวัสดุ", type="primary")
                if save_material:
                    if not material_code.strip() or not material_name.strip() or not material_unit.strip():
                        st.error("กรุณากรอกรหัส ชื่อ และหน่วยวัสดุ")
                    else:
                        try:
                            execute(
                                """INSERT INTO material_items
                                (project_id, boq_item_id, item_code, name, unit, minimum_stock)
                                VALUES (?, ?, ?, ?, ?, ?)""",
                                (active_project_id, linked_boq or None, material_code.strip(),
                                 material_name.strip(), material_unit.strip(), min_stock),
                            )
                            st.success("เพิ่มวัสดุแล้ว")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("รหัสวัสดุนี้มีอยู่แล้วในโครงการ")

        material_rows = query_df(
            """SELECT m.id, m.item_code AS รหัส, m.name AS วัสดุ, m.unit AS หน่วย,
            m.minimum_stock AS ขั้นต่ำ,
            COALESCE(SUM(CASE
                WHEN mv.movement_type IN ('รับเข้า','ปรับเพิ่ม') THEN mv.quantity
                WHEN mv.movement_type IN ('เบิกใช้','ปรับลด') THEN -mv.quantity
                ELSE 0 END), 0) AS คงเหลือ,
            m.boq_item_id
            FROM material_items m LEFT JOIN material_movements mv ON mv.material_id = m.id
            WHERE m.project_id = ? GROUP BY m.id ORDER BY m.name""",
            (active_project_id,),
        )
        if not material_rows.empty:
            stock_total = float(material_rows["คงเหลือ"].sum())
            low_stock_count = int((material_rows["คงเหลือ"] < material_rows["ขั้นต่ำ"]).sum())
            c1, c2 = st.columns(2)
            c1.metric("จำนวนรายการวัสดุ", f"{len(material_rows)} รายการ")
            c2.metric("รายการต่ำกว่าขั้นต่ำ", f"{low_stock_count} รายการ")
            stock_display = material_rows.drop(columns=["id", "boq_item_id"]).copy()
            st.dataframe(stock_display.style.format({
                "ขั้นต่ำ": "{:,.2f}", "คงเหลือ": "{:,.2f}",
            }), use_container_width=True, hide_index=True)
            low = material_rows[material_rows["คงเหลือ"] < material_rows["ขั้นต่ำ"]]
            if not low.empty:
                st.warning("มีวัสดุต่ำกว่าระดับขั้นต่ำ: " + ", ".join(low["วัสดุ"].astype(str).tolist()))

        material_options = {
            int(r["id"]): f"{r['item_code']} — {r['name']} ({r['unit']})"
            for r in query_df(
                "SELECT id, item_code, name, unit FROM material_items WHERE project_id = ? ORDER BY name",
                (active_project_id,),
            ).to_dict("records")
        }
        task_rows = query_df(
            "SELECT id, wbs_code, name FROM tasks WHERE project_id = ? ORDER BY wbs_code",
            (active_project_id,),
        )
        task_options = {int(r["id"]): f"{r['wbs_code']} — {r['name']}" for r in task_rows.to_dict("records")}
        if material_options:
            with st.expander("＋ บันทึกรับเข้า / เบิกใช้ / ปรับปรุงสต็อก", expanded=False):
                with st.form("material_movement_form", clear_on_submit=True):
                    material_id = st.selectbox(
                        "วัสดุ", options=list(material_options.keys()),
                        format_func=lambda mid: material_options[mid],
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        movement_type = st.selectbox("ประเภทรายการ", ["รับเข้า", "เบิกใช้", "ปรับเพิ่ม", "ปรับลด"])
                        movement_date = st.date_input("วันที่", value=date.today())
                        movement_qty = st.number_input("ปริมาณ", min_value=0.001, step=1.0)
                        movement_price = st.number_input("ราคาต่อหน่วย (บาท)", min_value=0.0, step=1.0)
                    with c2:
                        movement_task = st.selectbox(
                            "ผูกกับกิจกรรม WBS",
                            options=[0] + list(task_options.keys()),
                            format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_options[tid],
                        )
                        supplier = st.text_input("ผู้ขาย / แหล่งที่มา")
                        movement_ref = st.text_input("เลขที่เอกสาร")
                        movement_note = st.text_input("หมายเหตุ")
                        create_material_expense = st.checkbox(
                            "บันทึกเป็นต้นทุนวัสดุด้วย (ใช้เมื่อเป็นการซื้อวัสดุครั้งนี้)",
                            value=True,
                        )
                    save_movement = st.form_submit_button("บันทึกความเคลื่อนไหว", type="primary")
                    if save_movement:
                        current_stock_df = query_df(
                            """SELECT COALESCE(SUM(CASE
                                WHEN movement_type IN ('รับเข้า','ปรับเพิ่ม') THEN quantity
                                WHEN movement_type IN ('เบิกใช้','ปรับลด') THEN -quantity
                                ELSE 0 END),0) AS stock
                            FROM material_movements WHERE material_id = ?""",
                            (material_id,),
                        )
                        current_stock = float(current_stock_df.iloc[0]["stock"])
                        if movement_type in ("เบิกใช้", "ปรับลด") and movement_qty > current_stock:
                            st.error(f"สต็อกไม่พอ: คงเหลือ {current_stock:,.2f}")
                        else:
                            db = get_connection()
                            db.execute(
                                """INSERT INTO material_movements
                                (project_id, material_id, task_id, movement_date, movement_type,
                                 quantity, unit_price, supplier, reference_no, note)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                (
                                    active_project_id, material_id, movement_task or None,
                                    movement_date.isoformat(), movement_type, movement_qty,
                                    movement_price, supplier.strip(), movement_ref.strip(), movement_note.strip(),
                                ),
                            )
                            if movement_type == "รับเข้า" and create_material_expense and movement_price > 0:
                                material = db.execute(
                                    "SELECT name, boq_item_id FROM material_items WHERE id = ?",
                                    (material_id,),
                                ).fetchone()
                                db.execute(
                                    """INSERT INTO expenses
                                    (project_id, task_id, boq_item_id, expense_date, due_date, category,
                                     vendor, description, amount, payment_status, reference_no)
                                    VALUES (?, ?, ?, ?, ?, 'ค่าวัสดุ', ?, ?, ?, 'รอจ่าย', ?)""",
                                    (
                                        active_project_id, movement_task or None,
                                        material["boq_item_id"], movement_date.isoformat(),
                                        (movement_date + timedelta(days=30)).isoformat(),
                                        supplier.strip(), material["name"], movement_qty * movement_price,
                                        movement_ref.strip(),
                                    ),
                                )
                            db.commit()
                            st.success("บันทึกความเคลื่อนไหววัสดุแล้ว")
                            st.rerun()

        movements = query_df(
            """SELECT mv.movement_date AS วันที่, m.item_code AS รหัส,
            m.name AS วัสดุ, mv.movement_type AS ประเภท, mv.quantity AS ปริมาณ,
            m.unit AS หน่วย, mv.unit_price AS ราคาต่อหน่วย, mv.supplier AS ผู้ขาย,
            mv.reference_no AS เอกสาร, mv.note AS หมายเหตุ
            FROM material_movements mv JOIN material_items m ON m.id = mv.material_id
            WHERE mv.project_id = ? ORDER BY mv.movement_date DESC, mv.id DESC""",
            (active_project_id,),
        )
        st.subheader("ประวัติความเคลื่อนไหว")
        if movements.empty:
            st.caption("ยังไม่มีรายการรับเข้า–เบิกใช้")
        else:
            st.dataframe(movements.style.format({
                "ปริมาณ": "{:,.2f}", "ราคาต่อหน่วย": "฿{:,.2f}",
            }), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Labor and equipment
# ---------------------------------------------------------------------------
elif page == "Labor & Equipment":
    page_title("Labor & Equipment", "บันทึกกำลังคน ชั่วโมงทำงาน เครื่องจักร และให้ระบบบันทึกต้นทุนเข้ารายจ่ายอัตโนมัติ")
    if require_project(active_project_id):
        task_rows = query_df(
            "SELECT id, wbs_code, name FROM tasks WHERE project_id = ? ORDER BY wbs_code",
            (active_project_id,),
        )
        task_options = {int(r["id"]): f"{r['wbs_code']} — {r['name']}" for r in task_rows.to_dict("records")}
        labor_boq_rows = query_df(
            "SELECT id, item_code, description FROM boq_items WHERE project_id = ? ORDER BY item_code",
            (active_project_id,),
        )
        labor_boq_options = {
            int(r["id"]): f"{r['item_code']} — {r['description']}"
            for r in labor_boq_rows.to_dict("records")
        }
        labor_tab, equipment_tab = st.tabs(["แรงงาน", "เครื่องจักร"])

        with labor_tab:
            with st.form("labor_log_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    work_date = st.date_input("วันที่ทำงาน", value=date.today(), key="labor_date")
                    crew_name = st.text_input("ชื่อทีม / ผู้รับเหมาย่อย *")
                    worker_count = st.number_input("จำนวนคน", min_value=0.0, step=1.0)
                    hours_per_worker = st.number_input("ชั่วโมงต่อคน", min_value=0.0, step=0.5)
                with c2:
                    wage_per_hour = st.number_input("ค่าแรงต่อคนต่อชั่วโมง (บาท)", min_value=0.0, step=10.0)
                    labor_task = st.selectbox(
                        "กิจกรรม WBS", options=[0] + list(task_options.keys()),
                        format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_options[tid],
                    )
                    labor_boq = st.selectbox(
                        "ผูกกับรายการ BOQ", options=[0] + list(labor_boq_options.keys()),
                        format_func=lambda bid: "ไม่ระบุ" if bid == 0 else labor_boq_options[bid],
                        key="labor_boq",
                    )
                    labor_status = st.selectbox("สถานะจ่ายค่าแรง", ["รอจ่าย", "จ่ายแล้ว"], key="labor_status")
                    labor_note = st.text_input("หมายเหตุ")
                labor_cost = worker_count * hours_per_worker * wage_per_hour
                st.caption(f"ต้นทุนแรงงานที่จะบันทึก: {money(labor_cost)}")
                save_labor = st.form_submit_button("บันทึกแรงงานและต้นทุน", type="primary")
                if save_labor:
                    if not crew_name.strip() or worker_count <= 0 or hours_per_worker <= 0 or wage_per_hour <= 0:
                        st.error("กรุณาระบุทีม จำนวนคน ชั่วโมง และอัตราค่าแรงให้ครบ")
                    else:
                        payment_date = work_date.isoformat() if labor_status == "จ่ายแล้ว" else None
                        db = get_connection()
                        exp_cur = db.execute(
                            """INSERT INTO expenses
                            (project_id, task_id, boq_item_id, expense_date, due_date, payment_date, category,
                             vendor, description, amount, payment_status)
                            VALUES (?, ?, ?, ?, ?, ?, 'ค่าแรง', ?, ?, ?, ?)""",
                            (
                                active_project_id, labor_task or None, labor_boq or None, work_date.isoformat(),
                                (work_date + timedelta(days=7)).isoformat(), payment_date,
                                crew_name.strip(), "ค่าแรงทีม " + crew_name.strip(),
                                labor_cost, labor_status,
                            ),
                        )
                        db.execute(
                            """INSERT INTO labor_logs
                            (project_id, task_id, work_date, crew_name, worker_count, hours_per_worker,
                             wage_per_hour, total_cost, payment_status, note, expense_id)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                active_project_id, labor_task or None, work_date.isoformat(),
                                crew_name.strip(), worker_count, hours_per_worker, wage_per_hour,
                                labor_cost, labor_status, labor_note.strip(), exp_cur.lastrowid,
                            ),
                        )
                        db.commit()
                        st.success("บันทึกแรงงานและต้นทุนแล้ว")
                        st.rerun()

            labor_data = query_df(
                """SELECT work_date AS วันที่, crew_name AS ทีม, worker_count AS จำนวนคน,
                hours_per_worker AS ชั่วโมงต่อคน, wage_per_hour AS ค่าแรงต่อชั่วโมง,
                total_cost AS ต้นทุน, payment_status AS สถานะจ่าย, note AS หมายเหตุ
                FROM labor_logs WHERE project_id = ? ORDER BY work_date DESC, id DESC""",
                (active_project_id,),
            )
            st.dataframe(labor_data.style.format({
                "จำนวนคน": "{:,.1f}", "ชั่วโมงต่อคน": "{:,.1f}",
                "ค่าแรงต่อชั่วโมง": "฿{:,.2f}", "ต้นทุน": "฿{:,.2f}",
            }), use_container_width=True, hide_index=True)

        with equipment_tab:
            with st.form("equipment_log_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    equipment_date = st.date_input("วันที่ใช้งาน", value=date.today(), key="equipment_date")
                    equipment_name = st.text_input("ชื่อเครื่องจักร / ทะเบียน")
                    machine_count = st.number_input("จำนวนเครื่อง", min_value=0.0, step=1.0)
                    equipment_hours = st.number_input("ชั่วโมงใช้งานต่อเครื่อง", min_value=0.0, step=1.0)
                with c2:
                    rate_per_hour = st.number_input("ค่าเช่าต่อชั่วโมงต่อเครื่อง (บาท)", min_value=0.0, step=100.0)
                    equipment_task = st.selectbox(
                        "กิจกรรม WBS", options=[0] + list(task_options.keys()),
                        format_func=lambda tid: "ไม่ระบุ" if tid == 0 else task_options[tid],
                    )
                    equipment_boq = st.selectbox(
                        "ผูกกับรายการ BOQ", options=[0] + list(labor_boq_options.keys()),
                        format_func=lambda bid: "ไม่ระบุ" if bid == 0 else labor_boq_options[bid],
                        key="equipment_boq",
                    )
                    equipment_status = st.selectbox("สถานะจ่ายค่าเครื่องจักร", ["รอจ่าย", "จ่ายแล้ว"])
                    equipment_note = st.text_input("หมายเหตุ", key="equipment_note")
                equipment_cost = machine_count * equipment_hours * rate_per_hour
                st.caption(f"ต้นทุนเครื่องจักรที่จะบันทึก: {money(equipment_cost)}")
                save_equipment = st.form_submit_button("บันทึกเครื่องจักรและต้นทุน", type="primary")
                if save_equipment:
                    if not equipment_name.strip() or machine_count <= 0 or equipment_hours <= 0 or rate_per_hour <= 0:
                        st.error("กรุณาระบุเครื่องจักร จำนวนเครื่อง ชั่วโมง และอัตราค่าใช้จ่ายให้ครบ")
                    else:
                        payment_date = equipment_date.isoformat() if equipment_status == "จ่ายแล้ว" else None
                        db = get_connection()
                        exp_cur = db.execute(
                            """INSERT INTO expenses
                            (project_id, task_id, boq_item_id, expense_date, due_date, payment_date, category,
                             vendor, description, amount, payment_status)
                            VALUES (?, ?, ?, ?, ?, ?, 'ค่าเครื่องจักร', ?, ?, ?, ?)""",
                            (
                                active_project_id, equipment_task or None, equipment_boq or None, equipment_date.isoformat(),
                                (equipment_date + timedelta(days=15)).isoformat(), payment_date,
                                equipment_name.strip(), "ค่าใช้เครื่องจักร " + equipment_name.strip(),
                                equipment_cost, equipment_status,
                            ),
                        )
                        db.execute(
                            """INSERT INTO equipment_logs
                            (project_id, task_id, work_date, equipment_name, machine_count, hours,
                             rate_per_hour, total_cost, payment_status, note, expense_id)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                active_project_id, equipment_task or None, equipment_date.isoformat(),
                                equipment_name.strip(), machine_count, equipment_hours, rate_per_hour,
                                equipment_cost, equipment_status, equipment_note.strip(), exp_cur.lastrowid,
                            ),
                        )
                        db.commit()
                        st.success("บันทึกเครื่องจักรและต้นทุนแล้ว")
                        st.rerun()

            equipment_data = query_df(
                """SELECT work_date AS วันที่, equipment_name AS เครื่องจักร,
                machine_count AS จำนวนเครื่อง, hours AS ชั่วโมงต่อเครื่อง,
                rate_per_hour AS อัตราต่อชั่วโมง, total_cost AS ต้นทุน,
                payment_status AS สถานะจ่าย, note AS หมายเหตุ
                FROM equipment_logs WHERE project_id = ? ORDER BY work_date DESC, id DESC""",
                (active_project_id,),
            )
            st.dataframe(equipment_data.style.format({
                "จำนวนเครื่อง": "{:,.1f}", "ชั่วโมงต่อเครื่อง": "{:,.1f}",
                "อัตราต่อชั่วโมง": "฿{:,.2f}", "ต้นทุน": "฿{:,.2f}",
            }), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Cash flow
# ---------------------------------------------------------------------------
elif page == "Cash Flow":
    page_title("Cash Flow", "ติดตามเงินรับจากงวดงาน เจ้าหนี้ รายจ่ายที่จ่ายแล้ว และภาระจ่ายในอนาคต")
    if require_project(active_project_id):
        st.subheader("เงินรับ / ลูกหนี้")
        with st.expander("＋ เพิ่มรายการวางบิล / เงินรับ", expanded=False):
            with st.form("cash_receipt_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    invoice_no = st.text_input("เลขที่ใบแจ้งหนี้ / งวดงาน")
                    receipt_description = st.text_input("รายละเอียดงวดงาน *")
                    invoice_date = st.date_input("วันที่วางบิล", value=date.today())
                    due_date_receipt = st.date_input("กำหนดรับเงิน", value=date.today() + timedelta(days=30))
                with c2:
                    receipt_amount = st.number_input("จำนวนเงินรับ (บาท)", min_value=0.0, step=10000.0)
                    receipt_status = st.selectbox("สถานะ", ["รอวางบิล", "วางบิลแล้ว", "รับเงินแล้ว"])
                    received_date = st.date_input("วันที่รับเงินจริง", value=date.today())
                    receipt_ref = st.text_input("เลขที่เอกสารรับเงิน")
                save_receipt = st.form_submit_button("บันทึกรายการเงินรับ", type="primary")
                if save_receipt:
                    if not receipt_description.strip() or receipt_amount <= 0:
                        st.error("กรุณาระบุรายละเอียดและจำนวนเงิน")
                    elif receipt_status == "รับเงินแล้ว" and received_date < invoice_date:
                        st.error("วันที่รับเงินต้องไม่ก่อนวันที่วางบิล")
                    else:
                        actual_received = received_date.isoformat() if receipt_status == "รับเงินแล้ว" else None
                        execute(
                            """INSERT INTO cash_receipts
                            (project_id, invoice_no, description, invoice_date, due_date,
                             received_date, amount, status, reference_no)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (
                                active_project_id, invoice_no.strip(), receipt_description.strip(),
                                invoice_date.isoformat(), due_date_receipt.isoformat(),
                                actual_received, receipt_amount, receipt_status, receipt_ref.strip(),
                            ),
                        )
                        st.success("บันทึกเงินรับแล้ว")
                        st.rerun()

        receipts = query_df(
            """SELECT id, invoice_no AS เลขที่, description AS รายการ, invoice_date AS วันวางบิล,
            due_date AS กำหนดรับ, received_date AS วันที่รับ, amount AS จำนวนเงิน,
            status AS สถานะ, reference_no AS เอกสารรับ
            FROM cash_receipts WHERE project_id = ? ORDER BY due_date, id""",
            (active_project_id,),
        )
        received_total = float(receipts.loc[receipts["สถานะ"] == "รับเงินแล้ว", "จำนวนเงิน"].sum()) if not receipts.empty else 0
        receivable_total = float(receipts.loc[receipts["สถานะ"] != "รับเงินแล้ว", "จำนวนเงิน"].sum()) if not receipts.empty else 0
        r1, r2 = st.columns(2)
        r1.metric("รับเงินจริงสะสม", money(received_total))
        r2.metric("ลูกหนี้ / เงินรอรับ", money(receivable_total))
        st.dataframe(receipts.drop(columns=["id"]) if not receipts.empty else receipts, use_container_width=True, hide_index=True)
        if not receipts.empty:
            receipt_map = {
                int(row["id"]): f"{row['เลขที่']} | {row['รายการ']} | {money(row['จำนวนเงิน'])}"
                for row in receipts.to_dict("records")
            }
            with st.expander("ปรับปรุงสถานะเงินรับ / บันทึกวันที่รับเงินจริง"):
                with st.form("receipt_status_update_form"):
                    receipt_id = st.selectbox("รายการรับเงิน", list(receipt_map.keys()), format_func=lambda rid: receipt_map[rid])
                    receipt_status_new = st.selectbox("สถานะใหม่", ["รอวางบิล", "วางบิลแล้ว", "รับเงินแล้ว"])
                    receipt_date_new = st.date_input("วันที่รับเงินจริง", value=date.today())
                    update_receipt = st.form_submit_button("ปรับปรุงสถานะเงินรับ")
                    if update_receipt:
                        actual_received_new = receipt_date_new.isoformat() if receipt_status_new == "รับเงินแล้ว" else None
                        execute(
                            "UPDATE cash_receipts SET status = ?, received_date = ? WHERE id = ? AND project_id = ?",
                            (receipt_status_new, actual_received_new, receipt_id, active_project_id),
                        )
                        st.success("ปรับปรุงสถานะเงินรับแล้ว")
                        st.rerun()

        st.divider()
        st.subheader("เงินจ่าย / เจ้าหนี้")
        expenses_cash = query_df(
            """SELECT id, expense_date AS วันที่เกิด, due_date AS กำหนดจ่าย,
            category AS หมวด, vendor AS ผู้ขาย, description AS รายการ,
            amount AS จำนวนเงิน, payment_status AS สถานะ, payment_date AS วันที่จ่าย
            FROM expenses WHERE project_id = ? ORDER BY COALESCE(due_date, expense_date), id""",
            (active_project_id,),
        )
        paid_total = float(expenses_cash.loc[expenses_cash["สถานะ"] == "จ่ายแล้ว", "จำนวนเงิน"].sum()) if not expenses_cash.empty else 0
        payable_total = float(expenses_cash.loc[expenses_cash["สถานะ"] != "จ่ายแล้ว", "จำนวนเงิน"].sum()) if not expenses_cash.empty else 0
        p1, p2 = st.columns(2)
        p1.metric("จ่ายเงินจริงสะสม", money(paid_total))
        p2.metric("เจ้าหนี้ / รอจ่าย", money(payable_total))
        if not expenses_cash.empty:
            expense_map = {
                int(row["id"]): f"{row['วันที่เกิด']} | {row['ผู้ขาย']} | {money(row['จำนวนเงิน'])}"
                for row in expenses_cash.to_dict("records")
            }
            with st.expander("ปรับสถานะการจ่ายรายจ่าย"):
                with st.form("expense_payment_update_form"):
                    expense_id = st.selectbox("รายการรายจ่าย", list(expense_map.keys()), format_func=lambda eid: expense_map[eid])
                    expense_status_new = st.selectbox("สถานะใหม่", ["รอจ่าย", "วางบิลแล้ว", "จ่ายแล้ว"])
                    paid_date_new = st.date_input("วันที่จ่าย", value=date.today())
                    update_payment = st.form_submit_button("ปรับปรุงสถานะ")
                    if update_payment:
                        payment_date_new = paid_date_new.isoformat() if expense_status_new == "จ่ายแล้ว" else None
                        execute(
                            "UPDATE expenses SET payment_status = ?, payment_date = ? WHERE id = ? AND project_id = ?",
                            (expense_status_new, payment_date_new, expense_id, active_project_id),
                        )
                        st.success("ปรับปรุงสถานะการจ่ายแล้ว")
                        st.rerun()

        if not receipts.empty or not expenses_cash.empty:
            cash_rows = []
            if not receipts.empty:
                for row in receipts.to_dict("records"):
                    if row["สถานะ"] == "รับเงินแล้ว" and row["วันที่รับ"]:
                        cash_rows.append({"เดือน": str(row["วันที่รับ"])[:7], "ประเภทรายการ": "เงินรับ", "จำนวนเงิน": row["จำนวนเงิน"]})
            if not expenses_cash.empty:
                for row in expenses_cash.to_dict("records"):
                    if row["สถานะ"] == "จ่ายแล้ว" and row["วันที่จ่าย"]:
                        cash_rows.append({"เดือน": str(row["วันที่จ่าย"])[:7], "ประเภทรายการ": "เงินจ่าย", "จำนวนเงิน": -float(row["จำนวนเงิน"])})
            if cash_rows:
                cash_df = pd.DataFrame(cash_rows)
                month_df = cash_df.groupby(["เดือน", "ประเภทรายการ"], as_index=False)["จำนวนเงิน"].sum()
                fig = px.bar(month_df, x="เดือน", y="จำนวนเงิน", color="ประเภทรายการ", barmode="relative", title="กระแสเงินสดจริงรายเดือน")
                st.plotly_chart(fig, use_container_width=True)
                st.metric("กระแสเงินสดสุทธิสะสม", money(sum(row["จำนวนเงิน"] for row in cash_rows)))
            st.caption("กราฟแสดงกระแสเงินสดที่รับ/จ่ายจริงตามวันที่บันทึก ไม่ใช่ยอดคงเหลือบัญชีธนาคาร")


# ---------------------------------------------------------------------------
# Project performance, earned value and risk
# ---------------------------------------------------------------------------
elif page == "Project Performance":
    page_title("Project Performance", "วิเคราะห์ Earned Value, กำไรคาดการณ์ และสัญญาณความเสี่ยงด้านเวลาและต้นทุน")
    if require_project(active_project_id):
        task_perf = query_df(
            """SELECT id, wbs_code, name, budget, weight, actual_progress, start_date, end_date
            FROM tasks WHERE project_id = ? ORDER BY wbs_code""",
            (active_project_id,),
        )
        actual_cost_row = query_df(
            "SELECT COALESCE(SUM(amount),0) AS ac FROM expenses WHERE project_id = ?",
            (active_project_id,),
        )
        actual_cost = float(actual_cost_row.iloc[0]["ac"])
        task_budget_total = float(task_perf["budget"].sum()) if not task_perf.empty else 0
        if not task_perf.empty and task_budget_total > 0:
            task_perf["performance_budget"] = task_perf["budget"].astype(float)
        elif not task_perf.empty and float(task_perf["weight"].sum()) > 0:
            task_perf["performance_budget"] = (
                task_perf["weight"].astype(float) / float(task_perf["weight"].sum())
                * float(active_project["budget"])
            )
        else:
            task_perf["performance_budget"] = 0.0

        bac = float(task_perf["performance_budget"].sum()) if not task_perf.empty else float(active_project["budget"])
        pv = 0.0
        ev = 0.0
        for row in task_perf.to_dict("records"):
            budget_value = float(row["performance_budget"])
            pv += budget_value * planned_progress(row["start_date"], row["end_date"]) / 100
            ev += budget_value * float(row["actual_progress"]) / 100
        spi = ev / pv if pv > 0 else 0.0
        cpi = ev / actual_cost if actual_cost > 0 else 0.0
        eac = bac / cpi if cpi > 0 else 0.0
        etc = max(0.0, eac - actual_cost) if eac else 0.0
        vac = bac - eac if eac else 0.0
        contract_value = float(active_project["contract_value"])
        forecast_profit = contract_value - eac if eac else contract_value - actual_cost
        forecast_margin = forecast_profit / contract_value * 100 if contract_value > 0 else 0.0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("BAC — งบต้นทุนฐาน", money(bac))
        c2.metric("PV — มูลค่างานตามแผน", money(pv))
        c3.metric("EV — มูลค่างานที่ทำได้", money(ev))
        c4.metric("AC — ต้นทุนจริง", money(actual_cost))
        c5, c6, c7, c8 = st.columns(4)
        c5.metric("SPI — ดัชนีเวลา", f"{spi:.2f}" if pv > 0 else "N/A")
        c6.metric("CPI — ดัชนีต้นทุน", f"{cpi:.2f}" if actual_cost > 0 else "N/A")
        c7.metric("EAC — ต้นทุนคาดการณ์", money(eac) if eac else "ยังประเมินไม่ได้")
        c8.metric("VAC — ส่วนต่างงบ", money(vac) if eac else "ยังประเมินไม่ได้")

        st.subheader("ประมาณการกำไรโครงการ")
        a, b, c = st.columns(3)
        a.metric("มูลค่าสัญญา", money(contract_value))
        b.metric("กำไรคาดการณ์", money(forecast_profit), f"อัตรากำไร {forecast_margin:.1f}%")
        c.metric("ต้นทุนที่ยังคาดว่าจะเกิด", money(etc) if eac else "ยังประเมินไม่ได้")
        st.caption("EVM ใช้งบกิจกรรมใน WBS เป็นฐานคำนวณ หากไม่ได้กำหนดงบกิจกรรม ระบบกระจายงบโครงการตามน้ำหนักงานโดยอัตโนมัติ ตัวชี้วัดเป็นค่าควบคุมภายใน ไม่ใช่งบการเงินที่ผ่านการตรวจสอบ")

        risk_messages = []
        if pv > 0 and spi < 0.90:
            risk_messages.append(f"ความก้าวหน้าต่ำกว่าแผนมาก (SPI {spi:.2f})")
        if actual_cost > bac > 0:
            risk_messages.append("ต้นทุนจริงสูงกว่างบต้นทุนฐานแล้ว")
        if eac > bac > 0:
            risk_messages.append(f"คาดการณ์ต้นทุนจบงานสูงกว่างบ {money(eac - bac)}")
        if not task_perf.empty:
            overdue = task_perf[
                (task_perf["end_date"] < date.today().isoformat())
                & (task_perf["actual_progress"] < 100)
            ]
            for row in overdue.to_dict("records"):
                risk_messages.append(f"กิจกรรม {row['wbs_code']} {row['name']} เลยกำหนดและยังไม่เสร็จ ({row['actual_progress']:.0f}%)")
        if risk_messages:
            st.error("พบสัญญาณความเสี่ยง")
            for message in risk_messages:
                st.write("• " + message)
        else:
            st.success("ยังไม่พบสัญญาณความเสี่ยงตามเกณฑ์เบื้องต้นที่ตั้งไว้")

        start_dt = date.fromisoformat(active_project["start_date"])
        end_dt = date.fromisoformat(active_project["end_date"])
        baseline_days = max(1, (end_dt - start_dt).days)
        if spi > 0:
            forecast_end = start_dt + timedelta(days=round(baseline_days / spi))
            delay_days = (forecast_end - end_dt).days
            st.metric("วันสิ้นสุดคาดการณ์จาก SPI", forecast_end.strftime("%d/%m/%Y"), f"{delay_days:+d} วันเทียบกำหนดเดิม")
        else:
            st.info("ยังคำนวณวันสิ้นสุดคาดการณ์ไม่ได้ เนื่องจากยังไม่มีมูลค่างานตามแผน/ผลงานที่ทำได้เพียงพอ")

        if not task_perf.empty:
            perf_display = task_perf[["wbs_code", "name", "performance_budget", "actual_progress", "start_date", "end_date"]].rename(columns={
                "wbs_code": "WBS", "name": "กิจกรรม", "performance_budget": "งบฐาน",
                "actual_progress": "ผลงานจริง", "start_date": "เริ่ม", "end_date": "สิ้นสุด",
            })
            st.dataframe(perf_display.style.format({
                "งบฐาน": "฿{:,.0f}", "ผลงานจริง": "{:.1f}%",
            }), use_container_width=True, hide_index=True)



st.divider()
st.caption(
    "หมายเหตุ: ระบบรุ่น MVP ใช้สำหรับติดตามและประมาณการภายใน ข้อมูลตัวอย่างไม่ใช่ข้อมูลจริง "
    "ควรตรวจสอบสูตร น้ำหนักงาน และยอดต้นทุนกับ BOQ/สัญญาของโครงการก่อนใช้ตัดสินใจ"
)
