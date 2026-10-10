import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "database" / "hospital.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    db = get_db()

    db.execute("""CREATE TABLE IF NOT EXISTS patients (
        patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        age INTEGER NOT NULL,
        department TEXT NOT NULL,
        emergency_level TEXT NOT NULL,
        arrival_time TEXT NOT NULL,
        burst_time INTEGER NOT NULL,
        priority INTEGER NOT NULL,
        required_resources TEXT,
        status TEXT NOT NULL
    )""")

    db.execute("""CREATE TABLE IF NOT EXISTS processes (
        process_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        arrival_time TEXT,
        burst_time INTEGER,
        priority INTEGER,
        status TEXT
    )""")

    db.execute("""CREATE TABLE IF NOT EXISTS resources (
        resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
        resource_name TEXT NOT NULL,
        total INTEGER NOT NULL,
        allocated INTEGER NOT NULL DEFAULT 0,
        available INTEGER NOT NULL
    )""")

    db.execute("""CREATE TABLE IF NOT EXISTS allocations (
        allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        resource_id INTEGER,
        allocated_units INTEGER
    )""")

    # Initial resources for the demo
    count = db.execute("SELECT COUNT(*) AS c FROM resources").fetchone()["c"]
    if count == 0:
        initial = [
            ("ICU Beds", 10),
            ("General Beds", 40),
            ("Doctors", 20),
            ("Nurses", 35),
            ("Ventilators", 8),
            ("ECG Machines", 5),
            ("Operation Theatres", 4),
            ("Ambulances", 6)
        ]
        db.executemany(
            "INSERT INTO resources (resource_name, total, allocated, available) VALUES (?, ?, 0, ?)",
            [(name, total, total) for name, total in initial]
        )

    db.commit()
    db.close()
