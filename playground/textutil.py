import re


def slugify(text):
    return "-".join(re.findall(r"[a-z0-9_\u4e00-\u9fff]+", text.lower()))


def word_count(text):
    return len(re.findall(r"[^\s-]+", text))


def truncate(text, n):
    if len(text) <= n:
        return text
    if n <= 0:
        return ""
    return text[: n - 1] + "…"


def capitalize_words(text):
    return re.sub(r"\S+", lambda m: m.group()[0].upper() + m.group()[1:].lower(), text)
