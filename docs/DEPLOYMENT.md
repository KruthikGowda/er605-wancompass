# Where to run WANCompass

| Goal | Always on at home | Other machines |
| --- | --- | --- |
| Monitor both WANs, use the dashboard and send Telegram alerts | One wired Linux host running `netpulse.service` | None |
| Keep private long-term graphs on the same machine | Same host plus the `home` history profile | None |
| Store history on a VPS | Same native monitor and an outbound SSH tunnel | Linux VPS with the `vps` history profile |
| Use a managed metrics store | Same native monitor and Alloy | [Grafana Cloud](CLOUD_MONITORING.md) |
| Add a physical measurement point | Same native monitor | Optional [wired PC](PC_SPEED_AGENT.md) or [Wi-Fi phone and tablet](HOME_RESILIENCE.md) |

**Start with one home server.** It runs the API, SQLite, dashboard, health and speed checks, and optional Telegram bot. A desktop can be off. A speed result reflects the hardware and path that produced it. An external VPS alone cannot select the two local WAN paths, see LAN clients or measure home Wi-Fi.

The two optional Linux Compose profiles below run Prometheus and Grafana only. They consume the same fixed-label metrics and share the same dashboard. A VPS receives traffic totals, performance, availability and host readings. No dashboard password, control API, client list or router login needs to leave the LAN. Keep both hosts private and trusted. A tunnel outage creates a gap in remote history. Local monitoring continues.

**Cost** — Choose native monitoring on existing hardware for a free setup. Rented VPS instances, metered connectivity and external cloud plans can incur charges. No external service is provisioned automatically.

## 1. Install the home monitor

Use the [setup guide](SETUP.md) for an existing Pi or wired Debian host, including the two source addresses and path verification. Review the network interface before running the address helper. Keep router writes disabled. Use a stable release from the [downloads page](https://github.com/KruthikGowda/er605-wancompass/releases). The full source includes installation scripts, systemd units and companions. The Python wheel includes the core runtime and web assets only.

Verify `systemctl is-active netpulse` and sign in on the trusted LAN at `http://MONITOR:8080/`. Visit `/performance` for observations. Missing optional sensors can show “No sample”. The desktop agent should show offline if absent. For SSH-only dashboard access, configure `web.host` as `127.0.0.1` and use `ssh -NT -L 8080:127.0.0.1:8080 USER@MONITOR`. Never expose the HTTP dashboard to the Internet.

**Stop here for the smallest installation.** The monitor keeps its own history. For extra graphs, enable the loopback exporter on the home host. Before a restart check pending timed router operations as described in [Setup](SETUP.md).

```sh
sudo touch /etc/netpulse/cloud-metrics.enabled
sudo systemctl restart netpulse
curl -fsS http://127.0.0.1:9186/metrics | grep '^wc_monitor_export_ok '
```

Wait for a complete monitoring cycle. A value of 1 means fresh data. A 0 means the monitor is stale or starting up. It does not count online WANs.

## 2. Choose a history location

Use Linux, Python 3.11+, Docker Engine and the Compose plugin on the **history host**. Check the pinned images support its CPU, especially on older Pi systems. Allow room for Grafana, image layers, logs and headroom beyond the Prometheus retention target of 30 days or 2 GB. The stack uses Linux host networking to reach loopback. Use a dedicated trusted host. Keep ports 9090 and 3270 free, including from the optional desktop stack.

**Home** runs both containers beside the native service. Skip the tunnel. Choose `profile=home` in step 3.

**VPS** runs only the two history containers remotely. Choose `profile=vps` in step 3. Set up the following SSH path first.

1. On the VPS, use a dedicated non-admin forwarding account with a separate key. Restrict that account in sshd to remote TCP forwarding, `PermitListen 127.0.0.1:19186`, `GatewayPorts no`, `AllowStreamLocalForwarding no`, `MaxSessions 0`, no agent forwarding and no TTY. Validate the SSH configuration before reloading it. Keep a separate administrative session available. Deny inbound access to all application ports.
2. On the home host, configure the unprivileged tunnel user's SSH alias `wancompass-history` with the VPS host, forwarding user, `IdentitiesOnly yes` and a dedicated identity file. Verify the VPS host key through a trusted channel and add it to this user's known hosts. The service uses non-interactive SSH and rejects unknown keys.
3. From the release checkout as that user, install the optional user service. Linger keeps it running after logout and at boot.

```sh
install -Dm644 deploy/wancompass-tunnel.service ~/.config/systemd/user/wancompass-tunnel.service
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now wancompass-tunnel.service
```

On the VPS, verify `curl -fsS http://127.0.0.1:19186/metrics | grep '^wc_monitor_export_ok 1'`. Check `ss -lnt` to confirm 19186 binds only to loopback. The service forwards only the metrics endpoint. Never forward the ER605, tablet or admin interfaces.

## 3. Generate and start the stack

On the chosen history host, unpack the same release and run from its root. Set exactly one profile. The output must be a **new directory outside the checkout**.

```sh
profile=home  # change to vps on the VPS
bundle="$HOME/wancompass-history"
python3 -m tools.deployment "$profile" --output "$bundle"
(cd "$bundle" && docker compose config --quiet && docker compose up -d)
```

The generator writes the provisioning files, dashboard and a random initial Grafana password. Read `.env` privately as the installing user. Docker administrators can inspect container environment variables. Never share the file or unredacted Compose output. The password initializes a new Grafana volume once. Save it in a password manager and change it after first login.

After a minute run `python3 -m tools.deployment check` from the source checkout on the history host. It checks Grafana database health and a successful fresh Prometheus scrape. Confirm that 3270 and 9090 bind only to loopback. From your workstation, use your normal SSH account for viewing.

```sh
ssh -NT -L 3270:127.0.0.1:3270 USER@HISTORY_HOST
```

Open [Grafana](http://127.0.0.1:3270) and sign in as `admin`. Confirm timestamps advance on both lines. A missing PC, router counters or phone can leave individual panels empty. Test recovery by stopping the tunnel briefly, checking for stale data and restarting it. No router or ISP interruption is needed.

## Upgrade, stop or roll back

- Preserve the installed config, credentials, SQLite backup, history bundle, SSH trust and named Docker volumes. Check the [changelog](../CHANGELOG.md). For a new bundle use a new directory. Keep the same project name and only one active bundle. Existing Grafana volumes retain their own password. Review image migrations and take volume snapshots before upgrading.
- Run `docker compose down` in the active bundle to stop history without deleting data. Run `docker compose up -d` in the previous bundle to revert, restoring compatible volume snapshots if needed. Avoid `down -v`.
- To retire a VPS tunnel use `systemctl --user disable --now wancompass-tunnel.service` on the home server, revoke its dedicated key and remove its SSH configuration. Remove the exporter marker and restart the monitor only when no other consumer needs it.
- For monitor upgrades and rollback use [Setup](SETUP.md). The [release checklist](RELEASE_CHECKLIST.md) separates offline validation from operator acceptance.
