# Ethernet monitoring

Open the authenticated performance page and choose **Ethernet & backhaul**.
The Pi checks equipment reachability about once a minute. The router's regular
read-only polling session obtains five negotiated port speeds on the reviewed
ER605 hardware and firmware. A link can be up while Internet access fails.
The WAN cards show traffic, web checks and dated transfer measurements separately.

## Private installation settings

Place `links.json` alongside the Pi configuration in `/etc/netpulse`. Give the
service account read access and keep this file out of version control. A
synthetic example for two nodes connected directly to a router follows.

```json
{
  "network": "192.0.2.0/24",
  "interface": "eth0",
  "a": "02:00:00:00:00:11",
  "b": "02:00:00:00:00:12",
  "switch": "02:00:00:00:00:13",
  "host": "ER605",
  "ports": {"a": 3, "b": 5},
  "router_uplink": 4,
  "switch_labels": {"1": "ER605", "3": "Pi"}
}
```

Use your reviewed private network, equipment MAC addresses and physical port
map. Verify the cables or compare isolated traffic counter changes before
assigning port numbers. Recheck the map after moving equipment. The module
requires listed leases, IPv4 ping and matching ARP identities. No switch
or Deco credentials are needed. The Deco app remains authoritative for the
satellite's selected backhaul mode.

An optional `switch_snapshot` in that file holds a dated switch reading.
A separate collector can publish current ES208G readings by atomically
replacing `/run/wancompass-wired/es208g.json`. Both formats require
`model` set to `ES208G`, a numeric Unix timestamp `ts` and a `ports` array
with all eight entries. Each entry contains integer `port`, Boolean `up`,
negotiated `mbps` and `duplex`. A current feed expires after 150 seconds.
Saved readings are always labelled and excluded from live metrics.

## Optional live ES208G port telemetry

WANCompass can poll the ES208G over read-only SNMPv2c once per equipment
sample. It reads only standard `ifOperStatus`, `ifSpeed` and the optional
EtherLike-MIB duplex status table. It never sends SNMP SETs. The collector
accepts exactly eight unambiguous interface indexes and expires readings after
150 seconds. Port labels are fixed P1–P8; no device names or addresses enter
metrics.

First check the ES208G hardware revision and firmware in its own management
page. SNMP availability depends on both. Some vendor firmware releases add
SNMP support only for listed ES208G revisions; do not upgrade firmware as part
of monitoring setup. Enable read-only SNMP in the switch interface yourself,
restrict its trusted host to the Pi, and use a dedicated community. SNMPv2c
does not encrypt traffic, so keep it on the trusted LAN and use a unique
community. The setup command stores the community in a root-owned file readable
only by the `netpulse` group:

```sh
sudo python3 /opt/netpulse/tools/es208g_snmp_setup.py --plan
sudo python3 /opt/netpulse/tools/es208g_snmp_setup.py
```

The plan reports whether `snmpwalk` is already installed; if it is missing,
install the Debian `snmp` package before continuing.
The second command prompts for the switch LAN address and hides the community
input. It changes only Pi-local files; it does not enable SNMP on the switch or
change router rules. Restart `netpulse.service` after confirming the switch
setting. If SNMP is not configured or the firmware does not support it, the
dashboard continues to show the switch telemetry as unavailable. Disable the
feature by removing `/etc/netpulse/es208g-snmp.json` and
`/etc/netpulse/es208g-snmp/`, then restart NetPulse.

## Retention and availability

The Pi keeps 24 hours of probe results and ER605 port rates in
`link-history.sqlite` beside the main database. Each half-hour block shows
the lowest observed result. Blank blocks mean missing data. Short outages
between polls can escape detection. The first three rows show ping reply
percentages for two probes per cycle. A missing reply alone cannot establish
an outage. The last five rows use router readings at their actual poll time.

Desktop Grafana and LibreSpeed require the Windows host. Regenerate the
Grafana dashboard with `monitoring/provision.py` when updating its provisioned
JSON, and start the updated desktop agent at sign-in. The exporter sends
numeric readings and fixed role labels to the local monitoring stack.
Device addresses and historical switch snapshots stay out of the metrics.
A Pi diagnostic is identified separately from a wired PC transfer.
