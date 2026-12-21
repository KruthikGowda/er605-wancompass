"""Optional on-demand Wi-Fi sample, independent of the wired PC."""
import http.client
import json
import ssl
import threading
import time

from netpulse.storage import sqlite


class Phone:
    def __init__(self, path, config):
        self.store = sqlite.KeyValueFile(path)
        self.host = config["host"]
        self.port = int(config["port"])
        self.context = ssl.create_default_context(cafile=config["certificate"])
        self.token = config["token"]
        if len(self.token) < 32:
            raise ValueError("Separate Wi-Fi credential required")
        self.lock = threading.Lock()

    def snapshot(self):
        return {"running": self.lock.locked(),
                "sample": json.loads(self.store.get("last_phone_wifi") or "null")}

    def request(self, wired):
        if not self.lock.acquire(blocking=False):
            return {"error": "A Wi-Fi test is already running."}, 409
        try:
            if (wired["pi_running"] or wired["agent"].get("queued") or
                    wired["agent"].get("connected") and wired["agent"].get("state") == "measuring"):
                return {"error": "Wait for the current speed test to finish."}, 409
            sample, status = self._measure()
            if status == 429:
                return {"error": "Allow one minute between Wi-Fi tests and up to 24 in 24 hours."}, 429
            if (status != 200 or sample.get("source") != "vivo_wifi" or sample.get("wan") != "unverified"
                    or type(sample.get("at")) is not int or not -5 <= time.time()-sample["at"] < 90
                    or not all(type(sample.get(k)) in (int, float) and 0 < sample[k] <= 10000
                               for k in ("down", "up"))):
                raise ValueError("Invalid Wi-Fi result")
            clean = {k: sample[k] for k in ("at", "down", "up", "source", "wan")}
            self.store.set("last_phone_wifi", json.dumps(clean))
            return clean, 200
        except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError):
            return {"error": "Vivo check failed. Check phone Wi-Fi and Internet. Previous result retained."}, 503
        finally:
            self.lock.release()

    def _measure(self):
        conn = http.client.HTTPSConnection(self.host, self.port, context=self.context, timeout=26)
        try:
            conn.request("POST", "/v1/wifi", b"", {"Authorization": "Bearer " + self.token})
            response = conn.getresponse()
            return json.loads(response.read(2048)), response.status
        finally:
            conn.close()
