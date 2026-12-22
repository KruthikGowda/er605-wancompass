# WANCompass

[![Offline checks](https://github.com/KruthikGowda/er605-wancompass/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/KruthikGowda/er605-wancompass/actions/workflows/tests.yml)
[Latest release](https://github.com/KruthikGowda/er605-wancompass/releases/latest) · [Usage](USAGE.md) · [Router compatibility](docs/ROUTER_PROFILES.md) · [All guides](docs/index.md) · [Discussions](https://github.com/KruthikGowda/er605-wancompass/discussions)

**Find out which of your two Internet connections is down, slow or unable to load websites.** WANCompass checks each line from a wired Raspberry Pi or Linux server, keeps history locally and can send Telegram alerts. Your desktop can stay off.

Free and [MIT licensed](LICENSE). No subscription, cloud account or paid server is required. The default setup uses your own hardware. Router changes are disabled by default.

## Install with one command

Use a normal terminal on Debian or Raspberry Pi OS with Python 3.11+, Bash, curl, sha256sum, iproute2, systemd and sudo access. Your router needs two source-based rules. Check [the router guide](docs/ROUTER_PROFILES.md) before choosing two unused addresses.

```bash
curl -fsSL --connect-timeout 5 --retry 3 https://raw.githubusercontent.com/KruthikGowda/er605-wancompass/main/install.sh | bash
```

This runs [install.sh](install.sh) from GitHub, verifies the latest full source against its published SHA-256 checksum, then starts the wizard. It asks before installing packages or adding host addresses. Set the two printed routing rules in your router. Keep the dashboard private and save its generated password.

- [Review first or preview without installing](USAGE.md#first-install-on-your-own-hardware)
- [Upgrade an existing installation](docs/SETUP.md#10-upgrade-and-back-up)
- [Troubleshoot a failed check](docs/TROUBLESHOOTING.md)

## Dashboard

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/dashboard-dark.png">
  <img src="docs/assets/dashboard-light.png" alt="Simulated WANCompass dashboard showing two usable Internet paths and separate download and upload measurements for each line.">
</picture>

*Simulated readings from the built-in demo.* From a [source download](https://github.com/KruthikGowda/er605-wancompass/releases/latest), run `python3 -m tools.demo` and open [Overview](http://127.0.0.1:8080/) or [Performance](http://127.0.0.1:8080/performance). No router login is needed.

## Choose a deployment

| Install | Where it runs | What you get |
| --- | --- | --- |
| [Native monitor](docs/SETUP.md) | One wired Pi or Linux server | Two WAN checks, SQLite history, dashboard and optional Telegram |
| [Single-server history](docs/DEPLOYMENT.md) | Same Linux host | Native monitor plus Prometheus and Grafana |
| [VPS history](docs/DEPLOYMENT.md) | Home monitor and a private VPS | Grafana and Prometheus receive metrics over SSH |
| [Managed history](docs/CLOUD_MONITORING.md) | Home monitor and Grafana Cloud | Optional off-site graphs and missing-data alerts |

All four work without a desktop. Add a [wired PC](docs/PC_SPEED_AGENT.md) for wired speed measurements or an [Android companion](tools/homepanel/README.md) for a wall display. Use the full source archive for installation. The wheel contains only the core package and web assets.

Choose the native monitor for the simplest free installation. The optional local history stack uses your own storage. Third-party hosting and cloud services can incur charges. WANCompass never provisions a paid service.

## Router support

The setup wizard includes profiles for TP-Link ER605, MikroTik RouterOS, pfSense, OPNsense, UniFi Gateway and generic routers with per-source routing. The standalone ER605 is the only management adapter. See [capabilities and limits](docs/ROUTER_PROFILES.md). Existing installations retain the `netpulse` package, service and configuration paths.

## What it does

- Measures each WAN from its own configured probe address when the router has a matching policy route.
- Tracks latency, packet loss, jitter, health scores, and trends.
- Shows live per-WAN probe graphs with sample exploration, common scales, and explicit stale or missing data.
- Separately checks Internet usability using source-bound DNS and expected HTTPS responses from two providers, with confirmed incidents and durable Telegram alert retries.
- Provides monitor-only recommendations. Global `monitor` and `dry-run` modes never change routes.
- Offers optional authenticated router inventory and owner-reviewed device WAN preferences. Device Smart WAN is separately opt-in.
- Provides IPv4 Internet pause/resume controls that remain disabled until the exact firmware and deployment pass live acceptance.

Router-native `Priority` routing can fail over according to the router's WAN status while the Pi is offline. A measurement probe must stay pinned to one WAN. These are distinct policies.

## Safety and limits

Router controls are disabled by default. Never make a live router change without network-owner authorization, a reviewed target, and verified firmware. Unit tests do not prove router enforcement.

Internet pause/resume currently covers IPv4 only. It does not control IPv6 or mobile-data paths. WAN2 enforcement, ACL ordering with existing rows, and timed cleanup while the host is off need separate validation. Timed actions require the service to be running. See [ER605 API notes](docs/er605-api.md) and [Internet controls](docs/internet-controls.md).

The dashboard uses HTTP. Keep it on a trusted local network, do not port-forward it, and do not expose it directly to the public Internet.

## Useful commands

```sh
sudo systemctl status netpulse
sudo journalctl -u netpulse -f
sudo systemctl restart netpulse
sudo systemctl stop netpulse
```

The service stores configuration in `/etc/netpulse/config.toml` and history in `/var/lib/netpulse/netpulse.db`. The first install prints a dashboard password once. Keep config, database, Telegram tokens, router credentials, backups, and device inventory private.

Optional router-reported usage adds live WAN upload/download graphs, observed
daily totals with collection coverage, and DHCP-identified device rankings.
Counter completeness was not established on the tested ER605; these are not ISP
billing totals. See [usage configuration](docs/CONFIGURATION.md#router-reported-bandwidth-observations).

## Community

- [Ask for help](SUPPORT.md) or [share an idea](https://github.com/KruthikGowda/er605-wancompass/discussions).
- Read the [contributor guide](CONTRIBUTING.md), [component map](docs/COMPONENTS.md), [agent instructions](AGENTS.md) and [code of conduct](CODE_OF_CONDUCT.md).
- Review the [changelog](CHANGELOG.md) and [roadmap](docs/ROADMAP.md).
- [Report a vulnerability privately](SECURITY.md). Keep device identifiers, credentials and logs out of public issues.

WANCompass is an independent community project with no affiliation to the router manufacturers.
