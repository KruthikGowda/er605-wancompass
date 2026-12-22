"""Wired dashboard and local SSH bridge. No router writes or HTTP result uploads."""
from __future__ import annotations

import concurrent.futures
import ipaddress
import json
import math
import os
from pathlib import Path
import socket
import socketserver
import struct
import sys
import threading
import time

from netpulse.storage import sqlite
from netpulse.router import links
from netpulse.speedtest import trace, origin_asns
from netpulse.web.cloud import dashboard_link

SOCKET = "/run/wancompass-wired/agent.sock"
NAMES = ("WAN1", "WAN2")
STATES = ("ready", "measuring", "busy", "no_route", "budget", "failed", "done", "offline",
          "stale", "unverified", "partial", "no_ethernet")


def fresh(stamp, now, ttl):
    return type(stamp) in (int, float) and 0 <= now - stamp <= ttl


def valid_number(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 10000


def path_status(row, router, now):
    name = row["name"]
    link = (router.get("links") or {}).get(name) or {}
    current = router.get("ok") and fresh(router.get("checked_at"), now, router.get("links_max_age_seconds") or 600)
    c = row.get("connectivity") or {}
    checks = c.get("web_checks") if fresh(c.get("checked_at"), now, 180) else None
    passed = sum(bool(x.get("ok")) for x in checks) if checks else None
    reason = "Waiting for fresh web checks"
    if current and link.get("interface_up") is False:
        reason = ("PPPoE authentication failed repeatedly · verify the ISP account"
                  if name in router.get("pppoe_auth_failures", [])
                  else "WAN session down · check modem, ISP login and port")
    elif current and link and not link.get("ip"):
        reason = "No WAN address · check ISP lease or login"
    elif current and link.get("up") is False:
        reason = "ER605 marks this route offline · check online detection"
    elif checks:
        reason = {"ONLINE": "Internet reachable", "DNS_FAILURE": "DNS lookup failed",
                  "PARTIAL": "Only some destinations responded",
                  "RESTRICTED": "Possible ISP restriction",
                  "NO_INTERNET": "Web requests failed · check ISP and routing"}.get(
                      c.get("internet_state"), "Internet access unconfirmed")
    good = bool(current and link.get("up") is True and link.get("interface_up") is not False
                and link.get("ip") and checks and passed == len(checks) and c.get("internet_state") == "ONLINE")
    return {"name": name, "reason": reason, "web_passes": passed, "web_total": len(checks or []),
            "eligible": good, "router_online": link.get("up") if current else None,
            **{k: row.get(k) for k in ("loss_pct", "rtt_ms", "jitter_ms")}}


class Bridge:
    def __init__(self, board, path):
        self.board, self.path = board, path
        self.lock = threading.RLock()
        self.pending = self.seen = self.requested = 0
        self.info = {}

    def request(self):
        now = time.time()
        with self.lock:
            phone = self.board.get_extra("phone_wifi")
            if phone and phone.lock.locked():
                return {"error": "Wait for the Vivo test to finish."}, 409
            if not fresh(self.seen, now, 90):
                return {"error": "Wired PC offline. Start the desktop agent."}, 409
            if self.info.get("state") == "measuring" or fresh(self.requested, now, 300):
                return {"error": "A test is running or cooling down. Allow five minutes."}, 409
            self.pending = self.requested = now
            return {"message": "Queued for the wired PC. Checking links and background traffic."}, 202

    def data(self):
        now = time.time()
        snap = self.board.get()
        router = snap.get("router") or {}
        mon = self.board.get_extra("speedtest")
        collector = self.board.get_extra("usage_collector")
        usage = collector.snapshot(hours=.25) if collector else {}
        rates = {x["wan"]: x for x in usage.get("wans", [])}
        paths = []
        for row in snap.get("wans", []):
            if row["name"] not in NAMES:
                continue
            name = row["name"]
            item = path_status(row if fresh(snap.get("updated"), now, 45) else {"name": name}, router, now)
            rate = rates.get(name, {})
            if rate.get("available"):
                for key in ("down_mbps", "up_mbps"):
                    item[key] = rate.get(key)
            daily = rate.get("daily", {})
            if daily.get("observed_seconds"):
                item.update({key: daily[key] for key in ("down_bytes", "up_bytes")})
            cfg = getattr(mon, "labels", {}).get(name)
            item.update(plan=getattr(cfg, "plan_mbps", 0), label=row.get("label") or name)
            paths.append(item)
        tests = sqlite.speedtests(self.path, int(now-90*86400))
        history = [dict((k, r[k]) for k in ("wan", "ts", "down_mbps", "up_mbps", "idle_ms", "loaded_ms", "trigger"))
                   for r in tests
                   if r["trigger"] in ("wired_pc", "wired_pc_ookla") and not r["error"]]
        for item in paths:
            diagnostics = [r for r in reversed(tests) if r["wan"] == item["name"]
                           and r["trigger"] in ("manual", "scheduled", "pi_diagnostic")
                           and r["ts"] <= now + 5]
            item["pi_history"] = [{k:r[k] for k in ("ts","down_mbps","up_mbps")}
                                  for r in diagnostics if not r["error"]][:30][::-1]
            latest = next((r for r in diagnostics if not r["error"]), None)
            if diagnostics and diagnostics[0]["error"]:
                item["pi_failed_at"] = diagnostics[0]["ts"]
            if latest:
                item["pi_test"] = {k:latest[k] for k in ("ts","down_mbps","up_mbps")}
        with self.lock:
            agent = {**self.info, "connected": fresh(self.seen, now, 90), "seen": self.seen,
                     "queued": fresh(self.pending, now, 90)}
        stats = {k: router[k] for k in ("cpu_pct","mem_pct") if router.get(k) is not None
                 and router.get("ok") and fresh(router.get("checked_at"), now, router.get("links_max_age_seconds") or 600)}
        equipment = self.board.get_extra("link_equipment")
        links_data = equipment.snapshot(now) if equipment else {}
        if router.get("ok") and fresh(router.get("checked_at"), now, router.get("links_max_age_seconds") or 600):
            links_data.update(router_ports=router.get("ethernet_ports", []),router_checked=router.get("checked_at"))
        phone = self.board.get_extra("phone_wifi")
        return {"agent": agent, "now": now, "paths": paths, "tests": history[-180:], "router": stats,
                "phone": phone.snapshot() if phone else None,
                "router_profile": snap.get("router_profile"),
                "ethernet": links_data, "cloud":dashboard_link(),
                "pi_running": bool(getattr(getattr(mon, "tester", None), "running", False))}

    def verify(self):
        # Transient egress addresses travel only inside SSH, never to the web UI or metrics.
        mon = self.board.get_extra("speedtest")
        def probe(w):
            try:
                if not w.source_ip:
                    return None
                addr = ipaddress.IPv4Address(trace(w.source_ip, 4)["ip"])
                if w.expected_asns:
                    allowed = {str(s).upper().removeprefix("AS") for s in w.expected_asns}
                    if not allowed.intersection(origin_asns(str(addr), w.source_ip, 5)):
                        return None
                return str(addr) if addr.is_global else None
            except Exception:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {name: pool.submit(probe, w) for name, w in mon.labels.items() if name in NAMES}
            return {name: job.result() for name, job in jobs.items()}

    def exchange(self, msg):
        if msg.get("op") == "verify":
            return self.verify()
        if msg.get("op") == "result":
            r = msg["result"]
            now = time.time()
            if not (r["wan"] in NAMES and r["verified"] is True and fresh(r["ts"], now, 600)
                    and all(valid_number(r[k]) and 0 < r[k] <= 1100 for k in ("down_mbps","up_mbps"))
                    and all(r[k] is None or valid_number(r[k]) for k in ("idle_ms","loaded_ms"))
                    and r["bytes_down"] == 384000000 and r["bytes_up"] == 256000000):
                raise ValueError("Bad measurement")
            clean = {k: r[k] for k in ("ts","wan","down_mbps","up_mbps","idle_ms","loaded_ms","bytes_down","bytes_up")}
            with self.lock:
                duplicate = any(row["wan"] == r["wan"] and row["trigger"] == "wired_pc" and row["ts"] == int(r["ts"])
                                for row in sqlite.speedtests(self.path, int(r["ts"])))
                if not duplicate:
                    sqlite.insert_speedtest(self.path, {**clean, "trigger":"wired_pc"})
            return {"accepted": True}
        if msg.get("op") != "poll" or msg.get("state") not in STATES:
            raise ValueError("Bad request")
        addr = ipaddress.IPv4Address(msg["lan"])
        if not addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            raise ValueError("Private LAN required")
        with self.lock:
            self.seen = time.time()
            self.info = {"state": msg["state"], "lan": str(addr), "spent_mb": int(msg["spent_mb"]),
                         "ethernet_ok": msg.get("ethernet_ok") if type(msg.get("ethernet_ok")) is bool else None,
                         "budget_mb": int(msg["budget_mb"]), "lan_ready": msg.get("lan_ready") is True,
                         "grafana_ready": msg.get("grafana_ready") is True,
                         "outcomes": {k:v for k,v in msg.get("outcomes", {}).items() if k in NAMES and v in STATES}}
            data = self.data()
            self.pending = 0
        return data


def attach(board, path):
    links.attach(board,path)
    from netpulse.web import cloud
    bridge = Bridge(board, path)
    board.set_extra("wired", bridge)
    cloud.attach(board, bridge)
    uid = os.environ.get("WANCOMPASS_WIRED_UID")
    if not uid or not hasattr(socket, "SO_PEERCRED"):
        return

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            peer = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            if struct.unpack("3i", peer)[1] != int(uid):
                return
            self.request.settimeout(10)
            try:
                result = bridge.exchange(json.loads(self.rfile.readline(8192)))
                self.wfile.write(json.dumps(result, allow_nan=False).encode()+b"\n")
            except Exception:
                self.wfile.write(b'{"error":"Exchange failed"}\n')

    Path(SOCKET).unlink(missing_ok=True)
    server = socketserver.ThreadingUnixStreamServer(SOCKET, Handler)
    os.chmod(SOCKET, 0o666)  # peer UID enforced above, including on local connections
    threading.Thread(target=server.serve_forever, name="wired", daemon=True).start()


if __name__ == "__main__":
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(25)
        sock.connect(SOCKET)
        sock.sendall(sys.stdin.buffer.readline(8192).strip()+b"\n")
        sys.stdout.buffer.write(sock.makefile("rb").readline(262144))
