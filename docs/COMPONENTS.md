# Component map

WANCompass is one source repository. Earlier WANPilot and NetPulse names refer to project history and compatibility paths. A fresh installation needs no private predecessor checkout, Git submodule or separate frontend build. The native command and systemd service remain `netpulse`.

| Responsibility | Source | Verification or guide |
| --- | --- | --- |
| First installation and router selection | `tools/setup.py`, `netpulse/router/profiles.py` | [Profiles](ROUTER_PROFILES.md) |
| Service startup, configuration, schedules | `netpulse/main.py`, `config.py`, `config.example.toml` | [Configuration](CONFIGURATION.md) |
| Source-bound checks and recommendations | `netpulse/probes/`, `health/`, `decision/`, `speedtest.py` | [Setup](SETUP.md) |
| ER605 adapters, inventory and group controls | `netpulse/router/`, `devices/` | [Safety gates](LIVE_VALIDATION_RUNBOOK.md) |
| Persistence and reports | `netpulse/storage/`, `summary.py` | [Recovery](HOME_RESILIENCE.md) |
| HTTP API, bundled UI and Telegram | `netpulse/web/`, `web/static/`, `notifications/` | [Telegram](TELEGRAM.md) |
| Linux installation and watchdogs | `scripts/`, `systemd/`, `tools/` | [Setup](SETUP.md) |
| Self-hosted history | `deploy/`, `tools/deployment.py`, `monitoring/provision.py` | [Deployment](DEPLOYMENT.md) |
| Fixed-label metrics and cloud forwarding | `netpulse/metrics.py`, `netpulse/web/cloud.py`, `monitoring/cloud/` | [Cloud](CLOUD_MONITORING.md) |
| Windows transfers, optional desktop Grafana and LibreSpeed | `monitoring/agent.py`, `monitoring/setup.ps1`, `monitoring/compose.yml` | [PC agent](PC_SPEED_AGENT.md) |
| Phone server, collector, Android display and pairing | `tools/homepanel/`, `netpulse/web/tablet.py` | [Panel sources](../tools/homepanel/README.md) and [roles](TABLET_JOURNEYS.md) |
| Home Assistant sensors | [Example](home-assistant.md), `tools/validate_home_assistant.py` | [Automation roadmap](HOME_AUTOMATION_ROADMAP.md) |
| Offline regression fixtures, privacy and release checks | `tests/`, `tools/publication_audit.py`, `.github/` | [Release checklist](RELEASE_CHECKLIST.md) |

Paths to adjacent Python modules in the first six rows are relative to `netpulse/`. The core wheel ships only that package and its web assets. Use the full source release for all other components. The optional tools have their own prerequisites. Building a wall panel requires an Android SDK and operator-managed signing and trust material.

## Boundaries for maintainers

- Keep polling and control decisions on the home host. Store durable state through the storage layer. Preserve stale, unavailable and offline states through the API, dashboards and notifications.
- Change public metrics in `netpulse/metrics.py` first. Review the phone's allowlist, provisioning queries, cloud configuration and redaction tests together. Never turn device names or addresses into labels.
- Keep `monitoring/compose.yml` for the desktop agent. Use `deploy/compose.yml` through the generator for Linux history. These stacks have different data sources.
- Keep operator data outside the checkout. Use synthetic fixtures and the [contributor guide](../CONTRIBUTING.md). Document any new component, its test entry point, its installation owner and its rollback procedure here.
