# Configuration reference

Start with [`config.example.toml`](../config.example.toml) and customize it as `config.toml` in your checkout. For a first install, pass it to the installer with `sudo env NETPULSE_CONFIG_SOURCE="$PWD/config.toml" bash scripts/install.sh`; if `/etc/netpulse/config.toml` already exists, the installer keeps that installed configuration and ignores the source path. See [Setup](SETUP.md) for the full workflow. The example's IPs, labels, and plan speeds are placeholders; replace them with values for your network. Keep the installed configuration root-owned and group-readable by the service (normally mode `0640`). NetPulse reads TOML; unknown keys are ignored with a startup warning so an older configuration can survive upgrades, but verify warnings after every upgrade because an obsolete key may no longer have an effect.

Router credentials are separate from this file. `/etc/netpulse/router.toml` stores the administrator username, password, and pinned TLS certificate SHA-256 fingerprint, normally root-owned with group `netpulse` and mode `0640`. Do not commit credentials or copy them into examples, issue reports, or AI prompts.

## Sections

### `[general]`

- `mode`: `monitor` records measurements only; `dry-run` (default) also records which WAN the recommendation engine would select. Neither mode changes router routes.
- `interval_seconds`, `window_seconds`: sample interval and health aggregation window.
- `db_path`: SQLite database location.
- `preferred_wan`: initial preference for monitor-only recommendations.

### `[probe]`

`targets`, `count`, `packet_interval`, and `timeout_seconds` configure ICMP targets and probe pacing. Each WAN can bind to its own `source_ip`; this only proves WAN-specific measurements when the router has a matching policy route for that source. `source_ip` may be empty, but then NetPulse cannot claim the probe used a specific WAN.

### `[[wan]]`

Define the two WANs by `name` (normally `WAN1` and `WAN2`), with optional dashboard `label`, `source_ip`, `plan_mbps`, and `expected_asns`. Labels are operator display text; use generic labels in public examples. ASN checks can send the observed public egress IP to RIPEstat for origin lookup; configure only provider-confirmed ASNs and account for that external lookup. An empty `expected_asns` list leaves the same-public-IP check in place.

### `[thresholds]` and `[decision]`

Thresholds set absolute and baseline-relative limits for degraded/bad health and the number of failed cycles before offline. Decision settings govern the monitor-only recommendation's score advantage, hold time, cooldown, and recovery interval. These do not enable route writes.

### `[web]`

`host`, `port`, and `auth_file` configure the HTTP dashboard/API listener. Defaults bind to all interfaces on port 8080 and use the installer-generated `/etc/netpulse/web.auth` password verifier. The interface uses HTTP; restrict access to a trusted network and do not port-forward it or expose it directly to the public Internet.

### `[speedtest]`

`download_mb`, `upload_mb`, `streams`, and `dip_pct` configure manual and scheduled throughput checks. `schedule_enabled` defaults to `false`; `times` matter only when scheduled tests are enabled. `monthly_budget_mb = 0` disables the measured-payload cap. Speed tests send active traffic from the NetPulse host; the service does not detect general LAN busy periods and automatically suppress tests.

### `[router]`

Choose a [router profile](ROUTER_PROFILES.md). Only `er605` can enable management, traffic, presence, syslog or control features.

| Key | Default | Purpose |
|---|---:|---|
| `enabled` | `false` | Enable optional ER605 polling and inventory. |
| `profile` | `er605` for legacy settings | `generic`, `er605`, `routeros`, `pfsense`, `opnsense` or `unifi`. The guided installer defaults to `generic`. |
| `host` | router-local address | Gateway address. Only the ER605 integration uses this for login. |
| `poll_minutes` | `10` | Interval between full authenticated polls. Each login can end an existing Omada browser session. |
| `credentials_file` | `/etc/netpulse/router.toml` | Separate protected router credentials and certificate pin. |
| `controls_enabled` | `false` | Allow owner-reviewed manual device route/reservation operations after readiness checks. |
| `internet_controls_enabled` | `false` | Allow IPv4 Internet pause/resume only after exact firmware and live acceptance. |
| `strict_wan_controls_enabled` | `false` | Reserved for staged `Only WAN 1/2` controls. Keep false: mode-transition forwarding has not passed acceptance; the code-level validation gate also prevents activation. |
| `protected_macs` | `[]` | Additional owner-designated client exclusions for Internet pause. |
| `kill_switch` | `/etc/netpulse/controls.disabled` | Presence of this file blocks router writes. |
| `presence_probes_enabled` | `false` | Optional LAN ICMP hints; no reply does not prove a device is offline. |
| `presence_probe_interval_seconds` | `60` | LAN reachability sampling interval. |
| `presence_confirm_misses` | `3` | Misses after a prior reply before a stopped-replying transition. |
| `syslog_enabled` | `false` | Receive optional DHCP allocation hints. Router log forwarding must be separately enabled by its owner. |
| `syslog_port` | `514` | UDP port; messages are accepted only from the configured router host. |

