# Home panel for an older Android tablet

This optional display runs independently of the Windows speed-test runner.
The Pi forwards a fixed set of numeric monitoring metrics to an authenticated
HTTPS API on the Android/Termux server. The native tablet app reads that API.
Node-RED keeps its own service and authentication. An optional second HTTPS
connection goes directly to the Pi for the [tablet controls](../../docs/TABLET_JOURNEYS.md).
Installing the panel does not modify router rules.

The native app requires Android 7.1/API 25, uses no WebView or third-party Android
runtime, and requests only Internet, network-state and boot permissions. It can
be selected as the normal Home app, with a boot receiver for recovery. Android
settings and the Home-app chooser remain available through owner Display settings. The display
stays awake while charging, sleeps normally on battery and dims from 23:00–07:00.

See [Household monitoring and recovery](../../docs/HOME_RESILIENCE.md) for the dual-source display, local Wi-Fi sampling, reports, call mode and encrypted backup setup.

## What the numbers mean

- **Primary / Secondary** are display names for the existing WAN1/WAN2 IDs.
- **Using now** is traffic usage, not maximum Internet capacity. Zero is normal
  while idle. The green/amber graph shows received/sent traffic.
- A **speed test** is a separate historical observation with its source and age.
  Results older than 24 hours are explicitly labeled old. A Wi-Fi result must
  never be added to a wired result, or assigned to an unverified WAN.
- Cable negotiation at **1 Gbps** does not establish Internet throughput.
- A Wi-Fi point responding to a probe does not establish Ethernet-backhaul
  topology or wireless-client throughput.
- Expired Pi observations become unknown. Saved tablet observations are marked
  when the API cannot be reached; they do not establish current health.
- Renewal dates are owner-entered reminders, not billing/quota detection. Set
  or clear them under **Owner Home → Display settings → Set renewal dates**. Tablet-local reminders are
  retained across app updates and are not yet sent through Telegram.

## Setup

Keep all device addresses, credentials, inventories, certificates, signing keys
and build output outside the repository. Use owner-controlled private directories
and restrictive permissions. Do not commit a preconfigured APK.

1. On the Termux server, install `server.js`, `wifi.js` and `weather.js` in a private application directory.
   Configure a TLS certificate/key with a matching hostname/IP SAN, two different
   random tokens (at least 32 characters), and a private state directory.
2. Supervise it as a separate runit service, for example `vivo-homepanel`, with
   bounded rotating logs. Preserve existing Termux Boot/server services.
3. Install `collector.py`, its config and the public TLS certificate under the
   ordinary Pi account. The collector reads only `127.0.0.1:9186/metrics` and
   pushes every 10 seconds. Use an exclusive `flock` plus reboot/minute cron
   recovery, preserving the previous crontab. Do not run it as root.
4. Build and sign the Android release with `build_android.py`. The script uses
   Android SDK build tools 36.0.0 and platform 30 stubs. Supply the signing
   password through `PANEL_SIGNING_PASSWORD`, not command-line arguments.
5. Provision the app-private `files/config.json` with `server` and `readToken`,
   using only already-authorized device administration. Preserve app ownership,
   mode 0600 and SELinux contexts. The APK contains only the public TLS trust
   certificate, never a token/private key. Select the app as the normal Home app.

Example server config, with documentation-only addresses:

```json
{
  "cert": "/private/server.crt",
  "key": "/private/server.key",
  "readToken": "REPLACE_WITH_SEPARATE_RANDOM_READ_TOKEN",
  "writeToken": "REPLACE_WITH_SEPARATE_RANDOM_WRITE_TOKEN",
  "automationCredentials": "/private/node-red-monitor.json",
  "stateDir": "/private/panel-state",
  "bind": "0.0.0.0",
  "port": 8443,
  "plans": {"WAN1": {"renewalDate": "2027-01-31"}}
}
```

The automation credential file uses `monitorUsername` and `monitorPassword` for
the existing Node-RED `/healthz` endpoint on loopback port 1880. The optional
server-config renewal dates use India calendar days. Tablet-local dates override
them on that display.

Collector config keys are `url` (such as `https://192.0.2.10:8443/v1/metrics`),
`certificate` (the public TLS certificate path) and `writeToken`. App config
keys are `server` (without a trailing slash) and `readToken`.

Both clients validate TLS and hostnames. Do not use insecure certificate flags,
forward the API through the router, or expose old Android network debugging.
Keep the fallback launcher, keyboard, Settings, providers, permission/installer
services, Wi-Fi/Bluetooth stack and security/update infrastructure intact.

## Local weather on the shared display

To enable the optional forecast, add a `weather` object to the private phone
server configuration with a short `city` label and numeric `latitude` and
`longitude` for the nearest town. Use the town center and keep the coordinates
out of git. This display uses India Standard Time. Restart only the panel service.

