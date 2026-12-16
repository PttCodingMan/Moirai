def chunk(items, size):
    if size <= 0:
        raise ValueError("chunk size must be positive")
    return [items[i:i + size] for i in range(0, len(items), size)]


def dedupe(items):
    return list(dict.fromkeys(items))


def flatten(items):
    return [x for item in items for x in (item if isinstance(item, list) else [item])]


def interleave(a, b):
    return [x for pair in zip(a, b) for x in pair]
