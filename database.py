
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "database" / "hospital.db"


def get_db():
    """Open a connection to the hospital database."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def ensure_column(db, table_name, column_name, column_definition):
    """Add a column only if it does not already exist."""
    existing_columns = {
        row["name"]
        for row in db.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    }

    if column_name not in existing_columns:
        db.execute(
            f"ALTER TABLE {table_name} "
            f"ADD COLUMN {column_name} {column_definition}"
        )


def init_db():
    """Create tables and safely migrate existing databases."""

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with get_db() as db:

        # -----------------------------------------------
        # PATIENTS
        # -----------------------------------------------
        db.execute("""
            CREATE TABLE IF NOT EXISTS patients (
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
            )
        """)

        # -----------------------------------------------
        # OPERATING SYSTEM PROCESSES
        # -----------------------------------------------
        db.execute("""
            CREATE TABLE IF NOT EXISTS processes (
                process_id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                arrival_time TEXT,
                burst_time INTEGER,
                priority INTEGER,
                status TEXT
            )
        """)

        # -----------------------------------------------
        # HOSPITAL RESOURCES
        # -----------------------------------------------
        db.execute("""
            CREATE TABLE IF NOT EXISTS resources (
                resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
                resource_name TEXT NOT NULL,
                total INTEGER NOT NULL,
                allocated INTEGER NOT NULL DEFAULT 0,
                available INTEGER NOT NULL
            )
        """)

        # -----------------------------------------------
        # RESOURCE ALLOCATION HISTORY
        # -----------------------------------------------
        db.execute("""
            CREATE TABLE IF NOT EXISTS allocations (
                allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                resource_id INTEGER,
                allocated_units INTEGER NOT NULL DEFAULT 0,
                allocated_at TEXT,
                completed_at TEXT,
                status TEXT NOT NULL DEFAULT 'ALLOCATED'
            )
        """)

        # -----------------------------------------------
        # MIGRATE EXISTING DATABASES
        # -----------------------------------------------
        ensure_column(
            db, "allocations", "allocated_at", "TEXT"
        )

        ensure_column(
            db, "allocations", "completed_at", "TEXT"
        )

        ensure_column(
            db, "allocations", "status",
            "TEXT NOT NULL DEFAULT 'ALLOCATED'"
        )

        # Existing records with a blank status are treated
        # as allocated. Do not overwrite completed records.
        db.execute("""
            UPDATE allocations
            SET status = 'ALLOCATED'
            WHERE status IS NULL OR TRIM(status) = ''
        """)

        # IMPORTANT:
        # Do not invent timestamps for old records.
        # If allocated_at was never saved, the original
        # allocation time cannot be recovered reliably.

        # -----------------------------------------------
        # INITIAL DEMONSTRATION RESOURCES
        # -----------------------------------------------
        count = db.execute("""
            SELECT COUNT(*) AS c
            FROM resources
        """).fetchone()["c"]

        if count == 0:
            initial_resources = [
                ("ICU Beds", 10),
                ("General Beds", 40),
                ("Doctors", 20),
                ("Nurses", 35),
                ("Ventilators", 8),
                ("ECG Machines", 5),
                ("Operation Theatres", 4),
                ("Ambulances", 6)
            ]

            db.executemany("""
                INSERT INTO resources (
                    resource_name,
                    total,
                    allocated,
                    available
                )
                VALUES (?, ?, 0, ?)
            """, [
                (name, total, total)
                for name, total in initial_resources
            ])

        db.commit()


if __name__ == "__main__":
    init_db()
    print("Hospital database initialized successfully.")
    print(f"Database location: {DB_PATH}")
