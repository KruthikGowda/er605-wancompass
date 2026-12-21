from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
import threading
from unittest.mock import Mock, patch
from netpulse.web.home import Home, report, quality
from netpulse.web.phone import Phone
from netpulse.main import Monitor
from tools.homepanel import recovery


class ObserverTests(unittest.TestCase):
    def test_gaps_split_outages_and_unknown_is_not_availability(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"sample.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE wan_minute(ts,wan,state);
                    CREATE TABLE speedtests(wan,ts,idle_ms,loaded_ms,error,"trigger");
                    CREATE TABLE usage_daily(kind,day,seconds,down,up);
                    INSERT INTO wan_minute VALUES
                    (60,'WAN1','OFFLINE'), (120,'WAN1','OFFLINE'),(240,'WAN1','OFFLINE'),
                    (300,'WAN1','UNKNOWN'),(360,'WAN1','HEALTHY'),
                    (60,'WAN2','HEALTHY'),(120,'WAN2','OFFLINE'),(240,'WAN2','BAD');
                    INSERT INTO speedtests VALUES('WAN2',360,10,25,'','wired_pc');
                """)
            result = report(path, 420)["lines"]
            first = result["WAN1"]
            self.assertEqual([first[k] for k in ("observed","offline","longest","outages","bothOffline")],
                             [4,3,2,2,1])
            self.assertEqual(result["WAN2"]["otherOffline"], 1)
            self.assertEqual(result["WAN2"]["loaded"]["busy"], 25)
            self.assertIsNone(first["loaded"])

    def test_call_mode_skips_scheduled_transfers_without_queuing_retry(self):
        phone = Phone.__new__(Phone)
        phone.store = Mock()
        phone.store.get.side_effect = lambda k: "2000" if k == "home_call_until" else None
        phone.bridge = Mock()
        with patch("netpulse.web.phone.time.strftime", return_value="2026-01-01 07:00"):
            phone.schedule = ("07:00",)
            phone.scheduled(1000)
        phone.bridge.data.assert_not_called()
        phone.store.set.assert_called_once_with("phone_wifi_slot", "2026-01-01 07:00")
        mon = Mock()
        mon.cfg.speedtest.times = ["07:00"]
        mon.storage.get_value.side_effect = phone.store.get.side_effect
        with patch("netpulse.main.time.localtime", return_value=Mock(tm_hour=7, tm_min=0)), \
                patch("netpulse.main.time.strftime", return_value="2026-01-01"):
            Monitor.maybe_run_scheduled_speedtest(mon, 1000)
        mon.start_speedtest.assert_not_called()

    def test_lan_probe_baseline_expiration_and_exclusion(self):
        phone = Mock()
        phone.store.get.return_value = None
        phone.lock = threading.Lock()
        phone.bridge.data.return_value = dict(pi_running=False, agent={}, paths=[])
        home = Home("example.db", phone)
        home.next_report = 100000
        with patch("netpulse.web.home.local_sample", return_value=80) as probe:
            for t in range(900, 5400, 900):
                home.observe(t)
                home.observe(t+10)
            self.assertEqual(probe.call_count, 5)
            self.assertEqual(home.snapshot(5000)["baseline"], 80)
            self.assertIsNone(home.snapshot(95000)["local"])
            phone.bridge.data.return_value["pi_running"] = True
            home.observe(5600)
            self.assertEqual(probe.call_count, 5)

    def test_backup_retention_is_per_source(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(recovery, "DEST", Path(folder)):
            marker = Path(folder)/"other.txt"
            marker.write_text("retain")
            for day in range(1, 10):
                with patch("tools.homepanel.recovery.time.strftime", return_value=f"-2026-01-{day:02}.cms"):
                    recovery.save("pi", b"sealed")
                    recovery.save("vivo", b"sealed")
            self.assertEqual(len(list(Path(folder).glob("*.cms"))), 14)
            self.assertTrue(marker.exists())
            self.assertFalse((Path(folder)/"pi-2026-01-01.cms").exists())

    def test_no_green_without_checks(self):
        row = dict(web_passes=2, web_total=2, reason="Internet reachable",
                   jitter_ms=5, rtt_ms=15, loss_pct=0)
        self.assertEqual(quality(row), "Steady")
        self.assertEqual(quality(dict(row, web_passes=1)), "Check line")
        self.assertEqual(quality(dict(row, jitter_ms=None)), "Unrated")
        self.assertEqual(quality(dict(row, loss_pct=4)), "Unstable")
        self.assertEqual(quality({}), "Waiting")