Keep `controls_enabled`, `internet_controls_enabled`, and `strict_wan_controls_enabled` false by default. Turning a control on is an operator decision and does not itself prove the router is ready. Readiness, a fresh preview, owner confirmation, exact object read-back, audit state, firmware review, and the kill switch still apply. Permanent Internet pause and strict Only routing are limited in code to the reviewed ER605 firmware listed in [the API notes](er605-api.md). Strict Only is intended to exclude fallback, but existing-rule mode changes have not passed forwarding validation. Keep it disabled; a configuration flag cannot bypass the code-level validation gate.

The global `mode = "dry-run"` and the separate `[router]` controls have different roles: recommendations remain non-mutating even if a user later explicitly enables an eligible router control.

### `[system_health]`

`enabled`, `interval_seconds`, `low_disk_pct`, `low_memory_pct`, and `memory_recovery_pct` configure host-health sampling and warning thresholds. Missing measurements are treated as unavailable, not as healthy.

### `[backup]`

Backups default to disabled. Configure `directory` and, for mounted storage, `mount_path`; the service verifies the mount before writing. `interval_days` and `keep` control schedule and retention. Verify snapshot integrity and rehearse a restore before relying on off-host recovery. Database backups can contain network history and device labels; restrict access. Router and Telegram credentials are stored separately and are not included.

### `[telegram]`

Optional `dashboard_url` adds an Open dashboard button to Telegram panels. Use the existing LAN/VPN HTTP(S) address without credentials, query parameters, or fragments. Authentication and network reachability remain required; this setting does not publish the dashboard.

`enabled`, `bot_token`, and `chat_id` enable the optional bot. Store real tokens only in the protected local configuration. `quiet_start`/`quiet_end` delay non-critical alerts; `digest_time` and `weekly_report_time` opt into daily/weekly reports. `device_activity_notifications` defaults to `false`; enabling it can disclose client activity to the configured chat. Telegram API acceptance does not prove the recipient saw a message.

## Ownership and opt-ins

NetPulse's config does not contain the pilot's private endpoint approval. The bounded ER605 ACL pilot separately requires `/etc/netpulse/acl-pilot-devices.json`, an owner-reviewed root-owned regular file with mode `0600`. It maps a canonical MAC address to the exact private IPv4 address, and the pilot cross-checks that pair against the current router lease and reservation. See the setup and safeguards in [ER605 API notes](er605-api.md). Do not add real identities to this repository.

Read-only router polling, route controls, Internet pause, presence pings, syslog event hints, speed-test scheduling, Telegram reports, activity notifications, and backups each have separate defaults and setup prerequisites. Enabling one does not implicitly enable another.

## Development and live tests

- `python -m unittest discover -s tests -t .` runs the standard unit/scenario/contract suite.
- `NETPULSE_UPDATE_GOLDEN=1 python -m unittest tests.test_contracts` deliberately rewrites Telegram golden fixtures; review the diff.
- `NETPULSE_SLOW=1 python -m unittest tests.test_scale -v` opts into the larger scale case.
- `NETPULSE_LIVE=1 python -m unittest tests.test_live -v` opts into live network probes on an explicitly configured test host. It can send real ICMP/DNS/HTTPS traffic.
- `NETPULSE_ROUTER_PIN=<sha256-fingerprint>` enables the optional certificate-pinning check within the live test suite. Treat the pin as deployment-specific configuration.

The live suite is not a router write authorization and does not test ACL enforcement or client failover. Never run router-writing helpers unless the network owner explicitly authorized the named operation and the exact firmware has been verified.


### Router-reported bandwidth observations

`[router].traffic_usage_enabled = true` enables read-only native ER605 interface
counters every 30 seconds and per-IP counters every 60 seconds. It defaults to
`false`: frequent standalone API logins can end an open router admin session.
Calls share the monitor API lock and respect pause, readiness, and authentication
backoff. No router settings change. Interface and per-IP statistics must already
be enabled on the router.

WAN RX is download and WAN TX is upload, in decimal Mbps; daily bytes use decimal
GB. Device rankings use router RX + TX matched to stable, unique DHCP identities.
They are not per-WAN device accounting and may include routed LAN traffic. The
date picker selects daily observations; live graphs always end at the present.
Days follow the Pi local timezone. History lasts two days; daily totals 400 days.

