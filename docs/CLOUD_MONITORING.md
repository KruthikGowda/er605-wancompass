# Pi to Grafana Cloud

The Pi can send WANCompass metrics directly to Grafana Cloud with Grafana Alloy.
Internet checks, traffic collection, Telegram and local history remain on the Pi.
A Windows host is needed only for its wired speed tests and local LibreSpeed.

## Data and access

Create an access policy limited to one Grafana Cloud stack with only
`metrics:write`. Set an expiry for its token and plan its renewal. Save the token
in `/etc/alloy/wancompass.token`, owned by root with group alloy and mode 0640.
Keep credentials and site configuration outside the repository.

The exporter emits fixed role labels and numeric measurements. It does not export
device names, addresses, leases, router credentials or Telegram credentials.
Its optional HTTP listener binds only to `127.0.0.1:9186`. A stale monitor
snapshot emits only `wc_monitor_export_ok 0`. Grafana queries suppress stale
readings using the time of the original monitoring sample.

## Install

Install Alloy from Grafana's official package repository. Start with the
[metrics configuration example](../monitoring/cloud/config.alloy.example), replacing
the endpoint and metrics user ID with values from the cloud stack. Apply the
[service limits](../monitoring/cloud/limits.conf) as a systemd override.

The example scrapes at 30 seconds and forwards only WANCompass metrics. It allows
100 scraped samples, uses a single remote write shard and buffers unsent samples
in Alloy's local WAL. Samples older than 24 hours can be discarded during an
extended cloud outage. Local WANCompass history remains available.

Create `/etc/netpulse/cloud-metrics.enabled` to opt in to the listener and restart
WANCompass. The existing dashboard login remains required. Disable Alloy usage
reporting in its service arguments with `--disable-reporting` and keep its
administrative HTTP listener on loopback. Validate the config with
`alloy validate /etc/alloy/config.alloy` before enabling the service.

Generate an importable dashboard using `monitoring.provision.dashboard` with
the cloud Prometheus datasource UID and `cloud=True`. Import through Grafana's
authenticated dashboard interface. The datasource UID differs from the metrics
username used for remote write.

## Verify

Verify all of the following before describing cloud collection as complete.

- The Free plan is the selected billing plan.
- The exporter returns fresh metrics without a connected Windows agent.
- Alloy validation succeeds and both systemd services are enabled.
- Remote write successfully sends samples and the cloud queries return them.
- The dashboard shows both WANs, fresh timestamps and resource readings.
- Telegram sends a test message from the Pi to the configured owner.
- Stopping or isolating Alloy leaves WANCompass and Telegram operational.
- The collector resumes after a bounded interruption without duplicate labels.

A healthy Alloy component alone cannot establish successful cloud delivery.
Confirm a recent received sample through a cloud query or dashboard.

## Restore

To undo cloud monitoring, disable and stop Alloy, remove the opt-in marker,
and restart WANCompass. Keep or archive the local WAL according to the owner's
retention preference. Remove the cloud token through its access policy when it
is no longer needed. The main monitoring database and Telegram do not depend on
Alloy or cloud credentials.

## Platform limits

Grafana Cloud Free currently retains metrics for 14 days and includes 10,000
active series. Recheck the provider limits before activating a new stack.
A cloud service cannot test the home's physical WAN throughput from outside.
If both WANs fail, Telegram delivery and cloud updates wait for connectivity.

[Alloy installation](https://grafana.com/docs/alloy/latest/set-up/install/linux/)
and [remote write](https://grafana.com/docs/alloy/latest/reference/components/prometheus/prometheus.remote_write/)
are documented by Grafana.
