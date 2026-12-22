"""Offline checks for first-run setup. No real package, network or service operations."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from netpulse import config, main
from netpulse.router.profiles import PROFILES
from tools import setup


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.plan = setup.Plan("generic", "enp1s0", "192.0.2.2/24", "192.0.2.1", (
            setup.Line('Primary "A"', "192.0.2.10", 700),
            setup.Line("Secondary", "192.0.2.11", 0)))
        self.inventory = {"enp1s0": ["192.0.2.2/24", "192.0.2.10/24", "192.0.2.11/24"]}
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_every_profile_works_without_secrets(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                plan = replace(self.plan, profile=profile)
                cfg = config.parse(tomllib.loads(setup.render(plan)))
                self.assertEqual(cfg.router.profile, profile)
                self.assertEqual(cfg.web.host, "127.0.0.1")
                self.assertEqual(cfg.wans[0].label, 'Primary "A"')
                self.assertEqual(cfg.wans[0].plan_mbps, 700)
                self.assertFalse(cfg.telegram.enabled or cfg.router.enabled or cfg.router.controls_enabled)
                self.assertIsNone(main._make_router(cfg))

    def test_legacy_config_and_unknown_profile(self):
        raw = tomllib.loads(setup.render(self.plan))
        del raw["router"]["profile"]
        self.assertEqual(config.parse(raw).router.profile, "er605")
        raw["router"]["profile"] = "other-router"
        with self.assertRaisesRegex(ValueError, "Unknown router.profile"):
            config.parse(raw)

    def test_no_er605_features_or_login_on_other_profiles(self):
        for profile in set(PROFILES) - {"er605"}:
            with patch("builtins.open") as access:
                with self.assertRaisesRegex(ValueError, "ER605 access"):
                    config.load_router_credentials(config.RouterConfig(profile=profile))
                access.assert_not_called()
            for key in ("enabled", "controls_enabled", "strict_wan_controls_enabled",
                        "internet_controls_enabled", "syslog_enabled",
                        "traffic_usage_enabled", "presence_probes_enabled"):
                data = tomllib.loads(setup.render(replace(self.plan, profile=profile)))
                data["router"][key] = True
                with self.assertRaisesRegex(ValueError, "ER605 access"):
                    config.parse(data)

    def test_invalid_aliases_and_labels(self):
        for ip in ("192.0.2.0", "192.0.2.1", "192.0.2.2", "192.0.2.11", "192.0.2.255",
                   "198.51.100.5", "not an address"):
            with self.assertRaises(ValueError):
                setup.render(replace(self.plan, lines=(replace(self.plan.lines[0], address=ip),
                                                       self.plan.lines[1])))
        with self.assertRaises(ValueError):
            setup.render(replace(self.plan, interface="--help"))
        with self.assertRaises(ValueError):
            setup.render(replace(self.plan, lines=(setup.Line("a\nb", "192.0.2.10", 0), self.plan.lines[1])))

    def test_interactive_preview_no_changes(self):
        answers = ["unifi", "", "", "", "", "192.0.2.10", "invalid", "500", "", "192.0.2.11", "", "y"]
        with patch.object(setup, "defaults", return_value=("enp1s0", "192.0.2.2/24", "192.0.2.1")), \
                patch("builtins.input", side_effect=answers), patch.object(setup, "install") as install, \
                patch.object(setup, "command") as command:
            plan = setup.interview()
            self.assertEqual(plan.profile, "unifi")
            self.assertEqual(config.parse(tomllib.loads(setup.render(plan))).web.host, "0.0.0.0")
            with patch.object(setup, "interview", return_value=plan):
                self.assertEqual(setup.main(["--plan"]), 0)
            install.assert_not_called()
            command.assert_not_called()

    def test_output_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "config.toml"
            setup.private_write(dest, "keep")
            with self.assertRaises(FileExistsError):
                setup.private_write(dest, "replace")
            self.assertEqual(dest.read_text(), "keep")

    def test_public_exit_checks_reject_unreliable_results(self):
        a, b = "1.1.1.1", "8.8.8.8"
        for values in ([a, a], ["invalid"], ["192.0.2.1"], [a, b, b, a]):
            with patch.object(setup, "command", side_effect=values), self.assertRaises(ValueError):
                setup.verify_paths(self.plan.lines)
        with patch.object(setup, "command", side_effect=[a, b, a, b]) as command:
            setup.verify_paths(self.plan.lines)
            self.assertEqual([call.args[-2] for call in command.call_args_list],
                             ["192.0.2.10", "192.0.2.11"] * 2)

    def test_existing_addresses_and_wrong_interface(self):
        self.assertEqual(setup.missing_aliases(self.plan, self.inventory), [])
        with self.assertRaises(ValueError):
            setup.missing_aliases(self.plan, {**self.inventory, "other": ["192.0.2.10/24"]})
        with self.assertRaises(ValueError):
            setup.missing_aliases(self.plan, {})

    def test_partial_network_failure_undoes_only_new_address(self):
        failed = subprocess.CalledProcessError(1, ["nmcli"])
        with patch.object(setup.shutil, "which", return_value="nmcli"), \
                patch.object(setup, "yes", return_value=True), \
                patch.object(setup, "addresses", return_value={"enp1s0": ["192.0.2.2/24", "192.0.2.10/24"]}), \
                patch.object(setup, "command", side_effect=["a"*36, "", "", "a"*36, "", failed, "", ""]) as cmd:
            with self.assertRaises(subprocess.CalledProcessError):
                setup.configure_aliases(self.plan, ["192.0.2.11"])
            changes = [call.args for call in cmd.call_args_list if "modify" in call.args]
            self.assertEqual([args[-2:] for args in changes],
                             [("+ipv4.addresses", "192.0.2.11/24"), ("-ipv4.addresses", "192.0.2.11/24")])

    def test_bad_paths_never_install(self):
        with patch.object(setup, "yes", return_value=True), \
                patch.object(setup, "addresses", return_value=self.inventory), \
                patch.object(setup.shutil, "which", return_value="installed"), \
                patch.object(setup, "verify_paths", side_effect=ValueError("shared")), \
                patch.object(setup.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "shared"):
                setup.install(self.plan, setup.render(self.plan))
            run.assert_not_called()

    def test_installs_reviewed_config_without_optional_integrations(self):
        seen = []
        def capture(command, **kwargs):
            self.assertEqual(command, ["bash", "scripts/install.sh"])
            self.assertEqual(kwargs["env"]["SKIP_TESTS"], "0")
            self.assertEqual(kwargs["env"]["NETPULSE_LIVE"], "0")
            seen.append(config.load(kwargs["env"]["NETPULSE_CONFIG_SOURCE"]))
        with tempfile.TemporaryDirectory() as tmp, patch.object(setup, "INSTALLED", Path(tmp)/"installed"), \
                patch.object(setup, "yes", side_effect=[True, True, False]), \
                patch.object(setup, "addresses", return_value=self.inventory), \
                patch.object(setup.shutil, "which", return_value="installed"), \
                patch.object(setup, "verify_paths"), patch.object(setup.subprocess, "run", side_effect=capture):
            setup.install(self.plan, setup.render(self.plan))
        self.assertEqual([cfg.router.profile for cfg in seen], ["generic"])
