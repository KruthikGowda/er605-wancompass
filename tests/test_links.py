import tempfile
import datetime
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from monitoring.agent import Agent, link_metrics

from netpulse.router.links import Equipment, router_ports, switch_ports, probe
from netpulse.web import app
from netpulse.web.wired import Bridge
from netpulse.storage import sqlite
from netpulse.storage.link_history import record


class Links(unittest.TestCase):
    def setUp(self):
        self.rows = [{"port":str(i),"state":"connected","speed":"1000M","duplex":"Full",
                      "private":"A private field"} for i in range(1,6)]
        self.record = {"model":"ES208G","ts":100,
                       "ports":[{"port":i,"up":True,"mbps":1000,"duplex":"Full"} for i in range(1,9)]}

    def test_physical_ports(self):
        self.rows[-1].update(state="disconnected")
        self.rows[1].update(speed="100M",duplex="Half")
        self.rows[2].update(speed="auto")
        out = router_ports(list(reversed(self.rows)))
        self.assertEqual([p["mbps"] for p in out],[1000,100,None,1000,None])
        self.assertEqual(out[1]["duplex"],"half")
        self.assertNotIn("private",str(out))
        self.assertFalse(out[-1]["up"])
        self.assertEqual(router_ports(self.rows[1:]),[])
        self.rows[0]["port"]="2"
        self.assertEqual(router_ports(self.rows),[])

    def test_switch_rejects_ambiguous_or_stale_data(self):
        self.assertEqual(len(switch_ports(self.record,120)),8)
        self.assertEqual(switch_ports(self.record,251),[])
        self.assertEqual(switch_ports(self.record,99),[])
        for bad in ({"model":"other"},{"ports":self.record["ports"][1:]}):
            self.assertEqual(switch_ports({**self.record,**bad},110),[])
        for bad in ({"mbps":"Auto"},{"port":2},{"port":False},{"up":1}):
            ports = [{**self.record["ports"][0],**bad}]+self.record["ports"][1:]
            self.assertEqual(switch_ports({**self.record,"ports":ports},110),[])

    def test_isolate_equipment_identity(self):
        e = Equipment("unused",{"network":"192.0.2.0/24","ports":{"a":3,"b":3}})
        e.last={"checked":95,"devices":[{"key":"switch","state":"unconfirmed"}]}
        with patch("netpulse.router.links.read_object",return_value=self.record):
            current=e.snapshot(120)
            self.assertFalse(current["mapping"])
            self.assertFalse(current["switch_ports"])
            e.config["ports"]["b"]=4
            e.last["devices"][0]["state"]="reachable"
            current=e.snapshot(120)
            self.assertEqual(current["mapping"],{"a":3,"b":4})
            self.assertEqual(len(current["switch_ports"]),8)
            self.assertEqual(e.snapshot(240),{})

    def test_direct_router_and_archived_switch(self):
        e = Equipment("unused",{"network":"192.0.2.0/24","host":"ER605","ports":{"a":4,"b":5},
            "router_uplink":3,"switch_labels":{"1":"ER605","2":"private"},"switch_snapshot":self.record})
        e.last = {"checked":500,"devices":[{"key":"switch","state":"reachable"}]}
        with patch("netpulse.router.links.read_object",return_value={}):
            current = e.snapshot(510)
            self.assertEqual(current["mapping"],{"a":4,"b":5})
            self.assertEqual(current["router_uplink"],3)
            self.assertEqual(current["switch_labels"],{"1":"ER605"})
            self.assertEqual(current["historical_checked"],100)
            self.assertEqual(len(current["historical_ports"]),8)
            self.assertEqual(current["switch_ports"],[])
            e.config["router_uplink"]=4
            self.assertIsNone(e.snapshot(510)["router_uplink"])
            e.config["ports"]["a"]=1
            self.assertEqual(e.snapshot(510)["mapping"],{})

    def test_live_metrics_only(self):
        d={"now":335,"ethernet":{"checked":330,"router_checked":300,
           "devices":[{"key":"a","state":"partial","rtt":0.2,"suffix":234},
                      {"key":"b","state":"unconfirmed"}],
           "pi":{"temp_c":60},"historical_ports":self.record["ports"],
           "router_ports":router_ports(self.rows)}}
        out=link_metrics(d)
        self.assertEqual(out.count("wc_er605_link_mbps"),5)
        self.assertIn('wc_lan_replies_pct{device="Deco A"} 50',out)
        self.assertIn("wc_pi_temp_c 60",out)
        self.assertNotIn("Deco B",out)
        self.assertNotIn("234",out)
        self.assertEqual(link_metrics({**d,"now":1550}),"")

    def test_wired_budget_recovers_from_verified_results(self):
        a=Agent.__new__(Agent)
        a.state={"month":str(datetime.date.today())[:7],"spent":0}
        a.stack_check=a.next_attempt=float("inf")
        a.last="ready"
        a.ethernet_ok=True
        a.save=Mock()
        now=time.time()
        a.poll=Mock(return_value={"now":now,"agent":{"queued":False},
            "tests":[{"trigger":t,"ts":now-1,"wan":"WAN1"} for t in ("wired_pc","wired_pc_ookla")]})
        a.tick()
        self.assertEqual(a.state["spent"],640)
        a.state["spent"]=1280
        a.tick()
        self.assertEqual(a.state["spent"],1280)

    def test_rolling_history(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"main.sqlite"
            def sample(ts,state):
                return {"checked":ts,"devices":[{"key":"a","state":state}]}
            r={"ok":True,"checked_at":1000,"ethernet_ports":router_ports(self.rows)}
            record(path,sample(1000,"no_reply"),r)
            out=record(path,sample(1060,"reachable"),r)
            self.assertEqual(out["a"][-1],0)
            self.assertEqual(out["p4"][-1],1000)
            out=record(path,sample(2800,"partial"),r)
            self.assertEqual(out["a"][-2:],[0,50])
            self.assertEqual(out["p4"][-2:],[1000,None])
            out=record(path,sample(87460,"unconfirmed"),{})
            self.assertEqual(out["p4"],[None]*48)
            self.assertIsNone(out["a"][-1])
            self.assertEqual(out["a"][0],50)

    def test_opposite_mac_is_not_accepted(self):
        with patch("netpulse.router.links.subprocess.run") as run, patch.object(Path,"read_text") as arp:
            run.return_value.stdout="time=0.48 ms time=0.5 ms"
            arp.return_value="header\n192.0.2.12 0x1 0x2 02:00:00:00:00:01 * eth0"
            self.assertEqual(probe("192.0.2.12","02-00-00-00-00-02","eth0")["state"],"unconfirmed")
            self.assertEqual(probe("192.0.2.12","02-00-00-00-00-01","eth0")["state"],"reachable")

    def test_bridge_retains_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=str(Path(tmp)/"links.db")
            sqlite.Storage(db).close()
            sqlite.insert_speedtest(db,{"trigger":"pi_diagnostic","ts":100,"wan":"WAN2","down_mbps":151})
            b=app.StatusBoard()
            b.publish({"updated":110,"wans":[{"name":"WAN2"}],
                       "router":{"checked_at":100,"ok":True,"ethernet_ports":router_ports(self.rows)}})
            bridge=Bridge(b,db)
            with patch("netpulse.web.wired.time.time",return_value=110):
                result=bridge.data()
                self.assertEqual(result["paths"][0]["pi_test"]["down_mbps"],151)
                self.assertEqual(result["tests"],[])
                self.assertEqual(len(result["ethernet"]["router_ports"]),5)
            with patch("netpulse.web.wired.time.time",return_value=2400):
                self.assertEqual(bridge.data()["ethernet"],{})
            sqlite.insert_speedtest(db,{"trigger":"scheduled","ts":102,"wan":"WAN2","down_mbps":175})
            sqlite.insert_speedtest(db,{"trigger":"manual","ts":103,"wan":"WAN2","error":"timeout"})
            with patch("netpulse.web.wired.time.time",return_value=110):
                item=bridge.data()["paths"][0]
                self.assertEqual(item["pi_test"]["down_mbps"],175)
                self.assertEqual(item["pi_failed_at"],103)
