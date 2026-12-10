"""Short-lived, revocable sessions for the browser dashboard."""

import secrets
import threading
import time


class BrowserSessions:
    idle_seconds = 30 * 60
    max_seconds = 12 * 60 * 60
    capacity = 128

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, tuple[float, float]] = {}

    def _expired(self, session, now):
        created, last_active = session
        return now - created >= self.max_seconds or now - last_active >= self.idle_seconds

    def create(self, previous=None):
        now = time.monotonic()
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions.pop(previous, None)
            self._sessions = {key: entry for key, entry in self._sessions.items()
                              if not self._expired(entry, now)}
            if len(self._sessions) >= self.capacity:
                oldest = min(self._sessions, key=lambda key: self._sessions[key][1])
                del self._sessions[oldest]
            self._sessions[token] = (now, now)
        return token

    def valid(self, token, *, touch=False):
        if not token:
            return False
        now = time.monotonic()
        with self._lock:
            entry = self._sessions.get(token)
            if entry is None:
                return False
            if self._expired(entry, now):
                del self._sessions[token]
                return False
            if touch:
                self._sessions[token] = (entry[0], now)
            return True

    def revoke(self, token):
        with self._lock:
            self._sessions.pop(token, None)
