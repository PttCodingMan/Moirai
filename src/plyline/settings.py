"""Settings, read from git config so they look the same in every shell and stay out of the repo's files"""
import re
from typing import List, NamedTuple

from . import risk
from .git import Git

DEFAULTS = {
    "remote": "origin",
    "base": "plyline/beta",
    "every": "10",  # seconds between looks at a lock someone else holds
    "turn": "60",  # seconds a lock may go unrenewed before its holder counts as gone
    "stale": "3h",  # idle time after which list marks a task stalled
    "timeout": "90m",  # how long wait waits at most
}
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600}


def seconds(text):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smh]?)\s*", text)
    if not match:
        raise ValueError(f"not a duration: {text!r} (examples: 30, 90s, 10m, 3h)")
    return float(match.group(1)) * UNITS[match.group(2)]


class Settings(NamedTuple):
    remote: str
    base: str
    checks: List[str]
    risk_paths: List[str]
    every: float
    turn: float
    stale: float
    timeout: float


def load(git: Git):
    def value(name):
        return git.config(f"plyline.{name}", DEFAULTS[name])

    # Setting any risky path replaces the defaults, so a repo can also drop one of them
    risk_paths = git.config_all("plyline.riskPath") or risk.RISK_PATHS
    return Settings(value("remote"), value("base"), git.config_all("plyline.check"), risk_paths,
                    seconds(value("every")), seconds(value("turn")), seconds(value("stale")), seconds(value("timeout")))


def task_base(git: Git, branch, default):
    """The base a task merges into, as start recorded it for the branch"""
    return git.config(f"branch.{branch}.plyline-base", default)
