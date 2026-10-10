def bankers_algorithm(available, maximum, allocation):
    """
    Banker's safety algorithm.
    available: list of resource counts
    maximum: list of max matrices
    allocation: list of allocated matrices
    """
    n = len(allocation)
    m = len(available)
    need = [[maximum[i][j] - allocation[i][j] for j in range(m)] for i in range(n)]
    work = available[:]
    finish = [False] * n
    safe_sequence = []

    while len(safe_sequence) < n:
        found = False
        for i in range(n):
            if not finish[i] and all(need[i][j] <= work[j] for j in range(m)):
                for j in range(m):
                    work[j] += allocation[i][j]
                finish[i] = True
                safe_sequence.append(i)
                found = True
        if not found:
            break

    return {
        "safe": len(safe_sequence) == n,
        "safe_sequence": safe_sequence,
        "need": need
    }
