def priority_scheduling(processes):
    """
    Non-preemptive priority scheduling.
    Each process is a dict with pid, arrival, burst, priority.
    Lower priority number means higher priority.
    """
    remaining = sorted(processes, key=lambda p: (p["arrival"], p["priority"]))
    time = 0
    completed = []
    while remaining:
        available = [p for p in remaining if p["arrival"] <= time]
        if not available:
            time = min(p["arrival"] for p in remaining)
            continue
        p = min(available, key=lambda x: (x["priority"], x["arrival"]))
        remaining.remove(p)
        start = time
        completion = start + p["burst"]
        completed.append({
            **p,
            "start": start,
            "completion": completion,
            "waiting": start - p["arrival"],
            "turnaround": completion - p["arrival"]
        })
        time = completion
    return completed
