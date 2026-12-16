import re


def slugify(text):
    return "-".join(re.findall(r"[a-z0-9]+", text.lower()))


def word_count(text):
    return len(text.split())


ELLIPSIS = "…"


def truncate(text, n):
    if len(text) <= n:
        return text
    if n <= 0:
        return ""
    return text[: n - 1] + ELLIPSIS
