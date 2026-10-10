def detect_deadlock(available, allocation, request):
    """
    Deadlock detection algorithm.
    Returns whether a deadlock exists and the processes involved.
    """
    n = len(allocation)
    m = len(available)
    work = available[:]
    finish = [False] * n

    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not finish[i] and all(request[i][j] <= work[j] for j in range(m)):
                for j in range(m):
                    work[j] += allocation[i][j]
                finish[i] = True
                progress = True

    deadlocked = [i for i, done in enumerate(finish) if not done]
    return len(deadlocked) > 0, deadlocked
