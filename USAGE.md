# Using WANCompass

## First install on your own hardware

The local dashboard, monitoring, history, reports and installer are free. You need a wired Raspberry Pi or Linux host, two Internet connections and a router that can pin each of two source IPv4 addresses to a different WAN. The PC can be off. No cloud, container, router account or payment method is required for the core monitor.

On Debian 12/13 or a compatible Raspberry Pi OS installation, open an interactive terminal with Bash, curl, Python 3.11+, sha256sum, iproute2, systemd and sudo access. Check [router compatibility](docs/ROUTER_PROFILES.md) and choose two unused addresses outside DHCP. Then run one command as your ordinary user.

```bash
curl -fsSL --connect-timeout 5 --retry 3 https://raw.githubusercontent.com/KruthikGowda/er605-wancompass/main/install.sh | bash
```

The command executes the [public launcher](install.sh) from this repository. It fetches the latest stable release manifest, downloads that version's full source and checks its SHA-256 digest before extraction. The source stays in a new folder under your home directory. Save the path it prints. The wizard requests administrator access for installation. Do not run the initial download with sudo.

Both the checksum and source come from GitHub. This checks the download against the published file. It cannot independently authenticate a compromised publisher. To read the launcher before running it, download it first.

```bash
curl -fsSL --connect-timeout 5 --retry 3 https://raw.githubusercontent.com/KruthikGowda/er605-wancompass/main/install.sh -o wancompass-install.sh
less wancompass-install.sh
bash wancompass-install.sh --download-only
```

Review the extracted files and run `sudo python3 -m tools.setup` in that folder when ready. For a guided preview without package installs, WAN probes, address changes or service changes, use `bash wancompass-install.sh --plan`. Both options download source. From an existing source checkout, `python3 -m tools.setup --plan` works offline.

The command limits initial connection attempts and retries transient download errors. If no wizard appears, use the review-first steps above and check the curl output. A successful installation ends with a dashboard address. If a terminal reports a certificate or digest error, stop and verify your system clock, network and release. Never turn off certificate or checksum checks.

### Walk through the prompts

1. Confirm the router profile, wired interface, host address and prefix, and gateway. Pick two different line names. Enter each subscribed download speed in Mbps, or 0 if unknown.
2. Check the proposed probe addresses against your reservations, static devices and DHCP range. Your host keeps its usual address. A silent ping cannot establish that an address is free.
3. Choose localhost for the dashboard unless you have a trusted, firewalled LAN. LAN access uses HTTP. Never publish the control interface on the Internet.
4. Add the two printed source rules in your router, each pinned to one WAN without fallback. The guide cannot set them for you. On a NetworkManager host you can approve adding the two addresses to the wired connection. Have console access in case a reapply interrupts SSH.
5. Approve the exit check only when ready. Four direct HTTPS requests to ipify disclose the two public addresses to that service. Shared or unstable exits stop guided setup. Check the ISP order independently. Two different addresses do not prove correct failover.
6. Confirm installation, wait for the offline tests and save the generated dashboard password. Decline optional integrations to keep the setup local. Regular Internet probes and optional transfers use data. ISP charges and equipment costs depend on your own arrangements.

## Open the dashboard

The username is `netpulse`. Use the address printed by the installer on the monitor itself. For a localhost-only installation, open a tunnel from your laptop, replacing `USER@MONITOR` with your Linux account and host.

```sh
ssh -NT -L 8080:127.0.0.1:8080 USER@MONITOR
```

Open [Overview](http://127.0.0.1:8080/) in that browser. If you chose LAN access, use the monitor's management IP and port 8080 from a device on your trusted network. Neither probe address is the preferred dashboard address. Closing the tunnel leaves the monitor running.

| Question | Where to look |
| --- | --- |
| Is the Internet working? | **Overview** shows both lines. Give startup checks time to finish. Read the DNS and HTTPS results alongside ping. |
| Why do speeds look low? | **Performance** separates measured speed from current traffic. A quiet network can be near 0 Mbps. Check which machine tested and when. |
| Which line has been more reliable? | **History** shows latency, jitter and packet loss over time. Gaps mean missing samples. |
| Can I send evidence to my ISP? | Open the [30-day report](http://127.0.0.1:8080/report?days=30) or [CSV](http://127.0.0.1:8080/api/report.csv?days=30) and review the contents before sharing. |
| Why are device controls missing? | **System** shows the selected profile. Device inventory and counters need a configured ER605 adapter. Controls are separately gated. |

A line can respond to ping while web access fails. Inspect the reported reason, then compare a real client on that line. Check cabling, DNS and provider status before changing router settings. The dashboard cannot confirm an expired plan or a data cap by itself.

## Everyday maintenance

```sh
systemctl is-active netpulse
systemctl is-enabled netpulse
sudo journalctl -u netpulse -n 40 --no-pager
```

Keep logs private. Settings live in `/etc/netpulse/config.toml` and history in `/var/lib/netpulse/netpulse.db`. See [configuration](docs/CONFIGURATION.md) before edits. Back up the database using SQLite's backup facilities and protect credentials separately. Check for pending timed controls before stopping or restarting the service.

- **Forgot the password** — From your source folder run `sudo python3 tools/web_setup.py --reset`, save the new password privately, then restart with `sudo systemctl restart netpulse`.
- **Existing installation** — Use the [upgrade guide](docs/SETUP.md#10-upgrade-and-back-up). The bootstrap is a first-install helper and will not replace an existing config.
- **Cancelled setup** — The source folder and installed packages remain. Successful alias changes persist. If retiring the probe addresses, use the exact removal instructions printed by the wizard and review the two router rules you added.
- **Try without a router** — Run `python3 -m tools.demo` from the source root. Stop the simulation with Ctrl+C before starting a real service on the same port.
- **Want more** — Read [Telegram setup](docs/TELEGRAM.md) or [local history options](docs/DEPLOYMENT.md). External hosting, commercial subscriptions and rented VPS instances are optional and can incur charges. The installer provisions none of them.

Still stuck? Start with [troubleshooting](docs/TROUBLESHOOTING.md) and [support](SUPPORT.md).
