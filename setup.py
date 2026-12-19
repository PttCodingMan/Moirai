"""Gives the package the README with links that work on PyPI; everything else is in pyproject.toml.

The README links to docs and images by relative paths, which work on GitHub on every branch but lead nowhere on
PyPI. The package's copy points them at the files as the release's tag has them, so each version's page on PyPI
shows the docs of that version.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "https://github.com/plyline-flow/Plyline"
RAW = "https://raw.githubusercontent.com/plyline-flow/Plyline"
IMAGES = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp")
# A Markdown link or image, or a link in an HTML attribute; code spans hold no such syntax around their URLs
LINK = re.compile(r'(\]\(|\b(?:src|srcset|href)=")([^)"\s]+)')
SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.I)
VERSION_LINE = re.compile(r'^VERSION = "([^"]*)"', re.M)


def pypi_readme(text, version):
    tag = f"v{version}"

    def absolute(found):
        target = found[2]
        if SCHEME.match(target):
            return found[0]
        path, _, fragment = target.partition("#")
        # PyPI gives headings no ids, so an anchor in the README goes to the README on GitHub
        path = path.removeprefix("./") or "README.md"
        if path.lower().endswith(IMAGES):
            url = f"{RAW}/{tag}/{path}"
        else:
            url = f"{REPO}/{'tree' if path.endswith('/') else 'blob'}/{tag}/{path}"
        return found[1] + url + (f"#{fragment}" if fragment else "")

    return LINK.sub(absolute, text)


if __name__ == "__main__":
    from setuptools import setup

    version = VERSION_LINE.search((ROOT / "src" / "plyline" / "__init__.py").read_text(encoding="utf-8"))[1]
    setup(long_description=pypi_readme((ROOT / "README.md").read_text(encoding="utf-8"), version),
          long_description_content_type="text/markdown")
