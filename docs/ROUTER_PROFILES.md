# Set up your own dual-WAN router

One wired Linux server can check two Internet lines without a vendor account, router password, Windows agent, Android app or hosted monitoring subscription. WANCompass binds probes to two IPv4 source addresses. Your router decides which line each address uses.

**Check this first.** The router must match two different IPv4 sources on the same Ethernet adapter. If it only lets you select one client or MAC address, both probes can take the same line. An access point or mesh system in bridge mode usually leaves routing to an upstream gateway. Select that gateway in setup.

## Start the guide

For automatic download and verification, use the [one-command launcher](../USAGE.md).

Use the [complete source release](https://github.com/KruthikGowda/er605-wancompass/releases/latest) on a wired Debian or Raspberry Pi OS host with systemd, Python 3.11+, Bash and iproute2. Run from the extracted directory. Review the source before running it with administrator privileges.

```sh
sudo python3 -m tools.setup
```

1. Choose the router platform and confirm the host's wired interface, IPv4 address with prefix and default gateway. The guide suggests values when a single default route is available.
2. Choose line names, subscribed download rates and two unused LAN addresses outside the DHCP pool. Check reservations, static assignments and sleeping devices. Never reuse the host's ordinary address.
3. Choose localhost for SSH access or allow HTTP on a trusted firewalled LAN. LAN mode listens on all IPv4 interfaces. Keep the dashboard off the public Internet.
4. Follow the printed source rules in your router's own interface. Use all Internet destinations and protocols. Keep local and management traffic unaffected. Only the two probe addresses should be pinned. Confirm when ready.
5. The installer can add missing packages and, on NetworkManager hosts, check address conflicts with iputils arping and offer to add persistent aliases. Review the changes before approving. On another network manager, configure both addresses persistently yourself. Keep console access available when changing network settings.
6. Four source-bound HTTPS requests to [ipify](https://www.ipify.org/) check for two stable, distinct public IPv4 exits. The service sees each public IP. The wizard keeps the addresses out of its output. Failed, shared or unstable exits stop the guided install. Shared NAT can make the result inconclusive even with working rules.
7. After final confirmation the installer runs offline tests, installs the native monitor, starts it and prints a local dashboard password once. Save it privately. Optional ER605 setup and your own Telegram bot require separate confirmation. You can decline both. [Extra graphs](DEPLOYMENT.md) can be added later.

For a local-only dashboard, use `ssh -NT -L 8080:127.0.0.1:8080 USER@MONITOR` from your own computer and open [the dashboard](http://127.0.0.1:8080/). The monitor continues when this SSH session ends.

## Router choices

These are **setup profiles**. They give platform-specific routing guidance and prevent incompatible management features. The installer never logs into a non-ER605 router or changes any router rules. Platform and firmware differences matter. Only the standalone ER605 has a management adapter.

| Configuration ID | Router and vendor documentation | How to keep each measurement on its line |
| --- | --- | --- |
| `generic` | Any compatible dual-WAN gateway | Match each probe as an individual /32, pin it to its uplink and prevent fallback. |
| `er605` | [TP-Link ER605 standalone](https://static.tp-link.com/upload/manual/2024/202407/20240724/1910013755_ER605%28UN%29_UG.pdf#page=108) | Use one IP group and WAN-only policy per address. Priority fallback can mask an outage. |
| `routeros` | [MikroTik RouterOS v7](https://help.mikrotik.com/docs/spaces/ROS/pages/59965508/Policy%20Routing) | Choose a dedicated routing table per uplink with a source rule using `lookup-only-in-table`. Check existing routing marks. |
| `pfsense` | [Netgate pfSense](https://docs.netgate.com/pfsense/en/latest/multiwan/policy-route.html) | Select one gateway per probe on incoming LAN rules. Preserve local exceptions and prevent fall-through on failure. |
| `opnsense` | [OPNsense](https://docs.opnsense.org/manual/multiwan.html) | Set an individual gateway per source on LAN rules. Check gateway-down behavior and general allow rules. |
| `unifi` | [Ubiquiti UniFi Gateway](https://help.ui.com/hc/en-us/articles/12566175125783-UniFi-Gateway-Policy-Based-Routing) | Use a separate WAN route and Kill Switch per source only if your version supports selecting these two IPs separately. |

Distinct exits do not establish the correct ISP order or prove what happens during a failure. Check rule counters and the router's WAN status. Confirm each line separately during an authorized maintenance window. If both addresses share an exit, verify independently with gateway diagnostics before considering [manual setup](SETUP.md).

## Preview and configuration

```sh
python3 -m tools.setup --list-routers
python3 -m tools.setup --plan --profile opnsense
python3 -m tools.setup --plan --output "$HOME/wancompass-first.toml"
```

Preview reads local interface information where available. It sends no probes and writes nothing unless you request an output file. Choose a new file outside the checkout. For manual installation, finish the address and route checks first, then use the saved file as `NETPULSE_CONFIG_SOURCE` with [the installer](SETUP.md).

The installed `[router]` section uses `profile` to select the platform. Older configurations without the setting retain `er605`. For other profiles leave all router feature switches off. Unknown profiles and incompatible options are rejected. Your authenticated dashboard shows the selected profile under System. When router counters are unavailable the Performance graphs display measured packet loss. Device inventory, router byte totals, device routing and access controls require the ER605 adapter and their individual opt-ins. The optional wired and phone agents have separate route-verification requirements.

## Retry and recovery

- The wizard preserves existing installations. To upgrade, follow [Setup](SETUP.md). Before changing an existing router profile, finish any timed controls, verify cleanup on the original router and back up settings. Disable the router features before changing the profile.
- A failed NetworkManager update attempts to undo only the requested aliases. After successful alias setup they remain across retries. The wizard prints the exact removal commands. If you cancel, remove only those new aliases and any probe rules you created. Verify the ordinary management address still works. Installed prerequisite packages remain available.
- Authentication and third-party features are independent. If an optional pairing fails after installation, keep the monitor and use the relevant [Telegram](TELEGRAM.md) or [ER605](SETUP.md) guide to retry. Never post real credentials, network assignments or full configuration files in issues.
