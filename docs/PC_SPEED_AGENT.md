# Desktop speed agent

The desktop agent starts after Windows sign-in through the current user's
Startup shortcut. It runs without elevation. The supervisor restarts its own
worker after an unexpected exit and replaces a worker whose heartbeat has
stopped for ten minutes. Lock files prevent duplicate supervisors and workers.

Run `monitoring/startup.ps1` from an installed monitoring directory after copying
the agent, supervisor and shared metric formatter. The full setup script also
registers this shortcut. A working SSH key and pinned host key are required.

The agent checks for exactly one physical, private-profile gigabit Ethernet
adapter. It refreshes its IPv4 source every two minutes, including after sleep
or DHCP changes. When the address changes, it updates the local LibreSpeed
binding without changing router configuration. Wi-Fi and slower adapters remain
ineligible for the wired capacity measurement.

A connected agent can still be unable to test. The dashboard identifies Ethernet
failure, busy links, route verification failure and missing counters separately.
A missing heartbeat becomes **PC agent offline** after 90 seconds. Pi monitoring,
Telegram and cloud metrics continue. Historical speed results keep their dates.
Cloud metrics include PC availability and the time of its last heartbeat.

The daily schedule checks after 04:00 and retries while awake. It skips a path
already measured that day and reserves transfer data before each test. The
Pi's verified measurements provide a lower bound on a recovered local budget.
A matching WAN route is verified before and after the transfer.

## Reusing other hardware

A spare Android tablet can display the authenticated local or cloud dashboard.
A spare phone can help compare Wi-Fi coverage at different locations. Wired
capacity tests require verified USB host, Ethernet-driver and link support.
USB-C alone does not establish the USB data rate or gigabit throughput. Battery
management can suspend background network jobs, so Android requires a separate
availability and charging assessment before use as a permanent runner.

For an independent wired runner, a Raspberry Pi with native gigabit Ethernet or
a small wired computer is a straightforward migration path. The existing Pi 3B+
remains suitable for lightweight monitoring, while its Ethernet path limits
throughput to about 300 Mbps.

See [Android background limits](https://developer.android.com/training/monitoring-device-state/doze-standby)
and [Raspberry Pi Ethernet specifications](https://www.raspberrypi.com/documentation/computers/getting-started.html).
