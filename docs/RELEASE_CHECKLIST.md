# Public release checklist

## Source and privacy

- Start a release branch at the public default branch. Import only reviewed source changes. Do not push the private
  development history, its reflogs, dangling objects, or production archives.
- Run `python tools/publication_audit.py` against the staged snapshot. Its output contains file
  paths and finding categories, not matched secrets. A private `--deny-file` outside the repository
  can add operator-specific identifiers; never commit that file.
- Review examples, test fixtures, binary assets, author metadata, and commit messages manually.
  The automated audit is a guard, not proof that all sensitive data is absent.
- The generated `tests/fixtures/fake-router.pem` is a disposable loopback test identity. Never use
  it for a real router or service. Other private keys, runtime databases, config, exports, auth files,
  credentials, and logs must stay outside the repository.

## Verification

Use Python 3.11+, the `.[ha-validation]` extra, Node.js with `node --test`, OpenSSL and Docker Compose. Work from a clean checkout. Use private temporary directories outside it.

```sh
python3 tools/publication_audit.py
node --test tools/homepanel/test_server.js tools/homepanel/test_weather.js
tmp=$(mktemp -d)
for profile in home vps; do
  python3 -m tools.deployment "$profile" --output "$tmp/$profile"
  (cd "$tmp/$profile" && docker compose config --quiet)
done
```

Smoke-test `python3 -m tools.demo` on loopback. Confirm both WAN paths on `/api/wired` with the desktop disconnected. Validate the actual Linux services and reboot recovery separately before claiming host acceptance.

- Run `python -B -m unittest discover -s tests -t .` on the exact snapshot.
- Run `python tools/validate_home_assistant.py` with the optional validation dependencies installed.
- Verify installation and startup on the target host without replacing its private config.
- Record live acceptance separately from simulated test results. Publish model/firmware and generic
  outcomes, never household inventory or credentials.
- Keep Internet controls disabled until the deployment passes every gate in
  [Internet controls](internet-controls.md). A public release does not complete those gates.

## Launcher compatibility

See [Testing](TESTING.md) for clean guest acceptance and separation from any installed service.

- Keep a single `wancompass-X.Y.Z.tar.gz` entry in the latest release's `SHA256SUMS` with lowercase SHA-256, two spaces and the exact filename. Publish the corresponding `vX.Y.Z` tag. Include the matching top-level directory and no links or special files.
- On a disposable systemd host run the bootstrap tests, then check `bash install.sh --download-only` and `bash install.sh --plan`. Keep the current stable installer compatible with the previous release until the new assets are public.
- Verify the public command anonymously after publishing. Check dashboard authentication, both path records and persistence across reboot. Record simulated exits separately from real gateway acceptance.

## Publication

- Confirm the project name, repository destination, MIT licensing, and reviewed snapshot with the owner.
- Open a release PR with local results and limitations. Respect branch protection. Compare the merged tree to the reviewed snapshot before tagging. Build the wheel once, install it outside the source tree, verify static assets and publish checksums with the release. Download and verify the public artifacts.
- Add descriptive repository topics: `tp-link`, `er605`, `omada`, `dual-wan`, `raspberry-pi`,
  `network-monitoring`, and `telegram-bot`.
- Use a clear description mentioning TP-Link ER605, dual-WAN monitoring, smart routing, and
  device controls. Describe firmware limits and opt-in behavior near the top of the README.
- Follow [CONTRIBUTING.md](../CONTRIBUTING.md), [SECURITY.md](../SECURITY.md), and
  [AGENTS.md](../AGENTS.md) for subsequent changes and AI-assisted contributions.
