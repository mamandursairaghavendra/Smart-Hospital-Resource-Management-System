from collections import deque

def round_robin(processes, quantum=2):
    """Round Robin scheduling simulation."""
    processes = sorted(processes, key=lambda p: p["arrival"])
    queue = deque()
    time = 0
    i = 0
    remaining = {p["pid"]: p["burst"] for p in processes}
    first_start = {}
    completion = {}
    gantt = []

    while i < len(processes) or queue:
        while i < len(processes) and processes[i]["arrival"] <= time:
            queue.append(processes[i])
            i += 1

        if not queue:
            time = processes[i]["arrival"]
            continue

        p = queue.popleft()
        first_start.setdefault(p["pid"], time)
        run = min(quantum, remaining[p["pid"]])
        gantt.append((p["pid"], time, time + run))
        time += run
        remaining[p["pid"]] -= run

        while i < len(processes) and processes[i]["arrival"] <= time:
            queue.append(processes[i])
            i += 1

        if remaining[p["pid"]] > 0:
            queue.append(p)
        else:
            completion[p["pid"]] = time

    results = []
    for p in processes:
        tat = completion[p["pid"]] - p["arrival"]
        wt = tat - p["burst"]
        rt = first_start[p["pid"]] - p["arrival"]
        results.append({**p, "completion": completion[p["pid"]],
                        "turnaround": tat, "waiting": wt, "response": rt})
    return results, gantt
