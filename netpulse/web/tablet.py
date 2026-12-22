"""Optional, authenticated LAN controller for the native home panel."""
from contextlib import closing
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
import json
import logging
import sqlite3
import ssl
import threading
import time
from urllib.parse import urlsplit

from netpulse.devices.identity import normalize_mac, display_name
from netpulse.storage import sqlite
from netpulse.router.control import MAX_ROUTER_AGE_SECONDS

CONFIG = Path("/etc/netpulse/tablet/settings.json")
PREFIX = "panel_review:"
GET = {"/api/devices/traffic", "/api/wired", "/api/actions", "/api/devices/paused"}
POST = {"/api/wired", "/api/speedtest", "/api/actions/preview", "/api/actions/apply",
        "/api/devices/label", "/api/device-groups/save", "/api/device-groups/delete"}


def summarize(path, inventory, today, verified, pauses):
    """Current calendar periods. Keep partial counters separate from verified ones."""
    start = today.replace(day=1, month=1)
    week = today - timedelta(days=7)
    items = {}
    with closing(sqlite3.connect(path, timeout=4)) as db:
        for mac, name, ip, first, last in db.execute(
                "SELECT mac,name,ip,first_seen,last_seen FROM known_devices"):
            items[mac] = dict(mac=mac, name=name, ip=ip, first_seen=first, last_seen=last)
        labels = dict(db.execute("SELECT mac,label FROM device_labels"))
        reviews = dict(db.execute("SELECT key,value FROM kv WHERE key LIKE 'panel_review:%'"))
        rows = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage_daily'").fetchone():
            rows = db.execute("""SELECT identity,day,kind,down,up,seconds FROM usage_daily
                WHERE kind IN ('device','device_dpi','wan') AND day BETWEEN ? AND ? AND seconds>0
                ORDER BY day""", (min(start, week).isoformat(), today.isoformat())).fetchall()
    for device in inventory["devices"]:
        mac = normalize_mac(device.get("mac"))
        if mac:
            items.setdefault(mac, {"mac": mac}).update(device)
    for group in inventory["groups"]:
        for mac in group["members"]:
            items.setdefault(mac, {"mac": mac})["group"] = group["name"]
    for record in pauses:
        mac = normalize_mac(record.get("mac"))
        if mac:
            items.setdefault(mac, {"mac": mac})["pause"] = record.get("status")
            items[mac]["pause_until"] = record.get("expires_at")
    history = {}
    wan_bytes = dict(day=0, month=0, year=0)
    periods = (("day", today), ("month", today.replace(day=1)), ("year", start))
    for mac, day, kind, down, up, seconds in rows:
        if kind == "wan":
            for key, since in periods:
                if day >= since.isoformat():
                    wan_bytes[key] += down + up
            continue
        if not normalize_mac(mac):
            continue
        items.setdefault(mac, {"mac": mac})
        if day < today.isoformat() and day >= week.isoformat() and seconds >= 3600:
            history.setdefault((mac, kind), []).append(up / seconds)
        if day < start.isoformat():
            continue
        # The collector writes each interval to exactly one kind. Never mix them.
        buckets = items[mac].setdefault("verified" if kind == "device_dpi" else "partial", {})
        for key, since in periods:
            if day >= since.isoformat():
                total = buckets.setdefault(key, dict(down=0, up=0, seconds=0, first=day, last=day))
                total["down"] += down
                total["up"] += up
                total["seconds"] += int(seconds)
                total["last"] = day
    fresh = inventory.get("ready") and inventory.get("inventory_stale") is False
    for mac, item in items.items():
        item["title"] = labels.get(mac) or display_name(item.get("name"), mac)
        item["review"] = reviews.get(PREFIX + mac, "unknown")
        flags = item["flags"] = []
        if item["review"] == "unknown" and item.get("listed") and fresh:
            flags.append("Check ownership")
        if item["review"] == "watch":
            flags.append("Marked for review")
        if fresh and item.get("np_rule_drift") and item.get("np_rule_stale") is False:
            flags.append("Router rule differs from saved choice")
        if fresh and item.get("listed") and item.get("first_seen") and 0 <= time.time()-item["first_seen"] < 86400:
            flags.append("First seen in the past 24 hours")
        mode = "verified" if verified else "partial"
        previous = sorted(history.get((mac, "device_dpi" if verified else "device"), []))
        current = item.get(mode, {}).get("day", {})
        if (len(previous) >= 3 and current.get("up", 0) >= 500_000_000
                and current["seconds"] >= 1800
                and current["up"] / current["seconds"] > 5 * previous[len(previous)//2]):
            flags.append("Unusual upload rate compared with previous days")
    return dict(devices=list(items.values()), groups=inventory["groups"], fresh=bool(fresh),
                date=today.isoformat(), capture=verified, wan=wan_bytes, updated=inventory.get("updated"))


def handler(board, path, auth_file, allowed, roles=None):
    from netpulse.web.app import make_handler, _read_auth_file, _password_matches, _AuthRateLimiter
    if not _read_auth_file(auth_file):
        raise ValueError("A separate operator login is required")
    base = make_handler(board, path, auth_file)
    refresh_lock = threading.Lock()
    test_lock = threading.Lock()
    credentials = {role: _read_auth_file(file) for role, file in (roles or {}).items()}
    limiter = _AuthRateLimiter()

    class Tablet(base):
        def speed_access(self, role, command):
            address = self.client_address[0] + role
            if role not in ("guest", "family") or not credentials.get(role):
                return self.send_error(404)
            if limiter.retry_after(address):
                return self._json({"error":"Wait before trying again."}, 429)
            if not _password_matches(self.headers.get("Authorization"), credentials[role]):
                limiter.failed(address)
                return self._json({"error":"Check your code."}, 401)
            limiter.succeeded(address)
            runner = board.get_extra("wired")
            if not runner:
                return self._json({"error":"Measurements are unavailable."}, 503)
            if command in ("call", "resume") and role == "family":
                return self.call_mode(command)
            if command == "read":
                data = runner.data()
                from netpulse.web.home import quality
                observer = board.get_extra("home_observer")
                home = observer.snapshot(data["now"]) if observer else {}
                for row in data["paths"]:
                    row["quality"] = quality(row)
                fields = ("connected","queued","state","outcomes","ethernet_ok")
                self.path = "/api/wired"
                return self._json(dict(agent={k:data["agent"].get(k) for k in fields},
                    phone=data.get("phone"), home=home,
                    paths=[{k:p.get(k) for k in ("name","reason","quality","web_passes","web_total","pi_test","pi_history","pi_failed_at","rtt_ms","jitter_ms","loss_pct","down_mbps","up_mbps","down_bytes","up_bytes")} for p in data["paths"]],
                    tests=data["tests"], now=data["now"], pi_running=data["pi_running"]))
            if command == "wifi":
                return self.wifi_test(runner)
            if command == "wired" and role == "family":
                return self._json(*runner.request())
            if command != "pi":
                return self.send_error(403)
            monitor = board.get_extra("speedtest")
            if not monitor:
                return self._json({"error":"Monitor unavailable."}, 503)
            with test_lock:
                store = sqlite.KeyValueFile(path)
                recent = [t for t in json.loads(store.get("shared_pi_checks") or "[]") if time.time()-t < 86400]
                if len(recent) >= 3 or (recent and time.time()-recent[-1] < 3600):
                    return self._json({"error":"Shared checks allow one per hour and three per 24 hours."}, 429)
                why = monitor.start_speedtest("manual")
                if why:
                    return self._json({"error":why}, 429)
                store.set("shared_pi_checks", json.dumps(recent + [time.time()]))
                return self._json({"started":True}, 202)

        def call_mode(self, command):
            from netpulse.web.home import QUIET
            if self.headers["Content-Length"] != "2" or self.rfile.read(2) != b"{}":
                return self.send_error(400)
            until = int(time.time()) + 2700 if command == "call" else 0
            sqlite.KeyValueFile(path).set(QUIET, str(until))
            return self._json({"until": until})

        def wifi_test(self, runner):
            phone = board.get_extra("phone_wifi")
            if not phone or not runner:
                return self._json({"error": "Vivo tests are not configured."}, 503)
            return self._json(*phone.request(runner.data()))

        def _permitted(self):
            return self.client_address[0] in allowed

        def do_GET(self):
            url = urlsplit(self.path)
            if not self._permitted():
                return self.send_error(403)
            if url.path in ("/api/guest", "/api/family"):
                return self.speed_access(url.path.split("/")[-1], "read")
            if url.path == "/api/panel":
                self.path = "/api/devices"
                self.panel = True
            elif url.path not in GET:
                return self.send_error(404)
            super().do_GET()

        def _json(self, obj, code=200):
            if getattr(self, "panel", False) and code == 200:
                collector = board.get_extra("usage_collector")
                capture = bool(collector and collector.snapshot().get("dpi", {}).get("capture_active"))
                pause = board.get_extra("pause_control")
                obj = summarize(path, obj, date.today(), capture, pause.records() if pause else [])
                actions = board.get_extra("action_control")
                obj["actions"] = actions.state()["actions"] if actions else []
            super()._json(obj, code)

        def do_POST(self):
            if not self._permitted():
                return self.send_error(403)
            if (self.headers.get("Origin") != "https://" + self.headers.get("Host", "")
                    or self.headers.get("X-WANCompass") != "wired"
                    or self.headers.get("Transfer-Encoding")
                    or len(self.headers.get_all("Content-Length", [])) != 1):
                return self.send_error(403)
            if self.path.startswith(("/api/guest/", "/api/family/")):
                parts = self.path.split("/")
                if len(parts) != 4 or parts[3] not in ("wired","pi","wifi","call","resume"):
                    return self.send_error(404)
                return self.speed_access(parts[2], parts[3])
            if self.path in ("/api/call", "/api/resume"):
                if self._authorized():
                    return self.call_mode(self.path.split("/")[-1])
                return
            if self.path == "/api/wifi":
                if self._authorized():
                    return self.wifi_test(board.get_extra("wired"))
                return
            if self.path in {"/api/device-groups/save", "/api/device-groups/delete", "/api/review",
                             "/api/wifi/preview", "/api/wifi/both"}:
                if not self._authorized():
                    return
                try:
                    size = int(self.headers["Content-Length"])
                    if not 1 <= size <= 32768:
                        raise ValueError()
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body, dict):
                        raise ValueError()
                    if self.path.startswith("/api/wifi/"):
                        phone = board.get_extra("phone_wifi")
                        if not phone or not phone.pair:
                            return self._json({"error":"Direct testing is not configured."}, 409)
                        peer = self.client_address[0]
                        if self.path.endswith("/preview"):
                            return self._json(*phone.pair.preview(peer))
                        return self._json(*phone.pair.launch(peer, body))
                    if self.path == "/api/review":
                        mac, status = normalize_mac(body.get("mac")), body.get("status")
                        if not mac or status not in ("ours", "guest", "unknown", "watch"):
                            raise ValueError()
                        sqlite.KeyValueFile(path).set(PREFIX + mac, status)
                        return self._json({"saved": True})
                    return self._json(edit_group(path, body, self.path.endswith("/delete")))
                except (TypeError, ValueError, OverflowError, sqlite3.IntegrityError):
                    return self._json({"error": "Check the name and membership. Refresh if the group changed."}, 409)
            if self.path not in POST:
                return self.send_error(404)
            if self.path == "/api/actions/preview":
                if not self._authorized():
                    return
                controller = board.get_extra("action_control")
                if controller and not refresh_routes(controller.router, refresh_lock):
                    return self._json({"error": "Could not refresh router rules. Wait for the next router check."}, 409)
            super().do_POST()

    return Tablet


def refresh_routes(router, lock):
    with lock:
        raw = router.snap.raw or {}
        checked = raw.get("policy_routes_checked_at")
        if (isinstance(raw.get("policy_routes"), list) and type(checked) in (int, float)
                and 0 <= time.time()-checked < MAX_ROUTER_AGE_SECONDS-10):
            return True
        return router.refresh_control_status()


def edit_group(path, body, delete):
    expected = body.get("expected")
    ident = body.get("id")
    if ident is not None or delete:
        if type(ident) is not int or not isinstance(expected, dict) or ident != expected.get("id"):
            raise ValueError()
    if delete:
        return {"deleted": sqlite.delete_device_group(path, ident, expected_snapshot=expected)}
    name, members = body.get("name"), body.get("members")
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or not name.isprintable()
            or not isinstance(members, list) or len(members) > 128):
        raise ValueError()
    normalized = [normalize_mac(mac) for mac in members]
    if not all(normalized) or len(set(normalized)) != len(normalized):
        raise ValueError()
    return sqlite.save_device_group(path, name.strip(), normalized, int(time.time()), ident,
                                    expected_snapshot=expected, preserve_smart_routing=True)


