import base64
import hashlib
import json
import tempfile
import threading
import time
import unittest
from datetime import date
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock

from netpulse.storage import sqlite, usage
from netpulse.web import app, tablet
from netpulse.web.phone import Phone, match_wan

MAC = "02-00-00-00-00-01"


class Tablet(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "test.db")
        sqlite.Storage(self.path).close()
        usage.UsageStore(self.path)
        self.board = app.StatusBoard()

    def test_calendar_bounds_and_evidence(self):
        with usage.connection(self.path) as db:
            for day, kind, amount in [
                ("2025-12-31", "device", 800), ("2026-01-31", "device", 500),
                ("2026-02-01", "device", 50), ("2026-02-02", "device", 20),
                ("2026-02-02", "device_dpi", 10), ("2026-02-02", "wan", 320),
                ("2026-02-03", "device", 1000)
            ]:
                db.execute("INSERT INTO usage_daily VALUES (?,?,?,?,?,3600,1,2,0)",
                           (kind, MAC if kind != "wan" else "WAN1", day, amount, 0))
        data = tablet.summarize(self.path, dict(devices=[], groups=[]), date(2026,2,2), False, [])
        item = data["devices"][0]
        self.assertEqual([item["partial"][k]["down"] for k in ("day","month","year")], [20,70,570])
        self.assertEqual(item["verified"]["day"]["down"], 10)
        self.assertEqual(data["wan"]["day"], 320)
        self.assertEqual(item["flags"], [])

    def test_review_and_anomaly(self):
        with usage.connection(self.path) as db:
            for day in range(1,5):
                db.execute("INSERT INTO usage_daily VALUES ('device',?,?,0,?,3600,1,2,0)",
                           (MAC, f"2026-02-0{day}", 600000000 if day == 4 else 100000))
        inv = dict(devices=[dict(mac=MAC,listed=True)], groups=[],ready=True, inventory_stale=False)
        def alerts():
            return tablet.summarize(self.path, inv, date(2026,2,4), False, [])["devices"][0]["flags"]
        self.assertEqual(len(alerts()),2)
        sqlite.KeyValueFile(self.path).set(tablet.PREFIX+MAC, "ours")
        self.assertTrue(alerts()[0].startswith("Unusual upload"))

    def test_wifi_offline_pc_and_preserved_success(self):
        phone = Phone.__new__(Phone)
        phone.store = sqlite.KeyValueFile(self.path)
        phone.lock = threading.Lock()
        sample = dict(at=int(time.time()), down=126, up=87, source="vivo_wifi", wan="unverified")
        phone._measure = Mock(return_value=({**sample, "private": "omit"}, 200))
        idle = dict(agent=dict(connected=False, state="measuring"), pi_running=False)
        self.assertEqual(phone.request(idle), (sample, 200))
        self.assertEqual(phone.request({**idle, "pi_running": True})[1], 409)
        for changed in ({"wan": "WAN1"}, {"at": 1}, {"down": -1}, {"up": float("nan")}):
            phone._measure.return_value = ({**sample, **changed}, 200)
            self.assertEqual(phone.request(idle)[1], 503)
        self.assertEqual(phone.snapshot()["sample"], sample)
        self.assertEqual(phone.snapshot()["paths"], {"WAN1":[],"WAN2":[]})
        self.assertFalse(phone.snapshot()["running"])

    def test_phone_verification_schedule_and_source_isolation(self):
        refs = {"WAN1":"1.1.1.1","WAN2":"8.8.8.8"}
        for other in (None, {}, {"WAN1":"1.1.1.1"}, dict(refs,WAN2="1.1.1.1"),
                      dict(refs,WAN2="9.9.9.9")):
            self.assertEqual(match_wan("1.1.1.1",refs,other),"unverified")
        self.assertEqual(match_wan("8.8.8.8",refs,refs),"WAN2")
        self.assertEqual(match_wan("1.1.1.1",refs,refs),"WAN1")
        self.assertEqual(match_wan(None,refs,refs),"unverified")
        phone = Phone.__new__(Phone)
        phone.store = sqlite.KeyValueFile(self.path)
        phone.lock = threading.Lock()
        phone.bridge = Mock()
        phone.bridge.verify.return_value = refs
        phone.bridge.data.return_value = dict(agent=dict(connected=False),pi_running=False,paths=[])
        now = int(time.time())
        phone.schedule = [time.strftime("%H:%M",time.localtime(now))]
        sample = dict(at=now-1,down=123,up=50,wan="unverified",source="vivo_wifi",egress=refs["WAN1"])
        phone._measure = Mock(return_value=(sample,200))
        phone.scheduled(now)
        phone.scheduled(now)
        phone._measure.assert_called_once()
        self.assertEqual(phone.snapshot()["paths"]["WAN1"][0]["down"],123)
        self.assertNotIn("egress",phone.store.get("phone_wifi_history"))
        phone._measure.return_value = (dict(sample,at=now,egress=None),200)
        phone.request(phone.bridge.data())
        snap = phone.snapshot()
        self.assertEqual(snap["sample"]["wan"],"unverified")
        self.assertEqual(len(snap["paths"]["WAN1"]),1)
        self.assertFalse(snap["paths"]["WAN2"])

    def test_group_concurrent_edit(self):
        g = tablet.edit_group(self.path, dict(name="Test",members=[MAC]),False)
        update = dict(id=g["id"],name="Changed",members=[],expected=g)
        updated = tablet.edit_group(self.path,update,False)
        with self.assertRaises(ValueError):
            tablet.edit_group(self.path,update,True)
        self.assertTrue(tablet.edit_group(self.path,dict(id=g["id"],expected=updated),True))

    def test_restricted_api_and_confirmation(self):
        auth = Path(self.path + ".auth")
        auth.write_text(json.dumps(dict(username="owner",salt="00",iterations=100,
            digest=hashlib.pbkdf2_hmac("sha256", b"demo", b"\0", 100).hex())))
        roles = {}
        for role in ("guest","family"):
            file = Path(self.path+"."+role)
            file.write_text(auth.read_text().replace("owner", role))
            roles[role] = str(file)
        server = ThreadingHTTPServer(("127.0.0.1",0),
            tablet.handler(self.board,self.path,str(auth),{"127.0.0.1"},roles))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        actions = Mock()
        actions.router.snap.raw = {"policy_routes_checked_at": time.time()-360, "policy_routes":[]}
        actions.router.refresh_control_status.return_value = False
        actions.state.return_value = {"actions":[]}
        actions.preview.return_value = {"token":"test"}
        actions.apply.return_value = {"applied":True}
        self.board.set_extra("action_control",actions)
        def request(path, body=None, login=True, origin=True, user="owner"):
            c = HTTPConnection(*server.server_address)
            headers = {"Content-Type":"application/json","X-WANCompass":"wired"}
            if login:
                headers["Authorization"] = "Basic "+base64.b64encode((user+":demo").encode()).decode()
            if origin:
                headers["Origin"] = "https://127.0.0.1:"+str(server.server_port)
            c.request("POST" if body is not None else "GET",path,
                      json.dumps(body) if body is not None else None,headers)
            res = c.getresponse()
            res.read()
            c.close()
            return res.status
        self.assertEqual(request("/api/panel", login=False),401)
        self.assertEqual(request("/api/panel"),200)
        self.assertEqual(request("/api/router/firmware/accept",{}),404)
        self.assertEqual(request("/api/review",{"mac":MAC,"status":"ours"},origin=False),403)
        self.assertEqual(request("/api/actions/preview",dict(macs=[MAC],action="pause")),409)
        actions.preview.assert_not_called()
        actions.router.refresh_control_status.assert_called_once()
        actions.router.snap.raw["policy_routes_checked_at"] = time.time()
        self.assertEqual(request("/api/actions/preview",dict(macs=[MAC],action="pause")),200)
        self.assertEqual(actions.preview.call_args.kwargs["management_ip"],"127.0.0.1")
        self.assertEqual(request("/api/actions/apply",dict(token="test")),409)
        actions.apply.assert_not_called()
        self.assertEqual(request("/api/actions/apply",dict(token="test",confirmed=True)),200)
        actions.apply.assert_called_once()
        runner = Mock()
        runner.request.return_value = ({"message":"queued"},202)
        runner.data.return_value = dict(agent={"connected":True,"lan":"private"},paths=[],
                                        tests=[],now=time.time(),pi_running=False)
        monitor = Mock()
        monitor.start_speedtest.return_value = None
        self.board.set_extra("speedtest",monitor)
        self.board.set_extra("wired",runner)
        self.assertEqual(request("/api/guest",user="guest"),200)
        self.assertEqual(request("/api/guest/call",{},user="guest"),403)
        self.assertEqual(request("/api/family/call",{},user="family"),200)
        self.assertGreater(int(sqlite.KeyValueFile(self.path).get("home_call_until")),time.time())
        self.assertEqual(request("/api/resume",{},user="owner"),200)
        self.assertEqual(sqlite.KeyValueFile(self.path).get("home_call_until"),"0")
        self.assertEqual(request("/api/guest/wifi",{},user="guest"),503)
        phone = Mock()
        phone.request.return_value = ({"down":100},200)
        self.board.set_extra("phone_wifi",phone)
        self.assertEqual(request("/api/guest/wifi",{},user="guest"),200)
        self.assertEqual(request("/api/wifi",{},user="guest"),401)
        self.assertEqual(request("/api/wifi",{},user="owner"),200)
        self.assertEqual(request("/api/guest/pi",{},user="guest"),202)
        self.assertEqual(request("/api/guest/pi",{},user="guest"),429)
        monitor.start_speedtest.assert_called_once_with("manual")
        self.assertEqual(request("/api/guest/wired",{},user="guest"),403)
        self.assertEqual(request("/api/family/wired",{},user="guest"),401)
        self.assertEqual(request("/api/family/wired",{},user="family"),202)
        self.assertEqual(request("/api/panel",user="family"),401)
        self.assertEqual(request("/api/actions/apply",dict(token="test",confirmed=True),user="guest"),401)
        actions.apply.assert_called_once()
