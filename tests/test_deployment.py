import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import deployment
from tools.homepanel.recovery import collector_files
from tools.publication_audit import audit


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_profiles_are_self_contained_and_loopback_only(self):
        passwords = set()
        for profile, port in (("home", 9186), ("vps", 19186)):
            dest = self.root / profile
            deployment.render(profile, dest)
            target = (dest / "prometheus.yml").read_text()
            self.assertIn(f'["127.0.0.1:{port}"]', target)
            compose = (dest / "compose.yml").read_text()
            self.assertEqual(compose.count("@sha256:"), 2)
            self.assertIn("--web.listen-address=127.0.0.1:9090", compose)
            self.assertIn('GF_SERVER_HTTP_ADDR: "127.0.0.1"', compose)
            self.assertIn('GF_AUTH_ANONYMOUS_ENABLED: "false"', compose)
            self.assertNotIn("ports:", compose)
            self.assertIn("http://127.0.0.1:9090", (dest / "datasource.yml").read_text())
            self.assertIn("path: /dashboards", (dest / "provider.yml").read_text())
            dashboard = json.loads((dest / "home.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(dashboard["panels"]), 24)
            for panel in dashboard["panels"]:
                self.assertEqual(panel["datasource"]["uid"], "wancompass")
            secret = dest / ".env"
            passwords.add(secret.read_text())
            if os.name == "posix":
                self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(passwords), 2)
        unit = (deployment.ROOT / "deploy/wancompass-tunnel.service").read_text()
        self.assertIn("-R 127.0.0.1:19186:127.0.0.1:9186", unit)
        self.assertIn("StrictHostKeyChecking=yes", unit)

    def test_never_overwrite_or_embed_credentials(self):
        for path in (self.root, deployment.ROOT / "generated"):
            with self.assertRaises(ValueError):
                deployment.render("home", path)
        self.assertFalse((self.root / ".env").exists())

    def test_check_requires_database_and_fresh_successful_scrape(self):
        with patch.object(deployment, "read_json", return_value={"database": "error"}):
            self.assertFalse(deployment.check())
        for rows in ([], [{}], [{}, {}]):
            data = {"status": "success", "data": {"result": rows}}
            with patch.object(deployment, "read_json", side_effect=[{"database": "ok"}, data]) as fetch:
                self.assertEqual(deployment.check(), len(rows) == 1)
                self.assertIn("wc_monitor_export_ok", fetch.call_args.args[1])
                self.assertIn("up%", fetch.call_args.args[1])

    def test_collector_requires_explicit_directory(self):
        self.assertEqual(list(collector_files(None)), [])
        with self.assertRaises(ValueError):
            list(collector_files("."))
        (self.root / "collector.py").touch()
        (self.root / "private.key").touch()
        self.assertEqual(list(collector_files(self.root)), [self.root / "collector.py"])

    def test_private_artifacts_rejected(self):
        names = ["settings.json", "backup.cms", "signing.jks", "private.pem", "owner.apk", ".env"]
        for name in names:
            (self.root / name).touch()
        self.assertEqual(len(audit(self.root, names)), len(names))
