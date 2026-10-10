# Smart Hospital Resource Management System

An Operating Systems project that simulates hospital process scheduling and resource management.

## Current modules
- Dashboard
- Patient Management
- Resource Management
- Priority Scheduling foundation
- Banker's Algorithm implementation
- Deadlock Detection implementation
- Performance Analysis foundation

## Technology
- Python
- Flask
- SQLite
- HTML/CSS/JavaScript

## Run on Windows

1. Install Python 3.
2. Open Command Prompt in this folder.
3. Run:

    pip install -r requirements.txt

4. Start the application:

    python app.py

5. Open the address shown by Flask, normally:
   http://127.0.0.1:5000

## Important
The project is intentionally being built in stages. The next stages can connect the algorithms to the UI, add Gantt charts, resource requests, safety-state testing, deadlock simulations, and performance calculations.


## Step 2 — Resource Management

This version adds live resource allocation:
- ICU beds
- General beds
- Doctors
- Nurses
- Ventilators
- ECG machines
- Operation theatres
- Ambulances

A resource request is granted only when enough units are available.
Allocated units decrease Available resources and are recorded in the
allocations table. Resources can also be released.

### Demo
1. Register a patient.
2. Open Resources.
3. Select the patient/process.
4. Select a resource.
5. Enter units.
6. Click Allocate Resource.
7. Verify Allocated and Available values.
8. Release the allocation and verify the counts return.
