import http.client
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from netpulse.web.app import StatusBoard
from netpulse.web.cloud import create_server, dashboard_link
from netpulse.web.wired import Bridge
from netpulse.storage.sqlite import Storage
from monitoring.provision import dashboard


class CloudMetrics(unittest.TestCase):
    def test_dashboard_url_validation(self):
        import json
        with patch("netpulse.web.cloud.Path.read_text") as read:
            read.return_value=json.dumps({"dashboard_url":"https://example.grafana.net/d/home/network","active":True})
            self.assertTrue(dashboard_link()["active"])
            for url in ("http://example.grafana.net/d/home", "https://grafana.net.evil.test/d/home",
                        "https://user:secret@example.grafana.net/d/home","https://example.grafana.net/d/home?token=private"):
                read.return_value=json.dumps({"dashboard_url":url,"active":True})
                self.assertEqual(dashboard_link(),{})

    def test_loopback_metrics_with_desktop_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/"test.db")
            Storage(path).close()
            board=StatusBoard()
            board.publish({"updated":time.time(),"wans":[{"name":"WAN1","rtt_ms":12,
                "private":"device-secret"}]})
            bridge=Bridge(board,path)
            self.assertFalse(bridge.data()["agent"]["connected"])
            server=create_server(board,bridge,0)
            self.assertEqual(server.server_address[0],"127.0.0.1")
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                conn=http.client.HTTPConnection(*server.server_address,timeout=3)
                conn.request("GET","/metrics")
                res=conn.getresponse()
                body=res.read().decode()
                self.assertEqual(res.status,200)
                self.assertIn("wc_monitor_export_ok 1",body)
                self.assertIn('wc_rtt_ms{wan="WAN1"} 12',body)
                self.assertNotIn("device-secret",body)
                board.publish({"updated":time.time()-46,"wans":[]})
                conn.request("GET","/metrics")
                self.assertEqual(conn.getresponse().read().decode(),"wc_monitor_export_ok 0\n")
                conn.request("GET","/api/wired")
                self.assertEqual(conn.getresponse().status,404)
                conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_cloud_dashboard_and_local_dashboard(self):
        d=dashboard("cloud-metrics",True)
        self.assertEqual(d["uid"],"wancompass-pi")
        self.assertTrue(d["editable"])
        self.assertEqual(len(d["panels"]),27)
        self.assertIn("wc_wifi_test_down_mbps",str(d["panels"]))
        for p in d["panels"]:
            self.assertEqual(p["datasource"]["uid"],"cloud-metrics")
            for t in p["targets"]:
                self.assertEqual(t["datasource"]["uid"],"cloud-metrics")
                self.assertIn("wc_agent_seen_seconds",t["expr"])
        self.assertEqual(dashboard()["uid"],"home-wan")
        titles={panel["title"] for panel in d["panels"]}
        self.assertIn("ES208G  /  Negotiated link speed",titles)
        self.assertIn("ES208G  /  Port link state",titles)
