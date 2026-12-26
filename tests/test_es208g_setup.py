import subprocess
import sys
import unittest


class Es208gSetup(unittest.TestCase):
    def test_plan_is_local_and_does_not_ask_for_community(self):
        result = subprocess.run([sys.executable, "-m", "tools.es208g_snmp_setup", "--plan"],
                                capture_output=True, text=True, check=True)
        self.assertIn("does not change switch settings or router rules", result.stdout)
        self.assertIn("hardware revision and firmware", result.stdout)
        self.assertNotIn("community (hidden)", result.stdout)
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