**WAN and device counters have different evidence.** Longer controlled tests on
ER605 v2.30 firmware 2.3.3 Build 20251029 Rel.18054 showed WAN counters refreshing
in approximately 30-second batches, with increases sufficient to cover the known
payloads plus background traffic. Earlier immediate reads were too soon. This is
not an exact accounting certification. In contrast, both the Pi DHCP address and
its probe alias missed most test bytes in per-IP counters after refresh.

The dashboard's primary rates now use the router's `rx_bps`/`tx_bps` fields, which
are decimal kilobytes per second despite the names: multiply by 0.008 for Mbps.
These are approximately 30-second averages, not speed tests or available capacity.
The graph source selector separately offers byte-counter interval averages.
Repeated nonzero cached snapshots retain their original sample time and do not
create a fresh point or zero. After 75 seconds without an observable change,
current native rates are unavailable. Reported idle zeroes are labeled because a
separate cache refresh cannot be observed during inactivity. Native graph history
is retained for two days; pre-existing byte history remains in counter-average mode.
Daily usage always comes from accepted byte deltas, never integrated rate estimates.

### DPI-captured device usage

The collector reads DPI/logging state before and after each device counter read.
The dashboard shows capture on, off, or unverified; stale or unverified capture
hides current device rates. Device totals/rankings now use only accepted intervals
bracketed by DPI and logging on. Earlier undercounted observations remain stored
separately and are excluded from these totals. No past usage is reconstructed.
Changes between DPI capture and legacy observation require a fresh baseline, so
an interval crossing a detected mode change cannot be attributed to DPI capture.

Per-device RX/TX may include overhead and routed LAN traffic and is not split by
WAN. Coverage is accepted collection time, not a certification that all traffic
was counted. DPI/logging state is sampled, so changes entirely between checks are
not observable. The dashboard does not automatically enable DPI or alter routing.
Permanent enablement remains an explicit owner decision after accounting and
throughput acceptance; an unsuccessful acceptance leaves the original settings.

Coverage is time with accepted counter deltas divided by elapsed time in the day;
it does not measure the fraction of packets counted. First baselines, reboots,
resets, changed identities, clock corrections, implausible deltas, and gaps over
three minutes add no usage. Unchanged bytes with a nonzero native reported rate
wait for refresh, then rebase after three minutes if still stale. Intervals across
midnight are apportioned by time and marked estimated. Transactional baselines
preserve totals across restarts without recounting. No earlier usage is reconstructed.
## Dashboard navigation and freshness

Overview shows combined current WAN traffic, observed daily data, native WAN
charts, Internet evidence and probe-quality graphs. Devices, History and System
have separate workspaces with direct anchor links and browser Back support.
Appearance can follow the system or use a saved light/dark preference; fonts and
assets remain local so the interface works without Internet access.

Combined current traffic is unavailable if any WAN lacks a valid fresh rate.
Daily sums include only observed WANs and identify partial coverage. Device
rankings omit rows without qualified observations; capture-off/unknown states
show an explanation while preserving qualified history on its recorded date.
The Overview and Devices date selectors share the selected usage date.

Live freshness uses the server's HTTP Date plus monotonic elapsed browser time,
rather than assuming the Pi and viewing computer have identical wall clocks.
The one-second HTTP Date precision is rounded conservatively forward. Without a
valid Date header, browser time remains the fallback. Real missing/stale samples
remain unavailable; missing evidence is never displayed as confirmed WAN failure.
### Speed-test measurement sources

The Overview speed cards identify the test device and exact test date/time.
`wired_pc` observations use the existing speed-test trigger field; the dashboard
keeps their graph points and normal-speed baseline separate from Pi measurements.
The API exposes `wired_usual` alongside the Pi `usual` map. The manual button is
explicitly labeled **Run Pi speed test**; it does not start a test on a wired PC.
A failed latest attempt retains the earlier successful result with a warning.

Source-bound speed connections resolve only addresses matching the configured
source IP family. The HTTPS hostname, SNI and certificate verification remain
unchanged; failures never fall back to an unbound connection. HTTP errors,
truncated downloads and failed parallel streams cannot produce successful speed
results. These checks prevent address-family mismatches and rejected responses
from being confused with a slow WAN.

An operator-run wired comparison uses bounded transfers and checks actual public
egress before and after each persistent test flow. Temporary owner-approved PC
routing is restored before results are published. When repeated runs are combined,
the recorded rate is total transferred bytes divided by total transfer time.
Such tests measure throughput under the test conditions, not guaranteed ISP
capacity or simultaneous combined-WAN performance.

Ookla observations use the `wired_pc_ookla` source tag. Their baseline and trend
points are separate from both Pi and wired-PC Cloudflare observations, and the
API exposes `ookla_usual` independently. The speed cards show the device and
provider together; a change of provider does not create a false normal-speed
comparison. Raw third-party test output stays in private operator storage.
