# Contributing to WANCompass

Thanks for contributing. Keep changes focused, describe user-visible effects, preserve safe defaults, and include evidence for behavior changes.

## Start here

You can contribute without a router, paid account or cloud environment. Try the [local demo](USAGE.md), improve a confusing setup step, or add a synthetic regression case. Before starting, read the [code of conduct](CODE_OF_CONDUCT.md). Use [Discussions](https://github.com/KruthikGowda/er605-wancompass/discussions) for design ideas and [issue forms](https://github.com/KruthikGowda/er605-wancompass/issues/new/choose) for reproducible defects. Report security issues [privately](SECURITY.md).

1. Fork the project and clone your fork. Use a focused branch such as `git switch -c fix/setup-preview`.
2. Reproduce the behavior with synthetic input. Keep private settings, release bundles, database files and signing keys outside the repository.
3. Add a regression test and make the smallest complete change. Update [Usage](USAGE.md) if a command, requirement or dashboard behavior changes.
4. Run the relevant checks below and `git diff --check`. Review the staged files. Open a pull request against `main` explaining the user impact and any recovery steps.

On a host with WANCompass already installed, use the [isolated test instructions](docs/TESTING.md) to keep test fixtures separate from protected service settings and pending recovery markers.

### Choose your checks

| Change | Local verification |
| --- | --- |
| Onboarding and launcher | `bash -n install.sh` and `python3 -B -m unittest tests.test_bootstrap tests.test_setup` on Linux. Launcher tests use synthetic archives and a fake downloader. |
| Monitor, API, dashboard or controls | Run the full offline suite below. Inspect the demo on desktop and a narrow viewport for UI changes. |
| Phone panel | `node --test tools/homepanel/test_server.js tools/homepanel/test_weather.js` with OpenSSL available. |
| History profiles and bundles | Render both profiles into private directories. Follow [the release checklist](docs/RELEASE_CHECKLIST.md). |
| Documentation | Check local links, verify example commands and use synthetic identifiers in screenshots. |
| Every public contribution | Stage only intended files and run `python3 tools/publication_audit.py`. Review the diff manually too. |

No tests require personal tokens. The full suite uses loopback servers and skips live probes by default. Set `NETPULSE_LIVE=0` for offline work. Report skipped checks and the environment used. Keep real host installation, reboots and live router trials separate from the unit suite.

## Architecture map

See the [component map](docs/COMPONENTS.md) for service ownership, companion apps and deployment options. Run the [release checks](docs/RELEASE_CHECKLIST.md) for packaging, desktop or phone changes.

```text
netpulse/
  main.py, __main__.py, config.py    service entry point and config parsing
  probes/                            ICMP, DNS, HTTPS, and WAN-bound probes
  health/, decision/                 health state, scoring, and dry-run advice
  router/, devices/                  ER605 adapter, route controls, client/group logic
  storage/                           SQLite persistence and migrations
  notifications/                     Telegram bot and delivery policy
  web/                               authenticated API and dashboard assets
  speedtest.py, system_health.py     active tests and host health checks
tools/                                operator setup, recovery, and validation CLIs
tools/homepanel/                     phone service, Android sources and tests
monitoring/                          desktop agent, shared Grafana provisioning
deploy/                             Linux history and SSH tunnel templates
tests/                               unit, scenario, HTTP/API, and contract checks
scripts/, systemd/                   installation and service/recovery units
docs/                                operator, contributor, and feature guides
```

The public project is WANCompass; installed package/service/config paths retain `netpulse` for compatibility. See [AI contributor instructions](AGENTS.md) for navigation rules and [Configuration](docs/CONFIGURATION.md) for actual defaults.

## Development

Use Python 3.11+. Runtime dependencies are standard-library only. To exercise the local simulated dashboard:

```sh
python3 -m tools.demo
```

For YAML/Jinja validation of Home Assistant examples, install the optional extra and run:

```sh
python3 -m pip install -e ".[ha-validation]"
python3 tools/validate_home_assistant.py
```

Run tests relevant to an implementation change when the user requests or authorizes verification. The full unit/scenario/contract suite is:

```sh
python3 -m unittest discover -s tests -t .
```

This suite mocks router operations. The opt-in live suite sends real network probes and requires an explicitly configured host:

```sh
NETPULSE_LIVE=1 python3 -m unittest tests.test_live -v
```

Do not run live network or router checks without the operator's explicit authorization. `NETPULSE_LIVE=1` does not authorize router writes. Read [ER605 API notes](docs/er605-api.md) and the [live validation runbook](docs/LIVE_VALIDATION_RUNBOOK.md) before any firmware-specific live validation.

If changing an intentional Telegram message contract, regenerate and review its fixtures:

```sh
NETPULSE_UPDATE_GOLDEN=1 python3 -m unittest tests.test_contracts
```

On PowerShell, set the variable for the command with `$env:NETPULSE_UPDATE_GOLDEN="1"; python -m unittest tests.test_contracts`.

## Design and safety expectations

- Keep global health recommendations in monitor/dry-run code separate from router mutation paths.
- Preserve authentication, short-lived owner confirmation, exact object read-back, audit history, rollback/recovery locks, cooldowns, firmware review, and kill-switch checks.
- Router write behavior is firmware-specific. Unit tests and readiness output do not establish enforcement.
- IPv4 pause/resume does not establish IPv6 behavior. Timed cleanup requires NetPulse running; router-native Priority failover is separate.
- Use synthetic fixtures and mocked clients. Never use personal network inventories in tests or examples.

## Privacy and reports

Use RFC 5737 documentation addresses and synthetic locally administered MACs. Never commit credentials, tokens, private LAN addresses, real MACs, ISP account names, personal hostnames, or deployment notes. Treat router exports, logs, databases, and backups as private. Report vulnerabilities using [SECURITY.md](SECURITY.md).

## Pull requests

Describe the change, its safety impact, checks performed, and known limits. Add or update tests for code changes and document new settings or setup steps. Do not claim live router acceptance unless the exact firmware and owner-authorized checks were completed and read-back confirmed.
