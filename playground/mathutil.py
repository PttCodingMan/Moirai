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
    return min(counts, key=lambda n: (-counts[n], n))


def clamp(x, lo, hi):
    return max(lo, min(x, hi))


def sign(x):
    return (x > 0) - (x < 0)


def cube(x):
    return x ** 3
