# Household monitoring and recovery

The native display has two independent data routes. It reads the Vivo panel over pinned HTTPS for live graphs, automation and weather. Its existing read-only guest identity reads the Pi directly for check results, reasons, dates and reports. Home can use recent direct results for 65 seconds during a phone outage. The saved report stays dated and missing samples never count as successful checks. No PC is involved in these paths.

## Home and Activity

- Tap a line to inspect live usage and the last measured speeds. A local transfer is a separate test from the Vivo to the Pi. Its throughput depends on both hosts and includes Wi-Fi, request and TLS overhead.
- Call quality is an estimate. Steady needs all available web checks plus low loss, jitter and round-trip delay. Variable starts at 1% loss, 20 ms jitter or 100 ms delay. Unstable starts at 3%, 40 ms or 200 ms. A failed or incomplete check overrides the estimate. Historical wired delay under load is displayed separately.
- Family and owner can open Speed tests to skip scheduled Pi and phone tests during a 45-minute call. End call mode restores the schedule. Skipped slots are consumed. Manual tests and monitoring remain available. The optional PC has its own schedule.
- Weather has a six-hour clothes reminder. The Home message uses a fresh hourly forecast with a 50% threshold. This is a local reminder based on a forecast. It has no emergency warning function.
- Activity compares the last 30 days of completed minute records, excluding missing and unknown buckets. Offline runs break at gaps. BAD and DEGRADED are responding states in this comparison. The report tracks concurrent offline minutes and the minutes when one line was healthy and its peer offline. It cannot confirm actual failover, identify who caused an outage or establish a service credit.
- Owner Home can save line-specific plain text reports in the application's external Documents folder. The export includes up to six recent offline periods per line and numeric web-check observations from the latest twelve transitions across both lines. It excludes inventory and network addresses. Files are readable by other apps with storage access on older Android. No reports are sent automatically.
- Compare previous-day WAN and device byte totals only as an accounting diagnostic. Device sampling may miss or double count traffic. Do not infer a person's consumption from an incomplete sample.

## Pi and Vivo

Deploy the tablet source with its existing signer. Install the matching server.js, wifi.js, weather.js and recovery.js together. The panel service must run independently of Node-RED. Set home_observer to true in the Pi's protected tablet settings to opt in to an observer with a configured phone. The observer checks peer metrics once a minute. A short local sample transfers 2 MiB every 15 minutes when idle, subject to quiet mode, transfer locks and traffic thresholds. The local median starts with four previous samples and uses at most 24 hours of history. A drop below 55% of that median is a prompt to investigate. It is not evidence of an ISP fault.

For the cloud heartbeat evaluate the following instant Prometheus expression once per minute and alert when above zero for one additional minute.

    1 - (max(max_over_time(wc_monitor_export_ok[5m])) or vector(0))

This assumes a single home per stack. Scope the selector to the right job if multiple homes use one stack. The independent observer can report missing telemetry. Its notification destination must be configured separately. Keep the Pi Telegram credential local.

## Optional encrypted backups

Use a private owner-only directory outside the checkout to hold an RSA backup key and corresponding public X.509 certificate. Keep a second protected offline copy of the key. Send only the public certificate to /etc/netpulse/recovery.crt and the phone server's script directory as recovery.crt. Use a separate high-entropy recoveryToken of at least 48 characters in both protected settings files. Keep it separate from speed and status credentials.

The supplied systemd service assumes the standard Pi database path, an existing mode 0700 /var/backups/wancompass-home directory and the installed script at /opt/netpulse/tools/homepanel/recovery.py. Before upgrading, set `collectorDirectory` in the protected `/etc/netpulse/tablet/settings.json` to the absolute path of a dedicated collector directory if you want those files included. Omit it to skip collector files. Use a trusted directory without symlinks. The backup includes top-level Python, JSON, certificate and shell files there. Check the fixed Termux flow and boot paths in recovery.js first. Both hosts need OpenSSL CMS. The Pi makes a SQLite online copy, runs quick_check and seals selected settings and database files. The Vivo seals flow and panel settings. The transfer uses pinned TLS, a dedicated token, fixed sizes and SHA-256 checks. The phone accepts one successful exchange per hour. The timer runs daily at 04:20 local time with up to two minutes of jitter. Each host retains the latest seven dated copies of both archives. Activity reports the last completed exchange. A timestamp does not establish that decryption works.

The archives contain secrets. Never share them, put them in a checkout, or restore a file of unknown origin. CMS encryption here provides confidentiality. Transfer checksums do not protect against later malicious replacement. Keep a separate trusted copy. These are selected recovery files, not bootable disk images or complete NAS, router, cloud or tablet backups.

For a rehearsal, use isolated storage with no running monitor or outbound integrations. Verify both copies have identical digests. Decrypt the local CMS files with the matching private key and certificate, inspect the tar members before extracting, run SQLite integrity_check and parse the Node-RED flows. Never launch restored flows or start router controls during a rehearsal. For a real restore, review stale jobs, pending operations, pair state and credentials before starting services. Reinstall dependencies and confirm current firmware and device identity before enabling any control.

To roll back, disable the backup timer, preserve existing archives, restore the saved Pi and Vivo modules and settings, and restart their individual services after checking that no timed action or recovery is in progress. Rebuild a previous tablet release with the original signing key and a compatible version code. Preserve the existing app data. Check that Android Home, normal monitoring and cloud delivery recover. Disable legacy network debugging after maintenance.
