"""One lock per base under refs/plyline/lock/: whoever holds it is the only one merging into that base"""
import secrets
import threading
import time

from .git import Git, Push
from .tasks import LOCKS


class Lock:
    def __init__(self, git: Git, base, branch, turn):
        self.git, self.branch, self.turn = git, branch, turn
        self.ref = f"{LOCKS}{base}"
        self.sha = None
        self.lost = threading.Event()
        self._seen = None  # (someone else's lock sha, when this process first saw it)
        self._stop = threading.Event()
        self._beat = None

    def _note(self, parent=None):
        # A fresh token makes every lock commit unique, so a renewal always changes the sha others watch
        return self.git.note(f"lock: {self.branch} {secrets.token_hex(4)}", parent=parent)

    def acquire(self, held):
        """True once the lock is ours; held is the lock's sha as just read. Pushes nothing while someone else holds it
        and keeps renewing it."""
        if held is not None:
            # Clocks differ between machines, so a holder counts as gone only when its sha stays the same
            # for `turn` seconds on this machine's own monotonic clock
            if self._seen is None or self._seen[0] != held:
                self._seen = (held, time.monotonic())
            if time.monotonic() - self._seen[1] <= self.turn:
                return False
        mine = self._note()
        # Free: it must still be free. Gone: it must still be the lock just read. Of several takers only one wins.
        if self.git.push(f"{mine}:{self.ref}", leases=[(self.ref, held)]) is not Push.OK:
            return False
        self.sha = mine
        self.lost.clear()
        self._start_heartbeat()
        return True

    def _start_heartbeat(self):
        self._stop.clear()
        self._beat = threading.Thread(target=self._heartbeat, daemon=True)
        self._beat.start()

    def _heartbeat(self):
        while not self._stop.wait(self.turn / 4):
            renewed = self._note(parent=self.sha)
            pushed = self.git.push(f"{renewed}:{self.ref}", leases=[(self.ref, self.sha)])
            if pushed is Push.OK:
                self.sha = renewed
            elif pushed is Push.REJECTED:
                self.lost.set()
                return
            # FAILED: the remote is out of reach for now; try again on the next beat

    def stop_heartbeat(self):
        self._stop.set()
        if self._beat is not None:
            self._beat.join()
            self._beat = None

    def release(self):
        """Gives the lock up if it is still ours"""
        self.stop_heartbeat()
        if self.sha is not None and not self.lost.is_set():
            self.git.push(f":{self.ref}", leases=[(self.ref, self.sha)])
        self.sha = None
