import unittest

from tools.homepanel.collector import parse_metrics


class HomePanelCollectorTests(unittest.TestCase):
    def test_accepts_numeric_export_including_digit_names(self):
        result = parse_metrics('''# comment
wc_monitor_export_ok 1
wc_er605_link_mbps{port="P1"} 1000
wc_rate_down_mbps{wan="WAN1"} 12.5
wc_lan_replies_pct{device="Deco A"} 100
wc_es208g_port_up{port="P8"} 1
wc_es208g_link_mbps{port="P8"} 1000
''')
        self.assertEqual(len(result), 6)
        self.assertEqual(result[1], dict(name='wc_er605_link_mbps',label='P1',value=1000.0))
        self.assertEqual(result[4], dict(name='wc_es208g_port_up',label='P8',value=1.0))

    def test_rejects_private_labels_nonfinite_and_outside_allowlist(self):
        result = parse_metrics('''wc_rate_down_mbps{wan="private-name"} 5
wc_rate_up_mbps{wan="WAN1",device="private"} 5
wc_secret 123
wc_rtt_ms{wan="WAN1"} -1
wc_rtt_ms{wan="WAN2"} 1e999
wc_cpu_pct 20
''')
        self.assertEqual(result, [dict(name='wc_cpu_pct',label='',value=20.0)])


if __name__ == '__main__':
    unittest.main()
