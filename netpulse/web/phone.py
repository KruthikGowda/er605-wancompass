"""Optional on-demand Wi-Fi sample, independent of the wired PC."""
import http.client
import ipaddress
import json
import logging
import ssl
import threading
import time

from netpulse.storage import sqlite


def match_wan(egress, before, after):
    """Do not infer a path from preference, speed, or just one reference."""
    try:
        if not isinstance(egress, str) or not ipaddress.IPv4Address(egress).is_global:
            return "unverified"
        refs = [before.get(name) for name in ("WAN1", "WAN2")]
        if not all(isinstance(ip, str) and ipaddress.IPv4Address(ip).is_global for ip in refs):
            return "unverified"
        if refs[0] != refs[1] and before == after and egress in refs:
            return ("WAN1", "WAN2")[refs.index(egress)]
    except (ValueError, AttributeError):
        pass
    return "unverified"


class Phone:
    bridge = None
    schedule = ()
    pair = None

    def __init__(self, path, config, bridge=None):
        self.bridge = bridge
        self.schedule = tuple(config.get("times", ()))
        self.store = sqlite.KeyValueFile(path)
        self.host = config["host"]
        self.port = int(config["port"])
        self.context = ssl.create_default_context(cafile=config["certificate"])
        self.token = config["token"]
        if len(self.token) < 32:
            raise ValueError("Separate Wi-Fi credential required")
        self.lock = threading.Lock()

    def snapshot(self):
        history = json.loads(self.store.get("phone_wifi_history") or "[]")
        last = history[-1] if history else json.loads(self.store.get("last_phone_wifi") or "null")
        recent = [r for r in history if -5 <= time.time()-r["at"] < 90*86400]
        paths = {wan: [r for r in recent if r["wan"] == wan][-30:] for wan in ("WAN1","WAN2")}
        return {"running": self.lock.locked(), "sample": last, "paths": paths, "times": self.schedule,
                "quietUntil": float(self.store.get("home_call_until") or 0),
                "pair": self.pair.state() if self.pair else None}

    def references(self):
        try:
            return self.bridge.verify() if self.bridge else {}
        except Exception:
            return {}

    def request(self, wired):
        if not self.lock.acquire(blocking=False):
            return {"error": "A Wi-Fi test is already running."}, 409
        try:
            return self.once(wired)
        finally:
            self.lock.release()

    def once(self, wired):
        try:
            if (wired["pi_running"] or wired["agent"].get("queued") or
                    wired["agent"].get("connected") and wired["agent"].get("state") == "measuring"):
                return {"error": "Wait for the current speed test to finish."}, 409
            before = self.references()
            sample, status = self._measure()
            if status == 429:
                return {"error": "Allow one minute between Wi-Fi tests and up to 24 in 24 hours."}, 429
            if (status != 200 or sample.get("source") != "vivo_wifi" or sample.get("wan") != "unverified"
                    or type(sample.get("at")) is not int or not -5 <= time.time()-sample["at"] < 90
                    or not all(type(sample.get(k)) in (int, float) and 0 < sample[k] <= 10000
                               for k in ("down", "up"))):
                raise ValueError("Invalid Wi-Fi result")
            clean = {k: sample[k] for k in ("at", "down", "up", "source", "wan")}
            if sample.get("egress") and before:
                clean["wan"] = match_wan(sample["egress"], before, self.references())
            history = json.loads(self.store.get("phone_wifi_history") or "[]")
            history = [s for s in history if 0 < clean["at"]-s["at"] < 90*86400]
            self.store.set("phone_wifi_history", json.dumps(history[-2159:]+[clean]))
            return clean, 200
        except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError):
            return {"error": "Vivo check failed. Check phone Wi-Fi and Internet. Previous result retained."}, 503
    def scheduled(self, now):
        slot = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
        if slot[-5:] not in self.schedule or self.store.get("phone_wifi_slot") == slot:
            return
        self.store.set("phone_wifi_slot", slot)
        if float(self.store.get("home_call_until") or 0) > now:
            return
        data = self.bridge.data()
        if any(max(p.get("down_mbps") or 0, p.get("up_mbps") or 0)>10 for p in data["paths"]):
            return
        if self.pair:
            self.pair.scheduled()
        else:
            self.request(data)

    def start(self):
        if self.pair:
            threading.Thread(target=self.pair.monitor, name="wifi-restore", daemon=True).start()
        if not self.schedule or not self.bridge:
            return
        def run():
            while True:
                time.sleep(20)
                try:
                    self.scheduled(time.time())
                except Exception:
                    logging.getLogger(__name__).warning("Scheduled phone test unavailable")
        threading.Thread(target=run, name="wifi-schedule", daemon=True).start()

    def check_peer(self):
        conn = http.client.HTTPSConnection(self.host, self.port, context=self.context, timeout=5)
        try:
            conn.connect()
        finally:
            conn.close()

    def _measure(self):
        conn = http.client.HTTPSConnection(self.host, self.port, context=self.context, timeout=26)
        try:
            conn.request("POST", "/v1/wifi", b"", {"Authorization": "Bearer " + self.token})
            response = conn.getresponse()
            return json.loads(response.read(2048)), response.status
        finally:
            conn.close()
