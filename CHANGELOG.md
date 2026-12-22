# Changelog

## 0.3.0

- Added [guided first installation](docs/ROUTER_PROFILES.md) and six router profiles. Existing installations retain the ER605 default.
- Added optional host address setup, independent IPv4 exit checks, a preview mode and separate choices for ER605 and Telegram pairing.
- The dashboard identifies the active profile and shows loss history when router counters are off. The demo accepts custom probe addresses.
- Non-ER605 profiles reject management features. No new vendor management APIs or automatic router writes are included.

## 0.2.0

First tagged WANCompass release. The existing `netpulse` package, service, SQLite location and configuration paths are preserved.

### Added

- Two-line Internet checks, clearer unavailable readings, Ethernet link observations and a performance dashboard with separate router traffic, Pi, Wi-Fi and wired results.
- Optional Windows agent, Grafana Cloud exporter, phone companion, Android panel, household reports and sealed recovery tooling.
- Single Linux server and split VPS history profiles. Both generate Prometheus and Grafana provisioning from the same dashboard. The core service runs independently of Docker and the desktop.
- Deployment checks, companion tests in CI and publication checks for private settings, signing files and recovery archives.

### Changed

- The dashboard remains available with no desktop socket configured. The local demo uses a temporary database and avoids production client registrations.
- Before upgrading a paired backup installation, set `collectorDirectory` in the protected tablet settings if you want the optional collector files included. The installer supplies the backup service and timer. Activation is opt-in. See [recovery](docs/HOME_RESILIENCE.md).

### Limits

The optional history profiles require acceptance on the target Linux host. Device counters can undercount accelerated traffic. A measured speed is specific to the test endpoint. Router writes stay disabled by default. IPv4 pause and strict WAN enforcement need separate live verification for each firmware and topology. No production app keys, pre-paired APKs or household data are distributed.