The phone requests [Open-Meteo weather](https://open-meteo.com/en/docs)
and [CAMS air quality via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api)
every 15 minutes. Requests include coordinates rounded to two decimal places.
The label stays local. The weather provider sees the phone's public egress
address. The free endpoints are for [noncommercial use](https://open-meteo.com/en/terms).
No GPS permissions or extra PC services are needed.

Tap the weather strip or **Weather** to see six upcoming hourly forecasts
and five calendar days. The three-hour rain figure is the highest hourly
probability in the next three forecast slots. Air quality uses the US AQI
scale and regional PM2.5 estimates. These are outdoor model values, not
readings from a sensor at home. Weather older than 90 minutes is marked
saved, air estimates expire after three hours and weather expires after a day.
The private cache survives restarts and keeps a failure of one feed from
erasing the other. Remove the weather configuration and restart the service
to stop external requests.

## Optional controls

The separate LAN listener is off until `/etc/netpulse/tablet/settings.json` exists.
Use a service-readable, owner-managed file and keep the listener LAN-only.
Set `bind`, `port`, `cert`, `key`, an explicit `clients` list of allowed LAN
addresses, and `auth` pointing to a separate dashboard-format password hash
file for username `owner`. The optional `roles` object maps `guest` and
`family` to independent hash files using those usernames. Use a long random
guest secret. The shared keypad uses eight digits for the family username and
ten for the owner username. Generate independent random numeric codes of those
lengths. The Pi validates the complete credential before showing private views.
Keep the family and owner codes off the tablet.

Provision app-private `controller.url` (HTTPS origin without a trailing slash),
`controller.crt` (the corresponding public certificate) and `guest.key` under
the same ownership and permissions as the app's status configuration. Keep
the certificate SAN and allowlist current. Disable Android network debugging
when administration is complete, especially on old ROMs without ADB authentication.

For optional Wi-Fi tests, give the phone server a separate random `speedToken`
of at least 32 characters. Under `phone` in the Pi's tablet configuration set
`host`, `port`, `certificate` (path to the phone's public certificate) and
`token` (the same speed-only secret). Restart the panel service and monitor.
The dedicated endpoint accepts only an authenticated empty POST and tests a
fixed destination using the phone Wi-Fi address. It needs no root access.
See [Cloudflare's speed testing project](https://github.com/cloudflare/speedtest)
for the measurement endpoints. Public test traffic discloses the egress IP
to the provider. The bounded samples are independent of its full browser test.

For optional paired tests, configure `paired_mac` under `phone` only after
reviewing the exact address and authorizing the single-phone preferences.
The tablet owner must review a fresh plan before a manual pair. The first
run can create a persistent reservation and managed address objects. It
leaves the reusable policy disabled on return to Auto. Current-line tests
by guests and family have no router write authority.

Set `phone.times` to an array of local 24-hour times only for an authorized
schedule. Omit it to disable scheduling. Paired schedules require a successful
confirmed pair on the configured identity and an existing reservation.
They skip busy links and consume up to about 72 MB per pair. A change to
firmware, group membership, address, ownership of a rule or routing status
can stop testing. Check the reported status and route before repeating.
The Pi stores a restoration record before it changes the route and retries
after service restart. Its timed preference is a second fallback. Leave the
monitor and tablet controller running through recovery. A Pi outage can delay
restoration. No strict routing or pause rules are used.

Verified Wi-Fi samples are stored separately from the wired and Pi histories.
The temporary public addresses used for comparison stay out of the dashboard,
database and metrics. The phone's local status file retains only the latest
unassigned Wi-Fi sample. The Pi supplies verified history and comparison data.

To disable commands, remove the optional listener configuration from its
active path and restart the monitor. Remove the phone's speed token and
restart its panel service. Existing status collection can continue.

## Validation and rollback

```powershell
python -m unittest tests.test_homepanel -v
$env:OPENSSL_BIN = 'C:/Program Files/Git/usr/bin/openssl.exe'
node --test tools/homepanel/test_server.js tools/homepanel/test_weather.js
python -m unittest discover -s tests -t .
python -m tools.demo
```

The demo is a long-running simulated service: smoke-test its page, then stop that
specific demo process. It does not replace the real monitor.

On the selected device, verify guest cards, keypad correction, both roles,
owner-only Inspector and display settings, logout, date-picker cancel/clear,
charging behavior, normal Home launch and reboot. Briefly stop only the new API
with an independently armed restart; confirm the display marks data old/unknown
and recovers automatically, while Node-RED uptime continues. Verify fresh Pi
metrics after collector recovery. A physical PC-off observation is a separate
owner test; architecture alone does not prove that duration.

App cleanup should disable explicitly reviewed optional packages for user 0,
retaining APKs and data. Save each prior state privately. Restore with
`pm enable --user 0 PACKAGE` only for a package previously enabled; never
mass-enable firmware packages or delete `/system` files.

To remove this feature, restore the previous Home choice, disable/remove the
panel app, stop its dedicated runit service, and remove only the marked panel
cron block and its collector. Restore the saved prior crontab when appropriate.
Do not stop or alter the network monitor, Telegram, metrics exporter or Node-RED.

## Current limits

Smart-device control requires a real Home
Assistant integration and owner account authorization. Keep the phone on
home Wi-Fi and charged. Its background service cannot verify battery health.
