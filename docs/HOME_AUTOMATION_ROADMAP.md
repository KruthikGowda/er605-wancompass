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

## Native network controls: what is still missing

The new tablet connection exports numeric monitoring data only. It has neither
device inventory nor authority to call the existing WANCompass control APIs.
There is no tablet hardware limitation preventing a touch-friendly controller,
but adding buttons alone would not implement or verify the underlying actions.

| Requested tablet action | Existing backend | Remaining work |
| --- | --- | --- |
| Run a wired speed test | `POST /api/wired`, with offline/busy/cooldown feedback | Scoped authenticated tablet-to-Pi command path, queue/progress/results UI. Do not substitute the Pi-limited test and label it wired-PC capacity. |
| Inspect devices and traffic | `/api/devices`, `/api/devices/traffic` | Private inventory API, native selection/detail UI and clear accounting coverage/freshness. Missing router-accounted traffic must stay unavailable rather than zero. |
| Group/ungroup devices | `/api/device-groups` and save/delete endpoints | Group editor with existing uniqueness rules, history and read-back; group editing itself must not silently change routes. |
| Prefer Primary/Secondary/Automatic | Route preview/apply endpoints and consolidated action controls | Device protection, reservations, firmware readiness, review/confirmation token, actual router read-back and timed restoration. |
| Pause/resume with a timeout | Pause preview/apply and recovery controls | Existing enforcement validation still governs availability. IPv4-only scope, watchdog, timed recovery and protected infrastructure remain mandatory. |
| Device priority or bandwidth caps | Advertised as `qos_priority: not_ready` | A separately verified ER605 QoS implementation. WAN preference is not bandwidth priority. Do not show an enabled control before this exists. |

Use a narrow authenticated action bridge, not a general URL proxy or root shell.
Preserve origin/authentication checks and preview/apply actor binding. Keep
administration secrets on the Pi, use separate tablet operator authorization
(for example an owner-unlocked control session), and never treat the read-only
display token as router authority. A shared wall display also needs an idle
control lock and a clear escape route.

The next controller release should begin with device inspection, groups and
wired-test requests. Route/pause buttons should reflect actual readiness and
offer review/confirmation only when the existing backend permits them. Live
router enforcement trials remain separate owner-authorized operations; this
display release performs none.
