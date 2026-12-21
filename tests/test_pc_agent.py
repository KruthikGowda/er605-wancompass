import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from monitoring.agent import Agent,metrics
from netpulse.storage.sqlite import Storage
from netpulse.web.app import StatusBoard
from netpulse.web.wired import Bridge


class PcAgent(unittest.TestCase):
    def test_address_refresh_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/".env").write_text("WIRED_IPV4=192.0.2.10\n")
            a=Agent.__new__(Agent)
            a.source="192.0.2.10";a.last="no_ethernet"
            a.outcomes={"WAN1":"no_ethernet"};a.next_attempt=100
            with patch("monitoring.agent.ROOT",root),patch("monitoring.agent.ethernet",return_value="192.0.2.20"),patch("monitoring.agent.run") as run:
                a.refresh_ethernet()
                self.assertTrue(a.ethernet_ok)
                self.assertEqual(a.source,"192.0.2.20")
                self.assertEqual(a.last,"ready")
                self.assertEqual(a.outcomes,{})
                self.assertIn("192.0.2.20",(root/".env").read_text())
                run.assert_called_once()
                run.reset_mock()
                a.refresh_ethernet()
                run.assert_not_called()
            with patch("monitoring.agent.ROOT",root),patch("monitoring.agent.ethernet",side_effect=RuntimeError):
                a.refresh_ethernet()
                self.assertFalse(a.ethernet_ok)

    def test_bridge_expiry_and_pc_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/"main.db");Storage(path).close()
            b=Bridge(StatusBoard(),path)
            poll={"op":"poll","state":"ready","lan":"192.0.2.20","spent_mb":640,"budget_mb":48000,"ethernet_ok":True}
            with patch("netpulse.web.wired.time.time",return_value=1000):
                data=b.exchange(poll)
                self.assertTrue(data["agent"]["connected"])
                self.assertTrue(data["agent"]["ethernet_ok"])
                self.assertIn("wc_wired_pc_connected 1",metrics(data))
            with patch("netpulse.web.wired.time.time",return_value=1091):
                data=b.data()
                self.assertFalse(data["agent"]["connected"])
                self.assertIn("wc_wired_pc_connected 0",metrics(data))
                self.assertNotIn("wc_wired_pc_ethernet_ready",metrics(data))
