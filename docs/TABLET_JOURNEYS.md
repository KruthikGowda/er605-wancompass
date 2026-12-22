# Using the household dashboard

Home is the shared screen. The two cards show Internet reachability, traffic being used right now, data used today and the most recent successful test for each connection. Primary means WAN1 and Secondary means WAN2. A quiet line can show zero usage while Internet checks still pass.

```mermaid
flowchart TD
  H[Shared Home] --> S[Guest speed tests]
  H --> I[Tap a card for details]
  S --> P[Run Pi or Vivo checks]
  H --> A[Sign in with keypad]
  A -->|Rejected| A
  A -->|Family| F[Speed tests including wired PC]
  A -->|Owner| O[Owner Home]
  O --> B[Inspector]
  O --> T[Speed tests]
  T --> Q[Test Vivo on both]
  Q --> V[Review the phone and confirm]
  O --> D[Display settings]
  B --> R[Devices, groups and review]
  R --> C[Select a target and action]
  C --> E{Router checks pass?}
  E -->|Yes| Y[Review exact targets and reservations]
  Y --> Z[Confirm and check router response]
  E -->|No| N[Read reason and leave unchanged]
  O --> L[Log out]
  F --> L
  L --> H
```

| Journey | How to get there | What you can do |
| --- | --- | --- |
| Guest | Tap a Home card or Speed tests | Check weather, Internet or services. Run a Pi or Vivo test without seeing the household inventory. |
| Family | Sign in → family code → Sign in | Request a wired test when the PC is connected over gigabit Ethernet. |
| Owner | Sign in → owner code → Sign in | Open Home, Inspector or Speed tests. Owner Home includes Display settings for renewal reminders, brightness and Android settings. |
| Finish | Log out | Return to shared Home. Backgrounding or three minutes of inactivity closes the private view too. |

The keypad masks the code. Delete corrects the last digit and Clear starts over. No role selection is needed. Enter the complete code before tapping Sign in. Only the Pi can approve the requested access.


## Which speed should I read?

- **Run Pi check** attempts each available connection separately. The hardware can limit the result. Shared guest and family requests allow one per hour and three per rolling day. The owner uses the monitor's existing budget and cooldown. A 25 MB download and 10 MB upload per line uses about 70 MB for both lines before overhead.
- **Test Vivo Wi-Fi** checks the current path. It uses three parallel HTTPS transfers in each of two rounds per direction. Each check uses about 36 MB before overhead. Allow a minute between attempts and up to 24 in a rolling day. Failed attempts count too. The Pi identifies a provider only when all measurement connections keep their original sockets and agree with the same distinct WAN address before and after the test.
- **Owner → Speed tests → Test Vivo on both** checks the current line first. Review the exact phone, address and reservation before confirming. After a minute, the Pi temporarily prefers the other line for this phone, tests again, then restores automatic routing. The phone transfers the data directly. The reservation, address group and disabled preference stay for reuse. If a path cannot be verified, no result is credited to the intended line by assumption.
- The comparison table shows Internet checks and the latest successful Vivo, PC and Pi measurements side by side. Tap a number for up to 30 observations from that same source and line. Check the dates before comparing speeds. An older result is retained after a failed run.
- **Test wired speed** needs the Windows runner. It can use 1.28 GB for both lines. The agent needs four data connections and a timing connection whose observed Internet address matches the intended line. Missing a matching route does not establish an ISP outage. An old successful result keeps its original date.
- Tablet Home shows the latest successful per-line result with its source. Performance compares all three sources, with Pi and PC results on the traffic cards. A failed attempt leaves the previous success in place. Avoid running tests simultaneously.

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

1. Open **Inspector → Devices → Filters → Include all saved devices** to include older identities and devices outside the current router list. Search, open a device, check its address with the owner and give it a recognizable name. A private Wi-Fi address can create another entry for the same phone.
2. Use **Today**, **This month** or **This year** to rank the bytes observed within the calendar period. Retained history can cover only part of the period. Ordinary counters and DPI intervals are separate. Missing traffic makes the ranking incomplete.
3. In **Review**, check unknown listed devices, first appearances in the last day, items marked for review and unexpected managed rule changes. An upload flag requires at least 500 MB in at least 30 observed minutes and a rate above five times the middle prior daily rate for the same source. It requires three prior days with an observed hour in the last week. These are prompts to investigate. They cannot identify a person or diagnose malware.
4. Group membership edits use a saved snapshot to detect conflicting changes. Review group routing separately after changing membership. Selecting a preferred connection allows fallback. An exclusive route, Internet pause and traffic priority each need their own support and verification.
5. Open a device and choose **Connection, pause & priority** or use **Connection & priority** on a group. Read the change preview before confirming. Temporary route expiry can leave newly created reservations. A matching rule in the router does not prove the selected device actually changed paths.

## Before enabling automatic steering

A supervised PC trial should verify firmware, the current Ethernet adapter and lease, save the original rule and reservation state, and arm an independent recovery job on the Pi. Limit the trial to that single PC. Only create missing objects, prefer Secondary for the test window, verify new connections before and after the transfer and restore the prior state even on timeout or loss of the PC. Check that the temporary policy and any newly created reservations and group objects are gone. Do not automate repeat changes until this passes.

A separate pause trial requires a freshly confirmed spare phone, Wi-Fi with mobile data and VPN disabled, a verified IPv4 baseline and an independent recovery timer. Test new and established connections separately during a short pause, verify LAN access, then confirm recovery and compare the saved object inventory. Leave household devices protected and the feature locked after any inconclusive result. See [pause diagnostics](PAUSE_DIAGNOSTICS.md).