def attach(board, path):
    if not CONFIG.exists():
        return
    try:
        settings = json.loads(CONFIG.read_text())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(settings["cert"], settings["key"])
        cls = handler(board, path, settings["auth"], set(settings["clients"]), settings.get("roles"))

        class Server(ThreadingHTTPServer):
            def finish_request(self, request, address):
                if address[0] not in settings["clients"]:
                    return
                request.settimeout(12)
                with context.wrap_socket(request, server_side=True) as secure:
                    super().finish_request(secure, address)

            def handle_error(self, request, address):
                logging.getLogger(__name__).warning("Panel connection failed")

        server = Server((settings["bind"], settings["port"]), cls)
        threading.Thread(target=server.serve_forever, name="tablet", daemon=True).start()
        board.set_extra("tablet_server", server)
        if settings.get("phone"):
            from netpulse.web.phone import Phone
            phone = Phone(path, settings["phone"], board.get_extra("wired"))
            if settings["phone"].get("paired_mac"):
                from netpulse.web.phone_pair import Pair
                phone.pair = Pair(phone, board.get_extra("action_control"), settings["phone"]["paired_mac"])
            board.set_extra("phone_wifi", phone)
            phone.start()
            if settings.get("home_observer") is True:
                from netpulse.web.home import Home
                observer = Home(path, phone)
                board.set_extra("home_observer", observer)
                observer.start()
    except Exception:
        logging.getLogger(__name__).exception("Tablet controller unavailable")
