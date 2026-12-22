import http.client
import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from monitoring.agent import metrics, permitted, verified_route
from monitoring.provision import dashboard
from netpulse.router.watch import authentication_faults, parse_links
from netpulse.storage.sqlite import Storage
from netpulse.web import app
from netpulse.web.wired import Bridge, path_status
from tests.test_pause_http import PauseHttp as HTTPFixture


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = str(Path(tmp.name)/"data.db")
        Storage(self.path).close()
        self.board = app.StatusBoard()
        self.bridge = Bridge(self.board, self.path)

    def test_monitor_only_has_dashboard_without_pc_socket(self):
        from netpulse.web import wired
        with patch.dict("os.environ", {}, clear=True), patch.object(wired.links, "attach"), \
                patch("netpulse.web.cloud.attach"), patch.object(wired.Path, "unlink") as unlink:
            wired.attach(self.board, self.path)
            bridge = self.board.get_extra("wired")
            self.assertFalse(bridge.data()["agent"]["connected"])
            self.assertEqual(bridge.request()[1], 409)
            unlink.assert_not_called()

    def test_fault_group(self):
        now = time.time()
        def attempt(t):
            return [{"time": datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S"), "content": msg}
                    for msg in ["WAN1 PPPoE disconnected", "PPPoE authentication failed", "WAN1 LCP PAP"]]
        rows = attempt(now)+attempt(now-45)
        self.assertEqual(authentication_faults(rows, now), ["WAN1"])
        self.assertEqual(authentication_faults(rows, now+3600), [])
        rows[2]["content"] = "WAN2 LCP PAP"
        self.assertEqual(authentication_faults(rows, now), [])
        self.assertFalse(parse_links([], [{"interface":"WAN1","status":"disconnected"}], ["WAN1"])["WAN1"].up)

    def test_health(self):
        row = {"name":"WAN1", "connectivity":{"checked_at":100, "internet_state":"ONLINE","web_checks":[{"ok":True}]}}
        router = {"ok":True,"links":{"WAN1":{"up":True, "interface_up":True, "ip":"192.0.2.1"}},
                  "checked_at":100,"links_max_age_seconds":60}
        self.assertTrue(path_status(row, router, 102)["eligible"])
        self.assertFalse(path_status(row, router, 166)["eligible"])
        router["links"]["WAN1"]["interface_up"] = False
        router["pppoe_auth_failures"] = ["WAN1"]
        self.assertIn("authentication", path_status(row,router,110)["reason"])

    def test_publish_once(self):
        r = dict(wan="WAN2", verified=True, ts=int(time.time()), down_mbps=234, up_mbps=145,
                 idle_ms=7,loaded_ms=20,bytes_down=384000000,bytes_up=256000000)
        self.bridge.exchange(dict(op="result",result=r))
        self.bridge.exchange(dict(op="result",result=r))
        self.assertEqual(len(self.bridge.data()["tests"]),1)
        for delta in ({"verified":False}, {"ts":0},{"bytes_down":1},{"wan":"unknown"},{"down_mbps":float("nan")}):
            with self.assertRaises(ValueError):
                self.bridge.exchange(dict(op="result",result={**r,**delta}))

    def test_queue_once_and_cooldown(self):
        self.assertEqual(self.bridge.request()[1],409)
        poll = dict(op="poll",state="ready",lan="10.0.0.5",spent_mb=0,budget_mb=48000)
        self.bridge.exchange(poll)
        self.assertEqual(self.bridge.request()[1],202)
        self.assertTrue(self.bridge.exchange(poll)["agent"]["queued"])
        self.assertFalse(self.bridge.exchange(poll)["agent"]["queued"])
        self.assertEqual(self.bridge.request()[1],409)

    def test_guard(self):
        d = {"paths":[{"name":"WAN1","eligible":True,"up_mbps":0,"down_mbps":2}]}
        self.assertEqual(permitted(d,"WAN1",640),"ready")
        self.assertEqual(permitted(d,"WAN2",640),"offline")
        self.assertEqual(permitted(d,"WAN1",639),"budget")
        d["paths"][0]["up_mbps"]=13
        self.assertEqual(permitted(d,"WAN1",640),"busy")
        d["paths"][0]["up_mbps"]=None
        self.assertEqual(permitted(d,"WAN1",640),"stale")
        self.assertIsNone(verified_route({"WAN1":"abc","WAN2":"abc"},"WAN1"))

    def test_private_metrics(self):
        d = {"now":240,"paths":[{"name":"WAN1","label":"Private","rtt_ms":1.5,
            "down_mbps":None}],"tests":[]}
        body = metrics(d)
        self.assertNotIn("Private",body)
        self.assertNotIn("down_mbps",body)
        self.assertIn("wc_rtt_ms",body)
        self.assertNotIn("\r",body)
        self.assertTrue(all("wc_agent_seen_seconds" in q["expr"] for p in dashboard()["panels"] for q in p["targets"]))


class Http(unittest.TestCase):
    setUp = HTTPFixture.setUp
    request = HTTPFixture.request

    def test_authorization_and_post(self):
        self.assertEqual(self.request("GET","/api/wired",auth=False)[0],401)
        self.assertEqual(self.request("GET","/performance",auth=False)[0],401)
        self.assertEqual(self.request("GET","/performance")[0],200)
        status, data = self.request("GET", "/api/wired")
        self.assertEqual(status, 200)
        self.assertFalse(data["agent"]["connected"])
        self.board.set_extra("wired", None)
        self.assertEqual(self.request("GET","/api/wired")[0],503)
        self.assertEqual(self.request("POST","/api/wired",origin=False)[0],403)
        self.assertEqual(self.request("POST","/api/wired")[0],403)
        bridge=Bridge(self.board,self.db)
        bridge.seen=time.time()
        self.board.set_extra("wired", bridge)
        self.assertEqual(self.request("GET","/api/wired")[0],200)
        import base64
        conn=http.client.HTTPConnection(self.host,self.port,timeout=3)
        headers={"Origin":f"http://{self.host}:{self.port}","X-WANCompass":"wired",
                 "Authorization":"Basic "+base64.b64encode(b'owner:test-password').decode()}
        conn.request("POST","/api/wired",headers=headers)
        self.assertEqual(conn.getresponse().status,202)
        conn.close()


del HTTPFixture
