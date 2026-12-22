"""Household observations. No device identity, router authority or external probes."""
from contextlib import closing
from datetime import date, timedelta
import http.client
import json
import logging
from pathlib import Path
import sqlite3
import statistics
import threading
import time

NAMES = ("WAN1", "WAN2")
QUIET = "home_call_until"
SIZE = 2 * 1024 * 1024


def quality(row):
    """Current indicative call quality. Missing measurements are never a pass."""
    passes, total = row.get("web_passes"), row.get("web_total")
    if passes is None or not total:
        return "Waiting"
    if passes != total or row.get("reason") != "Internet reachable":
        return "Check line"
    values = [row.get(k) for k in ("loss_pct", "jitter_ms", "rtt_ms")]
    if any(type(x) not in (int, float) or not 0 <= x < 1e6 for x in values):
        return "Unrated"
    loss, jitter, delay = values
    if loss >= 3 or jitter >= 40 or delay >= 200:
        return "Unstable"
    if loss >= 1 or jitter >= 20 or delay >= 100:
        return "Variable"
    return "Steady"


def report(path, now):
    # Compare equal, completed minute buckets. A missing minute breaks a streak.
    end = int(now // 60) * 60
    start = end - 30 * 86400
    result = {w: dict(observed=0, offline=0, outages=0, longest=0, otherOffline=0,
                      bothOffline=0, incidents=[], loaded=None) for w in NAMES}
    previous = {w: 0 for w in NAMES}
    with closing(sqlite3.connect(path, timeout=3)) as db:
        for ts, a, b in db.execute("""
            SELECT ts, MAX(CASE WHEN wan='WAN1' THEN state END),
                       MAX(CASE WHEN wan='WAN2' THEN state END)
            FROM wan_minute WHERE ts>=? AND ts<? GROUP BY ts ORDER BY ts""", (start, end)):
            for wan, state, other in (("WAN1", a, b), ("WAN2", b, a)):
                if state not in ("OFFLINE", "BAD", "DEGRADED", "HEALTHY"):
                    continue
                item = result[wan]
                item["observed"] += 1
                if other == "OFFLINE" and state == "HEALTHY":
                    item["otherOffline"] += 1
                if state != "OFFLINE":
                    continue
                item["offline"] += 1
                item["bothOffline"] += int(other == "OFFLINE")
                if ts - previous[wan] != 60 or not item["incidents"]:
                    item["outages"] += 1
                    item["incidents"] = item["incidents"][-5:] + [dict(at=ts, minutes=0)]
                previous[wan] = ts
                incident = item["incidents"][-1]
                incident["minutes"] += 1
                item["longest"] = max(item["longest"], incident["minutes"])
        for name in NAMES:
            sample = db.execute("""SELECT ts,idle_ms,loaded_ms FROM speedtests
                WHERE wan=? AND ts>=? AND ts<=? AND COALESCE(error,'')=''
                AND idle_ms>=0 AND loaded_ms>=0 AND "trigger"='wired_pc'
                ORDER BY ts DESC LIMIT 1""", (name, start, now)).fetchone()
            if sample:
                result[name]["loaded"] = dict(at=sample[0], idle=sample[1], busy=sample[2])
        day = (date.fromtimestamp(now) - timedelta(days=1)).isoformat()
        counts = dict(db.execute("""SELECT kind, SUM(down+up) FROM usage_daily
            WHERE day=? AND seconds>0 AND kind IN ('device','wan') GROUP BY kind""", (day,)))
    return dict(at=end, lines=result, yesterday=dict(day=day, total=counts.get("wan"),
                                                    devices=counts.get("device")))


def local_sample(phone):
    """Small authenticated LAN-only upload from the phone. Include request overhead."""
    conn = http.client.HTTPSConnection(phone.host, phone.port, context=phone.context, timeout=6)
    try:
        conn.connect()
        start = time.monotonic()
        conn.request("GET", "/v1/local", headers={"Authorization": "Bearer " + phone.token})
        response = conn.getresponse()
        if response.status != 200 or response.getheader("Content-Length") != str(SIZE):
            raise ValueError("LAN sample unavailable")
        if len(response.read(SIZE)) != SIZE:
            raise ValueError("Incomplete LAN sample")
        return round(SIZE * 8 / max(0.001, time.monotonic() - start) / 1e6, 1)
    finally:
        conn.close()


class Home:
    def __init__(self, path, phone):
        self.path, self.phone = path, phone
        self.summary = {}
        self.local = json.loads(phone.store.get("home_local") or "[]")
        self.events = json.loads(phone.store.get("home_events") or "[]")
        self.previous = {}
        self.retry = self.next_report = 0

    def start(self):
        threading.Thread(target=self.run, daemon=True, name="home-observer").start()

    def run(self):
        while True:
            try:
                self.observe(time.time())
            except Exception:
                logging.getLogger(__name__).warning("Home observation delayed")
            time.sleep(60)

    def observe(self, now):
        if now >= self.next_report:
            self.summary = report(self.path, now)
            self.next_report = now + 900
        data = self.phone.bridge.data()
        for row in data["paths"]:
            wan, reason = row["name"], row["reason"]
            if wan not in NAMES or row.get("web_passes") is None:
                continue
            if self.previous.get(wan) != reason:
                self.events = (self.events + [dict(at=int(now), wan=wan, reason=reason,
                    passes=row["web_passes"], total=row["web_total"], rtt=row.get("rtt_ms"),
                    loss=row.get("loss_pct"))])[-32:]
                self.phone.store.set("home_events", json.dumps(self.events))
                self.previous[wan] = reason
        if now < self.retry or float(self.phone.store.get(QUIET) or 0) > now:
            return
        if data["pi_running"] or data["agent"].get("state") == "measuring" and data["agent"].get("connected"):
            return
        if any(max(p.get("down_mbps") or 0, p.get("up_mbps") or 0) > 10 for p in data["paths"]):
            return
        if not self.phone.lock.acquire(blocking=False):
            return
        try:
            value = local_sample(self.phone)
            self.local = [s for s in self.local if 0 <= now-s["at"] < 86400][-95:] + [
                dict(at=int(now), mbps=value)]
            self.phone.store.set("home_local", json.dumps(self.local))
            self.retry = now + 900
        except (OSError, ValueError, http.client.HTTPException):
            self.retry = now + 180
        finally:
            self.phone.lock.release()

    def snapshot(self, now):
        samples = [s for s in self.local if -5 <= now-s["at"] < 86400]
        previous = [s["mbps"] for s in samples[:-1]]
        baseline = round(statistics.median(previous), 1) if len(previous) >= 4 else None
        try:
            backup = Path("/var/lib/wancompass-health/home-backup.ok").stat().st_mtime
        except OSError:
            backup = None
        return dict(report=self.summary, local=samples[-1] if samples else None,
                    baseline=baseline, events=self.events[-12:], backup=backup,
                    quietUntil=float(self.phone.store.get(QUIET) or 0))
