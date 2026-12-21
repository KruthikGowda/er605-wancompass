# A single home-status screen

Keep the existing monitor, Telegram and cloud metrics on the Pi; run lightweight
Node-RED services on the reused Android server; use the old tablet as a native
display. The Windows runner remains optional for verified wired speed tests.
Give Home Assistant an always-on host when ready rather than depending on a
desktop or attempting an unsupported Android installation.

Home Assistant currently recommends Raspberry Pi 4/5 with at least 2 GB RAM,
32 GB storage and Ethernet: [installation guidance](https://www.home-assistant.io/installation/raspberrypi/).
A 1 GB Pi already monitoring two WANs should not silently take on camera streams
and a second large application stack. A separate supported host also avoids
wiping the existing monitor's storage. Host selection and account pairing remain
owner decisions; no purchase or paid API subscription is authorized here.

| Device family | Candidate integration | What to verify first |
| --- | --- | --- |
| Wipro Home lights already linked to Alexa | Reuse existing Alexa routines/text commands initially; assess Tuya/Smart Life for direct light entities | Exact light model, supported account/app and whether migration needs re-pairing. Alexa compatibility alone does not establish direct Tuya access. |
| Samsung AC in SmartThings | Official SmartThings integration | Model/capabilities, account authorization and current API-plan requirement. Test on/off, mode, temperature and fan separately. |
| Alexa/Echo speakers | Official Alexa Devices | Actual model, supported account region and app-based MFA. Announcements, routines and media features vary. |
| Cast-capable speakers/TVs | Google Cast | Discovery, playback and volume; test the actual advertised model rather than treating every Cast service as a speaker. |
| Other network audio | DLNA DMR or a supported brand integration | Exact speaker model and supported controls. Ordinary Bluetooth speakers are not independent Wi-Fi devices. |
| Mi cameras | Model-specific supported integration/stream | Exact model, stock firmware and a supported stream. Do not assume generic Xiaomi camera support covers every India-market Mi camera. |

Primary references:

- [Wipro's supported app and voice-control setup](https://www.wiproconsumerlighting.com/blog/how-to-link-smart-lighting-to-alexa-and-google-assistant)
- [Tuya](https://www.home-assistant.io/integrations/tuya/): requires devices in Tuya Smart/Smart Life; Wipro account credentials alone are not equivalent.
- [SmartThings](https://www.home-assistant.io/integrations/smartthings/): current documentation lists an active paid SmartThings API plan; check availability/cost before proceeding.
- [Alexa Devices](https://www.home-assistant.io/integrations/alexa_devices/): routine buttons, text commands, announcements and supported media devices. This does not automatically import every third-party light as a native light entity.
- [Google Cast](https://www.home-assistant.io/integrations/cast/), [DLNA DMR](https://www.home-assistant.io/integrations/dlna_dmr/).
- [Xiaomi's maintained integration](https://github.com/XiaoMi/ha_xiaomi_home) and [legacy model-specific camera support](https://www.home-assistant.io/integrations/xiaomi/).

## Implementation order

1. Finish display reliability: fresh/old/unknown states, reboot recovery,
   charging/night dimming, explicit speed-test source and age, renewal-date
   entry, private diagnostic/cleanup rollback records.
2. Choose the Home Assistant host. Pair one real light and one AC with the owner
   present for sign-in. Prefer reusing current Alexa routines before moving an
   entire lighting account. Do not reset devices, change Wi-Fi, subscribe or
   migrate all lights as a diagnostic shortcut.
3. Connect a limited display/control API to Home Assistant. Show rooms, actual
   entity availability, brightness/color and AC state only after read-back
   works. Keep server administration credentials off the tablet. Add request
   acknowledgement/error feedback and avoid false optimistic success.
4. Add an **Attention** view: lost Internet checks, stale monitoring, a missing
   access point, unresponsive IoT devices, overdue renewals, low phone/tablet
   battery and PC-runner availability. Distinguish device unavailable from an
   Internet fault. Add Telegram reminder delivery only after date configuration
   is stored centrally with duplicate suppression and owner-tested timing.
5. Add restrained scenes: movie lighting, bedtime lights/AC, Internet recovery
   announcement. Keep manual controls and vendor apps usable during rollout.
6. Add cameras last, beginning with one low-bandwidth supported stream opened
   on demand. Avoid continuous multi-camera transcoding on the old phones/Pi.

## Speed measurement policy

Router counters establish current usage. A speed test establishes an observed
rate for one source, path, server and time. Prefer a recent, verified wired
result for each ISP; show daily phone Wi-Fi samples separately as experience at
that location. Never add simultaneous device results or select a historical
maximum as current capacity. A phone test without verified egress must not be
assigned to Primary or Secondary. Being beside an access point does not remove
its radio/device limitations.

A phone scheduler should reserve a bounded transfer budget, avoid overlap with
wired tests/busy links, use supported provider authorization and record failure
reasons plus age. On the inspected rootless Android server, raw battery sysfs
is inaccessible; do not pretend a charging guard exists without a supported
Android API. This work does not enable such a scheduler.

## Native network controls

The [household journeys](TABLET_JOURNEYS.md) map shared Home, family access,
owner controls, speed tests, device review and remaining live checks.
The panel can request a Wi-Fi test on the phone while the PC is off.
Automatic phone scheduling remains separate from scheduled dual-line Pi tests.
Phone results are never assigned to a line without evidence.

## What can be automated

| Equipment | Published interface and useful data | What still needs manual review |
| --- | --- | --- |
| [ER605](https://www.tp-link.com/us/business-networking/omada-router-wired-router/er605/v2.30/) | Standalone administration and monitoring capabilities depend on hardware and firmware. WANCompass currently reads the router's firmware-specific web forms. | Treat changes to preferences, device reservations, IPv4 pause and QoS as separate operations. No supported standalone general-purpose REST API was established. |
| [Omada Controller](https://support.omadanetworks.com/bd/document/139218/) | TP-Link documents Open API access, scoped credentials and a controller endpoint catalog. | Check the actual controller version and supported endpoints for each desired operation before migrating. Back up and rehearse configuration recovery before adoption. Controller adoption alone cannot establish complete traffic accounting. |
| [ES208G](https://www.omadanetworks.com/us/business-networking/omada-switch-agile/es208g/) | Port statistics, link state and port mirroring can help account for traffic that crosses this switch. | Confirm cabling. Access points connected directly to the router can exchange Internet traffic without traversing the switch. A switch mirror alone then misses their traffic. |
| [Deco M4](https://www.tp-link.com/nordic/support/faq/1842/) | Keep routing on the ER605 in AP mode. Use reachability checks and router port negotiation to detect faults. | Confirm Ethernet backhaul in the Deco app. No supported M4 API for complete Wi-Fi control was established. A responding node does not prove backhaul type. |

An always-on gigabit probe with enough processing capacity is the next step
for higher throughput measurements. Verify its per-line egress and performance
against a known wired result before relying on its readings. Keep storage
recovery separate from monitoring deployment. For fuller device attribution,
first draw every client path and decide where all traffic can be observed
without double counting or affecting forwarding.
