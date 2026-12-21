# Using the household dashboard

Home is the shared screen. The two cards show Internet reachability, traffic being used right now, data used today and the most recent successful test for each connection. Primary means WAN1 and Secondary means WAN2. A quiet line can show zero usage while Internet checks still pass.

```mermaid
flowchart TD
  H[Shared Home] --> S[Speed tests]
  H --> L1[Weather and local air quality]
  H --> I[Internet and Services]
  S --> G[Guest]
  G --> P[Check both connections from the Pi]
  G --> V[Check Wi-Fi at the Vivo]
  S --> F[Family sign in]
  F --> P
  F --> V
  F --> W[Wired test when PC is ready]
  H --> D[Devices, Groups or Review]
  D --> A[Owner code]
  S --> A
  A --> O[Owner Home and navigation]
  O --> R[Review new or unusual activity]
  O --> B[Devices and groups]
  O --> T[All speed tests]
  B --> C[Select action and duration]
  C --> E{Router checks pass?}
  E -->|Yes| Y[Review exact targets and reservations]
  Y --> Z[Confirm and check router response]
  E -->|No| N[Read reason and leave unchanged]
  O --> L[Lock and return]
  L --> H
```

| Journey | How to get there | What you can do |
| --- | --- | --- |
| Guest | Home → Weather or Speed tests | Tap the weather summary for local conditions and the forecast. Run a Pi check or test Vivo Wi-Fi without accessing the household device list. |
| Family | Speed tests → Family sign in → enter family code | Use the guest functions and request a wired measurement when the PC is connected over gigabit Ethernet. Home closes the private view. |
| Owner | Devices, Groups or Review → owner code, or Speed tests → Owner sign in | Open Home for the review count, the largest recorded user today and control availability. Inspect devices, use groups, run all tests or review a routing change. |
| Finish | Lock & return | Close the controls. Backgrounding or three minutes of inactivity closes the private view too. |

## Which speed should I read?

- **Run Pi check** attempts each available connection separately. The hardware can limit the result. Shared guest and family requests allow one per hour and three per rolling day. The owner uses the monitor's existing budget and cooldown. A 25 MB download and 10 MB upload per line uses about 70 MB for both lines before overhead.
- **Test Vivo Wi-Fi** uses the phone's wireless interface. It makes three parallel HTTPS transfers in each of two rounds per direction. It transfers about 36 MB including warm-up before overhead. One minute between attempts and 24 attempts in a rolling day limit accidental repeats. Failed attempts consume an allowance. The result represents Wi-Fi at the phone and the Internet route the router selected. It stays separate from both providers.
- **Test wired speed** needs the Windows runner. It can use 1.28 GB for both lines. The agent needs four data connections and a timing connection whose observed Internet address matches the intended line. Missing a matching route does not establish an ISP outage. An old successful result keeps its original date.
- Home and Performance choose the latest successful per-line result. The detailed speed view keeps the other source visible with its date. A failed Pi attempt leaves the previous success in place. Avoid running tests simultaneously.

## What keeps running with Windows off?

| Capability | Required equipment |
| --- | --- |
| Internet checks, usage collection, schedules, Telegram and remote metrics | Pi and router. Sending Telegram messages and cloud metrics needs Internet access. |
| Shared Home graphs and service status | Pi collector, Vivo status server and tablet |
| Local forecast, sunrise or sunset, UV and outdoor air estimates | Vivo status server and tablet. New weather samples need Internet access. |
| Device list, groups, reviews, owner actions and Pi tests | Tablet and Pi controller, with fresh router data for live actions |
| On-demand phone Wi-Fi test | Pi and Vivo, requested from the tablet or the authenticated Performance page |
| Wired PC test and PC-hosted LAN speed page | Windows runner online. An offline runner leaves old results dated. |

## Review and control

1. Use **Devices → All records** to include older identities and devices outside the current router list. Search, open a device, check its address with the owner and give it a recognizable name. A private Wi-Fi address can create another entry for the same phone.
2. Use **Today**, **This month** or **This year** to rank the bytes observed within the calendar period. Retained history can cover only part of the period. Ordinary counters and DPI intervals are separate. Missing traffic makes the ranking incomplete.
3. In **Review**, check unknown listed devices, first appearances in the last day, items marked for review and unexpected managed rule changes. An upload flag requires at least 500 MB in at least 30 observed minutes and a rate above five times the middle prior daily rate for the same source. It requires three prior days with an observed hour in the last week. These are prompts to investigate. They cannot identify a person or diagnose malware.
4. Group membership edits use a saved snapshot to detect conflicting changes. Review group routing separately after changing membership. Selecting a preferred connection allows fallback. An exclusive route, Internet pause and traffic priority each need their own support and verification.
5. Read the change preview before confirming a device or group action. Temporary route expiry can leave newly created reservations. A matching rule in the router does not prove the selected device actually changed paths.

## Before enabling automatic steering

A supervised PC trial should verify firmware, the current Ethernet adapter and lease, save the original rule and reservation state, and arm an independent recovery job on the Pi. Limit the trial to that single PC. Only create missing objects, prefer Secondary for the test window, verify new connections before and after the transfer and restore the prior state even on timeout or loss of the PC. Check that the temporary policy and any newly created reservations and group objects are gone. Do not automate repeat changes until this passes.

A separate pause trial requires a freshly confirmed spare phone, Wi-Fi with mobile data and VPN disabled, a verified IPv4 baseline and an independent recovery timer. Test new and established connections separately during a short pause, verify LAN access, then confirm recovery and compare the saved object inventory. Leave household devices protected and the feature locked after any inconclusive result. See [pause diagnostics](PAUSE_DIAGNOSTICS.md).
