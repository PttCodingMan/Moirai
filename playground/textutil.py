import re


def slugify(text):
    return "-".join(re.findall(r"[a-z0-9_]+", text.lower()))


def word_count(text):
    return len(text.split())
