import re


def slugify(text):
    return "-".join(re.findall(r"[a-z0-9\u4e00-\u9fff]+", text.lower()))


def word_count(text):
    return len(text.split())
