def mean(numbers):
    if not numbers:
        raise ValueError("mean of an empty list")
    return sum(numbers) / len(numbers)


def median(numbers):
    if not numbers:
        raise ValueError("median of an empty list")
    ordered = sorted(numbers)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def mode(numbers):
    if not numbers:
        raise ValueError("mode of an empty list")
    counts = {}
    for n in numbers:
        counts[n] = counts.get(n, 0) + 1
    best = max(counts.values())
    return min(n for n, c in counts.items() if c == best)


def clamp(x, lo, hi):
    if lo > hi:
        raise ValueError("clamp lower bound is greater than upper bound")
    return max(lo, min(x, hi))
