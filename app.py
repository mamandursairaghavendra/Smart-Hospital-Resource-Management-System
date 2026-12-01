from flask import Flask, render_template, request, redirect, url_for, flash
from datetime import datetime
from database import init_db, get_db

app = Flask(__name__)
app.secret_key = "smart-hospital-project"

init_db()


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/")
def index():
    db = get_db()

    patient_count = db.execute(
        "SELECT COUNT(*) AS count FROM patients"
    ).fetchone()["count"]

    process_count = db.execute(
        "SELECT COUNT(*) AS count FROM processes"
    ).fetchone()["count"]

    resource_count = db.execute(
        "SELECT COUNT(*) AS count FROM resources"
    ).fetchone()["count"]

    processes = db.execute("""
        SELECT processes.process_id, processes.patient_id,
               processes.arrival_time, processes.burst_time,
               processes.priority, processes.status,
               patients.name, patients.department,
               patients.emergency_level
        FROM processes
        JOIN patients ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id DESC
    """).fetchall()

    db.close()

    return render_template(
        "index.html",
        patient_count=patient_count,
        process_count=process_count,
        resource_count=resource_count,
        processes=processes
    )


# =========================================================
# PATIENT AND PROCESS MANAGEMENT
# =========================================================

@app.route("/patients", methods=["GET", "POST"])
def patients():
    db = get_db()

    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            age = int(request.form["age"])
            department = request.form["department"]
            emergency_level = request.form["emergency_level"]
            arrival_time = request.form["arrival_time"]
            burst_time = int(request.form["burst_time"])
            required_resources = request.form.get(
                "required_resources", ""
            ).strip()

            if not name:
                raise ValueError("Patient name is required.")
            if age <= 0 or age > 120:
                raise ValueError("Enter a valid patient age.")
            if burst_time <= 0:
                raise ValueError("Burst time must be greater than zero.")

            priority_map = {
                "CRITICAL": 1,
                "HIGH": 2,
                "NORMAL": 3
            }
            priority = priority_map.get(emergency_level, 3)

            cursor = db.execute("""
                INSERT INTO patients
                (name, age, department, emergency_level, arrival_time,
                 burst_time, priority, required_resources, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                name, age, department, emergency_level, arrival_time,
                burst_time, priority, required_resources, "Waiting"
            ))

            patient_id = cursor.lastrowid

            db.execute("""
                INSERT INTO processes
                (patient_id, arrival_time, burst_time, priority, status)
                VALUES (?, ?, ?, ?, ?)
            """, (
                patient_id, arrival_time, burst_time, priority, "READY"
            ))

            db.commit()
            db.close()

            flash(
                f"Patient registered successfully. "
                f"Process P{patient_id:03d} created with Priority {priority}."
            )
            return redirect(url_for("patients"))

        except (ValueError, KeyError) as error:
            db.rollback()
            db.close()
            flash(f"Registration error: {error}")
            return redirect(url_for("patients"))

    patient_list = db.execute("""
        SELECT * FROM patients
        ORDER BY patient_id DESC
    """).fetchall()

    process_list = db.execute("""
        SELECT processes.process_id, processes.patient_id,
               processes.arrival_time, processes.burst_time,
               processes.priority, processes.status,
               patients.name, patients.department,
               patients.emergency_level
        FROM processes
        JOIN patients ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id DESC
    """).fetchall()

    db.close()

    return render_template(
        "patients.html",
        patients=patient_list,
        processes=process_list
    )


@app.route("/patients/delete/<int:patient_id>", methods=["POST"])
def delete_patient(patient_id):
    db = get_db()

    patient = db.execute("""
        SELECT name FROM patients WHERE patient_id = ?
    """, (patient_id,)).fetchone()

    if patient is None:
        db.close()
        flash("Patient not found.")
        return redirect(url_for("patients"))

    # Return units for currently allocated resources.
    allocations = db.execute("""
        SELECT resource_id, allocated_units
        FROM allocations
        WHERE patient_id = ? AND status = 'ALLOCATED'
    """, (patient_id,)).fetchall()

    for allocation in allocations:
        db.execute("""
            UPDATE resources
            SET allocated = MAX(0, allocated - ?),
                available = available + ?
            WHERE resource_id = ?
        """, (
            allocation["allocated_units"],
            allocation["allocated_units"],
            allocation["resource_id"]
        ))

    # Patient deletion removes that patient's allocation history.
    db.execute(
        "DELETE FROM allocations WHERE patient_id = ?",
        (patient_id,)
    )
    db.execute(
        "DELETE FROM processes WHERE patient_id = ?",
        (patient_id,)
    )
    db.execute(
        "DELETE FROM patients WHERE patient_id = ?",
        (patient_id,)
    )

    db.commit()
    db.close()

    flash(f"Patient {patient['name']} and related records deleted.")
    return redirect(url_for("patients"))


# =========================================================
# RESOURCE MANAGEMENT AND ALLOCATION HISTORY
# =========================================================

def current_timestamp():
    return datetime.now().astimezone().strftime("%d-%m-%Y %I:%M:%S %p")


@app.route("/resources", methods=["GET", "POST"])
def resources():
    db = get_db()

    if request.method == "POST":
        try:
            patient_id = int(request.form["patient_id"])
            resource_id = int(request.form["resource_id"])
            units = int(request.form["units"])

            if units <= 0:
                raise ValueError("Allocation units must be greater than zero.")

            patient = db.execute("""
                SELECT patient_id, name, department
                FROM patients WHERE patient_id = ?
            """, (patient_id,)).fetchone()

            if patient is None:
                raise ValueError("Selected patient does not exist.")

            resource = db.execute("""
                SELECT resource_id, resource_name, total, allocated, available
                FROM resources WHERE resource_id = ?
            """, (resource_id,)).fetchone()

            if resource is None:
                raise ValueError("Selected resource does not exist.")

            if units > resource["available"]:
                raise ValueError(
                    f"Only {resource['available']} unit(s) of "
                    f"{resource['resource_name']} are available."
                )

            allocated_at = current_timestamp()

            db.execute("""
                INSERT INTO allocations
                (patient_id, resource_id, allocated_units,
                 allocated_at, completed_at, status)
                VALUES (?, ?, ?, ?, NULL, 'ALLOCATED')
            """, (patient_id, resource_id, units, allocated_at))

            db.execute("""
                UPDATE resources
                SET allocated = allocated + ?,
                    available = available - ?
                WHERE resource_id = ?
            """, (units, units, resource_id))

            db.commit()
            flash(
                f"{units} unit(s) of {resource['resource_name']} allocated "
                f"to {patient['name']} ({patient['department']}) "
                f"at {allocated_at}."
            )

        except (ValueError, KeyError) as error:
            db.rollback()
            flash(f"Allocation error: {error}")
        except Exception as error:
            db.rollback()
            flash(f"Unable to allocate resource: {error}")
        finally:
            db.close()

        return redirect(url_for("resources"))

    resource_list = db.execute("""
        SELECT * FROM resources ORDER BY resource_id
    """).fetchall()

    patient_list = db.execute("""
        SELECT patient_id, name, department
        FROM patients ORDER BY name
    """).fetchall()

    # Keep completed allocations visible as history.
    allocation_list = db.execute("""
        SELECT a.allocation_id, a.patient_id, a.resource_id,
               a.allocated_units, a.allocated_at, a.completed_at,
               a.status, p.name AS patient_name,
               p.department AS department,
               r.resource_name AS resource_name
        FROM allocations a
        JOIN patients p ON a.patient_id = p.patient_id
        JOIN resources r ON a.resource_id = r.resource_id
        ORDER BY a.allocation_id DESC
    """).fetchall()

    db.close()

    return render_template(
        "resources.html",
        resources=resource_list,
        patients=patient_list,
        allocations=allocation_list
    )


@app.route("/resources/release/<int:allocation_id>", methods=["POST", "GET"])
def release_resource(allocation_id):
    db = get_db()

    try:
        allocation = db.execute("""
            SELECT allocation_id, resource_id, allocated_units, status
            FROM allocations
            WHERE allocation_id = ?
        """, (allocation_id,)).fetchone()

        if allocation is None:
            flash("Allocation record not found.")
            return redirect(url_for("resources"))

        if allocation["status"] == "COMPLETED":
            flash("This allocation has already been completed.")
            return redirect(url_for("resources"))

        completed_at = current_timestamp()

        db.execute("""
            UPDATE resources
            SET allocated = MAX(0, allocated - ?),
                available = available + ?
            WHERE resource_id = ?
        """, (
            allocation["allocated_units"],
            allocation["allocated_units"],
            allocation["resource_id"]
        ))

        # Update the record instead of deleting it.
        db.execute("""
            UPDATE allocations
            SET status = 'COMPLETED',
                completed_at = ?
            WHERE allocation_id = ?
        """, (completed_at, allocation_id))

        db.commit()
        flash(f"Resource released successfully at {completed_at}.")

    except Exception as error:
        db.rollback()
        flash(f"Unable to release resource: {error}")
    finally:
        db.close()

    return redirect(url_for("resources"))
# =========================================================
# STEP 3 - PRIORITY SCHEDULING
# =========================================================

def time_to_minutes(time_string):
    hours, minutes = map(int, time_string.split(":"))
    return hours * 60 + minutes


def minutes_to_time(total_minutes):
    total_minutes = total_minutes % (24 * 60)
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours:02d}:{minutes:02d}"


def priority_scheduling(processes):
    remaining = []

    for process in processes:
        remaining.append({
            "process_id": process["process_id"],
            "patient_id": process["patient_id"],
            "name": process["name"],
            "department": process["department"],
            "arrival_time": process["arrival_time"],
            "burst_time": process["burst_time"],
            "priority": process["priority"],
            "arrival_minutes": time_to_minutes(process["arrival_time"])
        })

    scheduled = []
    current_time = 0

    while remaining:
        available = [
            process for process in remaining
            if process["arrival_minutes"] <= current_time
        ]

        if not available:
            current_time = min(
                process["arrival_minutes"] for process in remaining
            )
            available = [
                process for process in remaining
                if process["arrival_minutes"] <= current_time
            ]

        # Lower priority number means higher priority.
        selected = min(
            available,
            key=lambda item: (
                item["priority"],
                item["arrival_minutes"],
                item["process_id"]
            )
        )

        start_time = max(current_time, selected["arrival_minutes"])
        completion_time = start_time + selected["burst_time"]
        waiting_time = start_time - selected["arrival_minutes"]
        turnaround_time = completion_time - selected["arrival_minutes"]

        scheduled.append({
            "process_id": selected["process_id"],
            "patient_id": selected["patient_id"],
            "name": selected["name"],
            "department": selected["department"],
            "arrival_time": selected["arrival_time"],
            "burst_time": selected["burst_time"],
            "priority": selected["priority"],
            "start_time": minutes_to_time(start_time),
            "completion_time": minutes_to_time(completion_time),
            "waiting_time": waiting_time,
            "turnaround_time": turnaround_time
        })

        current_time = completion_time
        remaining.remove(selected)

    return scheduled


@app.route("/scheduling")
def scheduling():
    db = get_db()

    processes = db.execute("""
        SELECT processes.process_id, processes.patient_id,
               processes.arrival_time, processes.burst_time,
               processes.priority, processes.status,
               patients.name, patients.department
        FROM processes
        JOIN patients ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id
    """).fetchall()

    db.close()
    schedule = priority_scheduling(processes)

    if schedule:
        average_waiting = sum(
            item["waiting_time"] for item in schedule
        ) / len(schedule)

        average_turnaround = sum(
            item["turnaround_time"] for item in schedule
        ) / len(schedule)

        first_arrival = min(
            time_to_minutes(item["arrival_time"]) for item in schedule
        )
        last_completion = max(
            time_to_minutes(item["completion_time"]) for item in schedule
        )
        total_time = last_completion - first_arrival
        throughput = len(schedule) / total_time if total_time > 0 else 0
    else:
        average_waiting = 0
        average_turnaround = 0
        throughput = 0

    gantt = []
    for item in schedule:
        start = time_to_minutes(item["start_time"])
        completion = time_to_minutes(item["completion_time"])
        gantt.append({
            "pid": f"P{item['patient_id']:03d}",
            "name": item["name"],
            "start": item["start_time"],
            "completion": item["completion_time"],
            "duration": completion - start
        })

    return render_template(
        "scheduling.html",
        processes=processes,
        schedule=schedule,
        gantt=gantt,
        average_waiting=average_waiting,
        average_turnaround=average_turnaround,
        throughput=throughput
    )


# =========================================================
# STEP 4 - BANKER'S SAFETY ALGORITHM
# =========================================================

def bankers_safety_algorithm(allocation, maximum, available):
    process_count = len(allocation)
    resource_count = len(available)

    need = []
    for i in range(process_count):
        row = []
        for j in range(resource_count):
            row.append(maximum[i][j] - allocation[i][j])
        need.append(row)

    work = available[:]
    finish = [False] * process_count
    safe_sequence = []

    while len(safe_sequence) < process_count:
        found = False

        for i in range(process_count):
            if finish[i]:
                continue

            can_finish = all(
                need[i][j] <= work[j]
                for j in range(resource_count)
            )

            if can_finish:
                for j in range(resource_count):
                    work[j] += allocation[i][j]

                finish[i] = True
                safe_sequence.append(i)
                found = True

        if not found:
            break

    is_safe = len(safe_sequence) == process_count

    return {
        "need": need,
        "work": work,
        "finish": finish,
        "safe_sequence": safe_sequence,
        "is_safe": is_safe
    }


@app.route("/bankers", methods=["GET", "POST"])
def bankers():
    db = get_db()

    resources = db.execute("""
        SELECT * FROM resources ORDER BY resource_id
    """).fetchall()

    patients = db.execute("""
        SELECT patient_id, name, department
        FROM patients ORDER BY patient_id
    """).fetchall()

    active_allocations = db.execute("""
        SELECT patient_id, resource_id, allocated_units
        FROM allocations
        WHERE status = 'ALLOCATED'
    """).fetchall()

    db.close()

    # Use up to three resources for the demonstration.
    resources = resources[:3]
    patients = patients[:5]

    resource_count = len(resources)
    process_count = len(patients)

    allocation = [
        [0 for _ in range(resource_count)]
        for _ in range(process_count)
    ]

    for item in active_allocations:
        for i, patient in enumerate(patients):
            if patient["patient_id"] != item["patient_id"]:
                continue

            for j, resource in enumerate(resources):
                if resource["resource_id"] == item["resource_id"]:
                    allocation[i][j] += item["allocated_units"]

    maximum = []
    for i, patient in enumerate(patients):
        row = []
        for j, resource in enumerate(resources):
            current = allocation[i][j]
            total = resource["total"]
            # Demonstration maximum claim; never less than allocated.
            row.append(min(total, max(current, 1)))
        maximum.append(row)

    available = [
        resource["available"] for resource in resources
    ]

    result = bankers_safety_algorithm(
        allocation, maximum, available
    )

    safe_sequence = [
        f"P{patients[i]['patient_id']:03d}"
        for i in result["safe_sequence"]
    ]

    return render_template(
        "bankers.html",
        resources=resources,
        patients=patients,
        allocation=allocation,
        maximum=maximum,
        available=available,
        need=result["need"],
        safe_sequence=safe_sequence,
        is_safe=result["is_safe"]
    )
# =========================================================
# STEP 5 - DEADLOCK DETECTION
# =========================================================

def deadlock_detection(allocation, request_matrix, available):
    process_count = len(allocation)
    resource_count = len(available)

    work = available[:]
    finish = [False] * process_count
    completed_sequence = []

    changed = True
    while changed:
        changed = False

        for i in range(process_count):
            if finish[i]:
                continue

            can_finish = all(
                request_matrix[i][j] <= work[j]
                for j in range(resource_count)
            )

            if can_finish:
                for j in range(resource_count):
                    work[j] += allocation[i][j]

                finish[i] = True
                completed_sequence.append(i)
                changed = True

    deadlocked_processes = [
        i for i in range(process_count) if not finish[i]
    ]

    return {
        "finish": finish,
        "work": work,
        "completed_sequence": completed_sequence,
        "deadlocked_processes": deadlocked_processes,
        "deadlock_exists": len(deadlocked_processes) > 0
    }


@app.route("/deadlock", methods=["GET", "POST"])
def deadlock():
    db = get_db()

    resources = db.execute("""
        SELECT * FROM resources
        ORDER BY resource_id LIMIT 3
    """).fetchall()

    patients = db.execute("""
        SELECT patient_id, name, department
        FROM patients
        ORDER BY patient_id LIMIT 3
    """).fetchall()

    db.close()

    resource_names = [r["resource_name"] for r in resources]
    resource_totals = [r["total"] for r in resources]

    process_names = [
        f"P{patient['patient_id']:03d}" for patient in patients
    ]
    while len(process_names) < 3:
        process_names.append(f"P{len(process_names) + 1:03d}")
    process_names = process_names[:3]

    scenario = request.form.get("scenario", "safe")

    if scenario == "safe":
        allocation = [
            [1, 0, 0],
            [0, 1, 0],
            [0, 0, 1]
        ]
        request_matrix = [
            [0, 0, 0],
            [0, 0, 0],
            [0, 0, 0]
        ]
        available = [2, 2, 2]
    else:
        allocation = [
            [1, 0, 0],
            [0, 1, 0],
            [0, 0, 1]
        ]
        request_matrix = [
            [0, 1, 0],
            [0, 0, 1],
            [1, 0, 0]
        ]
        available = [0, 0, 0]

    result = deadlock_detection(
        allocation,
        request_matrix,
        available
    )

    return render_template(
        "deadlock.html",
        resources=resources,
        resource_names=resource_names,
        resource_totals=resource_totals,
        process_names=process_names,
        allocation=allocation,
        request_matrix=request_matrix,
        available=available,
        finish=result["finish"],
        completed_sequence=result["completed_sequence"],
        deadlocked_processes=result["deadlocked_processes"],
        deadlock_exists=result["deadlock_exists"],
        scenario=scenario
    )


# =========================================================
# STEP 6 - PERFORMANCE ANALYSIS
# =========================================================

@app.route("/performance")
def performance():
    db = get_db()

    processes = db.execute("""
        SELECT processes.process_id, processes.patient_id,
               processes.arrival_time, processes.burst_time,
               processes.priority, processes.status,
               patients.name, patients.department
        FROM processes
        JOIN patients ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id
    """).fetchall()

    resources = db.execute("""
        SELECT * FROM resources ORDER BY resource_id
    """).fetchall()

    db.close()

    schedule = priority_scheduling(processes)
    total_processes = len(schedule)
    completed_processes = total_processes

    if total_processes:
        total_waiting_time = sum(
            item["waiting_time"] for item in schedule
        )
        total_turnaround_time = sum(
            item["turnaround_time"] for item in schedule
        )
        total_response_time = total_waiting_time

        average_waiting_time = total_waiting_time / total_processes
        average_turnaround_time = (
            total_turnaround_time / total_processes
        )
        average_response_time = total_response_time / total_processes

        first_arrival = min(
            time_to_minutes(item["arrival_time"]) for item in schedule
        )
        last_completion = max(
            time_to_minutes(item["completion_time"]) for item in schedule
        )
        total_elapsed_time = last_completion - first_arrival

        total_burst_time = sum(
            item["burst_time"] for item in schedule
        )

        throughput = (
            total_processes / total_elapsed_time
            if total_elapsed_time > 0 else 0
        )
        cpu_utilization = (
            total_burst_time / total_elapsed_time * 100
            if total_elapsed_time > 0 else 0
        )
    else:
        average_waiting_time = 0
        average_turnaround_time = 0
        average_response_time = 0
        throughput = 0
        cpu_utilization = 0
        total_elapsed_time = 0
        total_burst_time = 0

    resource_performance = []
    for resource in resources:
        total = resource["total"]
        allocated = resource["allocated"]
        available = resource["available"]

        utilization = allocated / total * 100 if total > 0 else 0

        resource_performance.append({
            "name": resource["resource_name"],
            "total": total,
            "allocated": allocated,
            "available": available,
            "utilization": utilization
        })

    total_resource_units = sum(
        resource["total"] for resource in resources
    )
    total_allocated_units = sum(
        resource["allocated"] for resource in resources
    )

    overall_resource_utilization = (
        total_allocated_units / total_resource_units * 100
        if total_resource_units > 0 else 0
    )

    return render_template(
        "performance.html",
        schedule=schedule,
        total_processes=total_processes,
        completed_processes=completed_processes,
        average_waiting_time=average_waiting_time,
        average_turnaround_time=average_turnaround_time,
        average_response_time=average_response_time,
        throughput=throughput,
        cpu_utilization=cpu_utilization,
        overall_resource_utilization=overall_resource_utilization,
        resource_performance=resource_performance
    )


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":
    app.run(debug=True)
    