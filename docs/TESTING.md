# Testing WANCompass

Start with a clean checkout, Python 3.11 or later and synthetic data. No hosted test service or personal account is needed. The core suite runs with the Python standard library. Some checks require Linux, a POSIX shell, Node.js or root-owned test fixtures.

## Development machine

```sh
NETPULSE_LIVE=0 python3 -B -m unittest discover -s tests -t .
bash -n install.sh
bash -n scripts/install.sh
node --test tools/homepanel/test_server.js tools/homepanel/test_weather.js
python3 tools/publication_audit.py
```

Node panel tests need OpenSSL. For optional Home Assistant validation see [Contributing](../CONTRIBUTING.md). Review skipped cases. A run with no failures can still omit live probes, browser logic or recovery cases.

The launcher tests use a fake download client, a temporary home directory and synthetic archives. They check a successful download, repeat runs, mismatched digests, malformed manifests, traversal, links and special files. They do not install the service or call GitHub.

## Machine that already runs WANCompass

Prefer a disposable VM. A source checkout alone cannot isolate absolute service paths. An ordinary test run on an installed system can encounter permission errors, trial locks or active integrations. **Keep the real locks, file permissions and credentials intact.** Never add a developer account to the service group just to run tests.

On a Debian systemd host, the following command gives the test process private network and temporary storage, read-only system paths and empty views of the installed settings and state. It runs the reviewed checkout as your current user. Some root-only recovery tests will skip. Run this from the repository root, outside the service directories. It requires an administrator to create the isolated unit.

```sh
sudo systemd-run --quiet --wait --pipe --collect --uid="$(id -u)" --working-directory="$PWD" \
  -p TemporaryFileSystem=/etc/netpulse:ro -p TemporaryFileSystem=/var/lib/netpulse:ro \
  -p PrivateTmp=yes -p PrivateNetwork=yes -p ProtectSystem=strict \
  -E NETPULSE_LIVE=0 python3 -B -m unittest discover -s tests -t .
```

If testing root-owned recovery fixtures, use only a disposable lab guest with no household data. Review the source first. Never run untrusted pull request code as root. Leave `NETPULSE_LIVE` disabled. A real client and authorization are required for [live acceptance](LIVE_VALIDATION_RUNBOOK.md).

## First-install acceptance in a disposable guest

1. Start with a fresh systemd host. Verify that `/etc/netpulse/config.toml`, the service and `/opt/netpulse` are absent. Use separate test storage and an independent management path.
2. Try [preview and download-only](../USAGE.md) before a full installation. Check the SHA-256 result and verify that the caller can read the printed source directory.
3. Exercise both address paths. For a generic profile supply two preconfigured addresses. For a NetworkManager profile use an active managed test adapter and confirm adding only the two requested aliases. Check the printed removal steps and test cancellation.
4. Test an indistinguishable pair of exits and verify that setup stops. For a success test, use a controlled pair of paths. An isolated test responder can model two exits in a lab without contacting home equipment. Label these results as simulations. Never change production DNS or certificate trust for a test.
5. Verify the service is enabled and active, anonymous API requests receive 401 and authenticated requests return the overview, performance data and two WAN records. Inspect the SQLite database with a read-only integrity check. Keep the generated password out of logs and test reports.
6. Reboot. Allow a monitoring cycle before checking API data. Confirm service startup, address persistence, history and unchanged configuration and login. Repeating setup must preserve existing settings. Dispose of the guest, keys and private logs.

## Scope of the Debian 12 check

The one-command launcher was exercised locally against the published 0.3.0 source on two clean x86-64 Debian 12 guests. The tests used a generic profile with existing addresses and a RouterOS profile with NetworkManager-managed aliases. The downloads, package installation, local dashboard, systemd services and restarts were real. The uplinks were isolated virtual interfaces with simulated exit responses. This verifies setup behavior only. Physical router enforcement, ARM hardware, real ISP throughput and optional account pairing require separate tests.
