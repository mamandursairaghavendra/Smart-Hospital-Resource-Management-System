from flask import Flask, render_template, request, redirect, url_for, flash

from database import init_db, get_db


app = Flask(__name__)
app.secret_key = "smart-hospital-project"

# Initialize database
init_db()


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/")
def index():

    db = get_db()

    patient_count = db.execute("""
        SELECT COUNT(*) AS count
        FROM patients
    """).fetchone()["count"]

    process_count = db.execute("""
        SELECT COUNT(*) AS count
        FROM processes
    """).fetchone()["count"]

    resource_count = db.execute("""
        SELECT COUNT(*) AS count
        FROM resources
    """).fetchone()["count"]

    processes = db.execute("""
        SELECT
            processes.process_id,
            processes.patient_id,
            processes.arrival_time,
            processes.burst_time,
            processes.priority,
            processes.status,
            patients.name,
            patients.department,
            patients.emergency_level
        FROM processes
        JOIN patients
        ON processes.patient_id = patients.patient_id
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

@app.route("/patients/delete/<int:patient_id>", methods=["POST"])
def delete_patient(patient_id):
    db = get_db()

    patient = db.execute("""
        SELECT name FROM patients
        WHERE patient_id = ?
    """, (patient_id,)).fetchone()

    if patient is None:
        db.close()
        flash("Patient not found.")
        return redirect(url_for("patients"))

    # Release allocated resources first
    allocations = db.execute("""
        SELECT resource_id, allocated_units
        FROM allocations
        WHERE patient_id = ?
    """, (patient_id,)).fetchall()

    for allocation in allocations:
        db.execute("""
            UPDATE resources
            SET allocated = allocated - ?,
                available = available + ?
            WHERE resource_id = ?
        """, (
            allocation["allocated_units"],
            allocation["allocated_units"],
            allocation["resource_id"]
        ))

    # Delete resource allocation records
    db.execute("""
        DELETE FROM allocations
        WHERE patient_id = ?
    """, (patient_id,))

    # Delete OS process
    db.execute("""
        DELETE FROM processes
        WHERE patient_id = ?
    """, (patient_id,))

    # Delete patient
    db.execute("""
        DELETE FROM patients
        WHERE patient_id = ?
    """, (patient_id,))

    db.commit()
    db.close()

    flash(f"Patient {patient['name']} and related records deleted successfully.")
    return redirect(url_for("patients"))


# =========================================================
# STEP 1 - PATIENT & PROCESS MANAGEMENT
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
                "required_resources",
                ""
            ).strip()

            # Validation
            if not name:
                raise ValueError(
                    "Patient name is required."
                )

            if age <= 0 or age > 120:
                raise ValueError(
                    "Enter a valid patient age."
                )

            if burst_time <= 0:
                raise ValueError(
                    "Burst time must be greater than zero."
                )

            # Automatic priority
            priority_map = {
                "CRITICAL": 1,
                "HIGH": 2,
                "NORMAL": 3
            }

            priority = priority_map.get(
                emergency_level,
                3
            )

            # Insert patient
            cursor = db.execute("""
                INSERT INTO patients
                (
                    name,
                    age,
                    department,
                    emergency_level,
                    arrival_time,
                    burst_time,
                    priority,
                    required_resources,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                age,
                department,
                emergency_level,
                arrival_time,
                burst_time,
                priority,
                required_resources,
                "Waiting"
            ))

            patient_id = cursor.lastrowid

            # Automatically create OS process
            db.execute("""
                INSERT INTO processes
                (
                    patient_id,
                    arrival_time,
                    burst_time,
                    priority,
                    status
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                patient_id,
                arrival_time,
                burst_time,
                priority,
                "READY"
            ))

            db.commit()
            db.close()

            flash(
                f"Patient registered successfully. "
                f"Process P{patient_id:03d} created "
                f"with Priority {priority}."
            )

            return redirect(
                url_for("patients")
            )

        except (ValueError, KeyError) as error:

            db.close()

            flash(
                f"Registration error: {error}"
            )

            return redirect(
                url_for("patients")
            )

    # Patient list
    patient_list = db.execute("""
        SELECT *
        FROM patients
        ORDER BY patient_id DESC
    """).fetchall()

    # Process list
    process_list = db.execute("""
        SELECT
            processes.process_id,
            processes.patient_id,
            processes.arrival_time,
            processes.burst_time,
            processes.priority,
            processes.status,
            patients.name,
            patients.department,
            patients.emergency_level
        FROM processes
        JOIN patients
        ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id DESC
    """).fetchall()

    db.close()

    return render_template(
        "patients.html",
        patients=patient_list,
        processes=process_list
    )


# =========================================================
# STEP 2 - RESOURCE MANAGEMENT
# =========================================================

@app.route("/resources", methods=["GET", "POST"])
def resources():

    db = get_db()

    if request.method == "POST":

        try:

            patient_id = int(
                request.form["patient_id"]
            )

            resource_id = int(
                request.form["resource_id"]
            )

            units = int(
                request.form["units"]
            )

            if units <= 0:
                raise ValueError(
                    "Allocation units must be greater than zero."
                )

            # Check patient
            patient = db.execute("""
                SELECT *
                FROM patients
                WHERE patient_id = ?
            """, (
                patient_id,
            )).fetchone()

            if patient is None:
                raise ValueError(
                    "Selected patient does not exist."
                )

            # Check resource
            resource = db.execute("""
                SELECT *
                FROM resources
                WHERE resource_id = ?
            """, (
                resource_id,
            )).fetchone()

            if resource is None:
                raise ValueError(
                    "Selected resource does not exist."
                )

            # Check availability
            if units > resource["available"]:

                raise ValueError(
                    f"Only {resource['available']} "
                    f"{resource['resource_name']} "
                    f"available."
                )

            # Create allocation
            db.execute("""
                INSERT INTO allocations
                (
                    patient_id,
                    resource_id,
                    allocated_units
                )
                VALUES (?, ?, ?)
            """, (
                patient_id,
                resource_id,
                units
            ))

            # Update resource
            db.execute("""
                UPDATE resources
                SET
                    allocated = allocated + ?,
                    available = available - ?
                WHERE resource_id = ?
            """, (
                units,
                units,
                resource_id
            ))

            db.commit()
            db.close()

            flash(
                f"{units} unit(s) of "
                f"{resource['resource_name']} "
                f"allocated to {patient['name']}."
            )

            return redirect(
                url_for("resources")
            )

        except (ValueError, KeyError) as error:

            db.close()

            flash(
                f"Allocation error: {error}"
            )

            return redirect(
                url_for("resources")
            )

    # Resources
    resource_list = db.execute("""
        SELECT *
        FROM resources
        ORDER BY resource_id
    """).fetchall()

    # Patients
    patient_list = db.execute("""
        SELECT
            patient_id,
            name,
            department,
            emergency_level
        FROM patients
        ORDER BY patient_id DESC
    """).fetchall()

    # Allocations
    allocation_list = db.execute("""
        SELECT
            allocations.allocation_id,
            allocations.allocated_units,
            patients.patient_id,
            patients.name AS patient_name,
            patients.department,
            resources.resource_id,
            resources.resource_name
        FROM allocations
        JOIN patients
        ON allocations.patient_id = patients.patient_id
        JOIN resources
        ON allocations.resource_id = resources.resource_id
        ORDER BY allocations.allocation_id DESC
    """).fetchall()

    db.close()

    return render_template(
        "resources.html",
        resources=resource_list,
        patients=patient_list,
        allocations=allocation_list
    )


# =========================================================
# RELEASE RESOURCE
# =========================================================

@app.route(
    "/resources/release/<int:allocation_id>",
    methods=["POST"]
)
def release_resource(allocation_id):

    db = get_db()

    allocation = db.execute("""
        SELECT
            allocations.allocation_id,
            allocations.allocated_units,
            allocations.resource_id,
            patients.name AS patient_name,
            resources.resource_name
        FROM allocations
        JOIN patients
        ON allocations.patient_id = patients.patient_id
        JOIN resources
        ON allocations.resource_id = resources.resource_id
        WHERE allocations.allocation_id = ?
    """, (
        allocation_id,
    )).fetchone()

    if allocation is None:

        db.close()

        flash(
            "Allocation record not found."
        )

        return redirect(
            url_for("resources")
        )

    units = allocation["allocated_units"]
    resource_id = allocation["resource_id"]

    # Return resources
    db.execute("""
        UPDATE resources
        SET
            allocated = allocated - ?,
            available = available + ?
        WHERE resource_id = ?
    """, (
        units,
        units,
        resource_id
    ))

    # Delete allocation
    db.execute("""
        DELETE FROM allocations
        WHERE allocation_id = ?
    """, (
        allocation_id,
    ))

    db.commit()
    db.close()

    flash(
        f"{units} unit(s) of "
        f"{allocation['resource_name']} "
        f"released from "
        f"{allocation['patient_name']}."
    )

    return redirect(
        url_for("resources")
    )


# =========================================================
# STEP 3 - PRIORITY SCHEDULING
# =========================================================

def time_to_minutes(time_string):

    hours, minutes = map(
        int,
        time_string.split(":")
    )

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
            "arrival_minutes": time_to_minutes(
                process["arrival_time"]
            )
        })

    scheduled = []

    current_time = 0

    while remaining:

        # Processes that have already arrived
        available = [
            process
            for process in remaining
            if process["arrival_minutes"] <= current_time
        ]

        # CPU idle
        if not available:

            current_time = min(
                process["arrival_minutes"]
                for process in remaining
            )

            available = [
                process
                for process in remaining
                if process["arrival_minutes"] <= current_time
            ]

        # Priority 1 is highest
        selected = min(
            available,
            key=lambda x: (
                x["priority"],
                x["arrival_minutes"],
                x["process_id"]
            )
        )

        start_time = max(
            current_time,
            selected["arrival_minutes"]
        )

        completion_time = (
            start_time +
            selected["burst_time"]
        )

        waiting_time = (
            start_time -
            selected["arrival_minutes"]
        )

        turnaround_time = (
            completion_time -
            selected["arrival_minutes"]
        )

        scheduled.append({

            "process_id":
                selected["process_id"],

            "patient_id":
                selected["patient_id"],

            "name":
                selected["name"],

            "department":
                selected["department"],

            "arrival_time":
                selected["arrival_time"],

            "burst_time":
                selected["burst_time"],

            "priority":
                selected["priority"],

            "start_time":
                minutes_to_time(start_time),

            "completion_time":
                minutes_to_time(completion_time),

            "waiting_time":
                waiting_time,

            "turnaround_time":
                turnaround_time
        })

        current_time = completion_time

        remaining.remove(selected)

    return scheduled


@app.route("/scheduling")
def scheduling():

    db = get_db()

    processes = db.execute("""
        SELECT
            processes.process_id,
            processes.patient_id,
            processes.arrival_time,
            processes.burst_time,
            processes.priority,
            processes.status,
            patients.name,
            patients.department
        FROM processes
        JOIN patients
        ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id
    """).fetchall()

    db.close()

    schedule = priority_scheduling(processes)

    # -----------------------------------------------------
    # Scheduling performance
    # -----------------------------------------------------

    if schedule:

        total_waiting = sum(
            item["waiting_time"]
            for item in schedule
        )

        total_turnaround = sum(
            item["turnaround_time"]
            for item in schedule
        )

        average_waiting = (
            total_waiting /
            len(schedule)
        )

        average_turnaround = (
            total_turnaround /
            len(schedule)
        )

        first_arrival = min(
            time_to_minutes(
                item["arrival_time"]
            )
            for item in schedule
        )

        last_completion = max(
            time_to_minutes(
                item["completion_time"]
            )
            for item in schedule
        )

        total_time = (
            last_completion -
            first_arrival
        )

        throughput = (
            len(schedule) / total_time
            if total_time > 0
            else 0
        )

    else:

        average_waiting = 0
        average_turnaround = 0
        throughput = 0

    # -----------------------------------------------------
    # Gantt chart
    # -----------------------------------------------------

    gantt = []

    for item in schedule:

        start = time_to_minutes(
            item["start_time"]
        )

        completion = time_to_minutes(
            item["completion_time"]
        )

        gantt.append({

            "pid":
                f"P{item['patient_id']:03d}",

            "name":
                item["name"],

            "start":
                item["start_time"],

            "completion":
                item["completion_time"],

            "duration":
                completion - start
        })

    return render_template(
        "scheduling.html",

        processes=processes,

        schedule=schedule,

        gantt=gantt,

        average_waiting=
            average_waiting,

        average_turnaround=
            average_turnaround,

        throughput=
            throughput
    )


# =========================================================
# STEP 4 - BANKER'S ALGORITHM
# =========================================================

def bankers_safety_algorithm(
    allocation,
    maximum,
    available
):

    process_count = len(allocation)
    resource_count = len(available)

    # Need = Maximum - Allocation
    need = []

    for i in range(process_count):

        row = []

        for j in range(resource_count):

            value = (
                maximum[i][j] -
                allocation[i][j]
            )

            row.append(value)

        need.append(row)

    # Work = Available
    work = available[:]

    # Finish array
    finish = [
        False
        for _ in range(process_count)
    ]

    safe_sequence = []

    while len(safe_sequence) < process_count:

        found = False

        for i in range(process_count):

            if finish[i]:
                continue

            can_finish = True

            for j in range(resource_count):

                if need[i][j] > work[j]:

                    can_finish = False
                    break

            if can_finish:

                # Simulate completion
                for j in range(resource_count):

                    work[j] += allocation[i][j]

                finish[i] = True

                safe_sequence.append(i)

                found = True

        if not found:
            break

    is_safe = (
        len(safe_sequence) ==
        process_count
    )

    return {

        "need":
            need,

        "work":
            work,

        "finish":
            finish,

        "safe_sequence":
            safe_sequence,

        "is_safe":
            is_safe
    }


@app.route(
    "/bankers",
    methods=["GET", "POST"]
)
def bankers():

    db = get_db()

    # All resources
    resources = db.execute("""
        SELECT *
        FROM resources
        ORDER BY resource_id
    """).fetchall()

    # Patients
    patients = db.execute("""
        SELECT
            patient_id,
            name,
            department
        FROM patients
        ORDER BY patient_id
    """).fetchall()

    resource_count = len(resources)

    # Maximum five processes
    process_count = min(
        len(patients),
        5
    )

    if process_count > 0:

        selected_patients = patients[
            :process_count
        ]

        allocation = []
        maximum = []

        for patient in selected_patients:

            allocation_row = [
                0
                for _ in range(resource_count)
            ]

            maximum_row = [
                0
                for _ in range(resource_count)
            ]

            # Current allocations
            patient_allocations = db.execute("""
                SELECT
                    resource_id,
                    allocated_units
                FROM allocations
                WHERE patient_id = ?
            """, (
                patient["patient_id"],
            )).fetchall()

            for item in patient_allocations:

                for resource_index, resource in enumerate(
                    resources
                ):

                    if (
                        resource["resource_id"]
                        == item["resource_id"]
                    ):

                        allocation_row[
                            resource_index
                        ] = item["allocated_units"]

                        break

            # Demonstration maximum demand
            for j in range(resource_count):

                current_allocation = (
                    allocation_row[j]
                )

                maximum_row[j] = max(
                    current_allocation,
                    1 if j < 3 else 0
                )

            allocation.append(
                allocation_row
            )

            maximum.append(
                maximum_row
            )

        available = [
            resource["available"]
            for resource in resources
        ]

        result = bankers_safety_algorithm(
            allocation,
            maximum,
            available
        )

    else:

        selected_patients = []

        allocation = []

        maximum = []

        available = [
            resource["available"]
            for resource in resources
        ]

        result = {

            "need": [],

            "work":
                available,

            "finish": [],

            "safe_sequence": [],

            "is_safe": False
        }

    db.close()

    return render_template(

        "bankers.html",

        resources=resources,

        patients=selected_patients,

        allocation=allocation,

        maximum=maximum,

        available=available,

        need=result["need"],

        safe_sequence=
            result["safe_sequence"],

        is_safe=
            result["is_safe"]
    )


# =========================================================
# STEP 5 - DEADLOCK DETECTION
# =========================================================

def deadlock_detection(
    allocation,
    request_matrix,
    available
):
    """
    Standard OS Deadlock Detection Algorithm.
    """

    process_count = len(allocation)
    resource_count = len(available)

    # Work starts with Available
    work = available[:]

    # Initially no process has finished
    finish = [
        False
        for _ in range(process_count)
    ]

    completed_sequence = []

    changed = True

    while changed:

        changed = False

        for i in range(process_count):

            if finish[i]:
                continue

            # Check Request[i] <= Work
            can_finish = True

            for j in range(resource_count):

                if request_matrix[i][j] > work[j]:

                    can_finish = False
                    break

            if can_finish:

                # Release allocated resources
                for j in range(resource_count):

                    work[j] += allocation[i][j]

                finish[i] = True

                completed_sequence.append(i)

                changed = True

    # Processes that cannot finish
    deadlocked_processes = [
        i
        for i in range(process_count)
        if not finish[i]
    ]

    deadlock_exists = (
        len(deadlocked_processes) > 0
    )

    return {

        "finish":
            finish,

        "work":
            work,

        "completed_sequence":
            completed_sequence,

        "deadlocked_processes":
            deadlocked_processes,

        "deadlock_exists":
            deadlock_exists
    }


@app.route(
    "/deadlock",
    methods=["GET", "POST"]
)
def deadlock():

    db = get_db()

    # Use first three resources
    resources = db.execute("""
        SELECT *
        FROM resources
        ORDER BY resource_id
        LIMIT 3
    """).fetchall()

    # Use first three patients
    patients = db.execute("""
        SELECT
            patient_id,
            name,
            department
        FROM patients
        ORDER BY patient_id
        LIMIT 3
    """).fetchall()

    db.close()

    # Resource names
    resource_names = [
        resource["resource_name"]
        for resource in resources
    ]

    # Resource totals
    resource_totals = [
        resource["total"]
        for resource in resources
    ]

    # Process names
    process_names = []

    for patient in patients:

        process_names.append(
            f"P{patient['patient_id']:03d}"
        )

    # Add demonstration processes if fewer than 3 patients
    while len(process_names) < 3:

        process_names.append(
            f"P{len(process_names) + 1:03d}"
        )

    process_names = process_names[:3]

    # -----------------------------------------------------
    # Select scenario
    # -----------------------------------------------------

    scenario = request.form.get(
        "scenario",
        "safe"
    )

    # -----------------------------------------------------
    # SAFE SCENARIO
    # -----------------------------------------------------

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

        available = [

            2,

            2,

            2
        ]

    # -----------------------------------------------------
    # DEADLOCK SCENARIO
    # -----------------------------------------------------

    else:

        # P001 holds R1
        # P002 holds R2
        # P003 holds R3

        allocation = [

            [1, 0, 0],

            [0, 1, 0],

            [0, 0, 1]
        ]

        # P001 requests R2
        # P002 requests R3
        # P003 requests R1

        request_matrix = [

            [0, 1, 0],

            [0, 0, 1],

            [1, 0, 0]
        ]

        # No resources available
        available = [

            0,

            0,

            0
        ]

    # -----------------------------------------------------
    # Run deadlock algorithm
    # -----------------------------------------------------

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

        completed_sequence=
            result["completed_sequence"],

        deadlocked_processes=
            result["deadlocked_processes"],

        deadlock_exists=
            result["deadlock_exists"],

        scenario=scenario
    )


# =========================================================
# STEP 6 - PERFORMANCE ANALYSIS
# =========================================================

@app.route("/performance")
def performance():

    db = get_db()

    # -----------------------------------------------------
    # Get all processes
    # -----------------------------------------------------

    processes = db.execute("""
        SELECT
            processes.process_id,
            processes.patient_id,
            processes.arrival_time,
            processes.burst_time,
            processes.priority,
            processes.status,
            patients.name,
            patients.department
        FROM processes
        JOIN patients
        ON processes.patient_id = patients.patient_id
        ORDER BY processes.process_id
    """).fetchall()

    # -----------------------------------------------------
    # Get all resources
    # -----------------------------------------------------

    resources = db.execute("""
        SELECT *
        FROM resources
        ORDER BY resource_id
    """).fetchall()

    db.close()

    # -----------------------------------------------------
    # Run scheduling
    # -----------------------------------------------------

    schedule = priority_scheduling(
        processes
    )

    total_processes = len(
        schedule
    )

    completed_processes = total_processes

    # -----------------------------------------------------
    # Scheduling metrics
    # -----------------------------------------------------

    if total_processes > 0:

        total_waiting_time = sum(
            process["waiting_time"]
            for process in schedule
        )

        total_turnaround_time = sum(
            process["turnaround_time"]
            for process in schedule
        )

        # Non-preemptive priority scheduling
        # Response time = waiting time
        total_response_time = sum(
            process["waiting_time"]
            for process in schedule
        )

        average_waiting_time = (
            total_waiting_time /
            total_processes
        )

        average_turnaround_time = (
            total_turnaround_time /
            total_processes
        )

        average_response_time = (
            total_response_time /
            total_processes
        )

        # -------------------------------------------------
        # Total elapsed time
        # -------------------------------------------------

        first_arrival = min(
            time_to_minutes(
                process["arrival_time"]
            )
            for process in schedule
        )

        last_completion = max(
            time_to_minutes(
                process["completion_time"]
            )
            for process in schedule
        )

        total_elapsed_time = (
            last_completion -
            first_arrival
        )

        # -------------------------------------------------
        # Throughput
        # -------------------------------------------------

        if total_elapsed_time > 0:

            throughput = (
                total_processes /
                total_elapsed_time
            )

        else:

            throughput = 0

        # -------------------------------------------------
        # CPU utilization
        # -------------------------------------------------

        total_burst_time = sum(
            process["burst_time"]
            for process in schedule
        )

        if total_elapsed_time > 0:

            cpu_utilization = (
                total_burst_time /
                total_elapsed_time
            ) * 100

        else:

            cpu_utilization = 0

    else:

        average_waiting_time = 0

        average_turnaround_time = 0

        average_response_time = 0

        throughput = 0

        cpu_utilization = 0

        total_elapsed_time = 0

        total_burst_time = 0

    # -----------------------------------------------------
    # Resource utilization
    # -----------------------------------------------------

    resource_performance = []

    for resource in resources:

        total = resource["total"]

        allocated = resource["allocated"]

        available = resource["available"]

        if total > 0:

            utilization = (
                allocated /
                total
            ) * 100

        else:

            utilization = 0

        resource_performance.append({

            "name":
                resource["resource_name"],

            "total":
                total,

            "allocated":
                allocated,

            "available":
                available,

            "utilization":
                utilization
        })

    # -----------------------------------------------------
    # Overall resource utilization
    # -----------------------------------------------------

    total_resource_units = sum(
        resource["total"]
        for resource in resources
    )

    total_allocated_units = sum(
        resource["allocated"]
        for resource in resources
    )

    if total_resource_units > 0:

        overall_resource_utilization = (

            total_allocated_units /
            total_resource_units

        ) * 100

    else:

        overall_resource_utilization = 0

    # -----------------------------------------------------
    # Render performance page
    # -----------------------------------------------------

    return render_template(

        "performance.html",

        schedule=schedule,

        total_processes=
            total_processes,

        completed_processes=
            completed_processes,

        average_waiting_time=
            average_waiting_time,

        average_turnaround_time=
            average_turnaround_time,

        average_response_time=
            average_response_time,

        throughput=
            throughput,

        cpu_utilization=
            cpu_utilization,

        overall_resource_utilization=
            overall_resource_utilization,

        resource_performance=
            resource_performance
    )


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":
    app.run(debug=True)