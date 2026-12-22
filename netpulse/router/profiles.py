"""Router setup hints. Only the ER605 profile has a management client."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    name: str
    instructions: str
    manual: str = ""


PROFILES = {
    "generic": Profile(
        "Other dual-WAN router",
        "Use source-based routing with one /32 per line and no fallback. If the router "
        "can match only devices or MACs, stop here. Both addresses share the same adapter."),
    "er605": Profile(
        "TP-Link ER605 (standalone)",
        "Create a source address group for each probe IP. In Policy Routing select the "
        "corresponding WAN only, all services, always active. Avoid Priority fallback.",
        "https://static.tp-link.com/upload/manual/2024/202407/20240724/1910013755_ER605%28UN%29_UG.pdf#page=108"),
    "routeros": Profile(
        "MikroTik RouterOS v7",
        "Use one routing table with a default route per uplink. Match each source /32 with "
        "lookup-only-in-table. Check for routing marks or FastTrack overriding these rules.",
        "https://help.mikrotik.com/docs/spaces/ROS/pages/59965508/Policy%20Routing"),
    "pfsense": Profile(
        "Netgate pfSense",
        "On the incoming LAN interface match each source /32 to a single gateway before "
        "general Internet rules. Preserve local exceptions. Check gateway-down behavior "
        "and prevent fallback to a general allow rule.",
        "https://docs.netgate.com/pfsense/en/latest/multiwan/policy-route.html"),
    "opnsense": Profile(
        "OPNsense",
        "Use LAN firewall rules for each source /32 and select the corresponding gateway. "
        "Keep local exceptions first. Check gateway-down behavior and block fallback for these probes.",
        "https://docs.opnsense.org/manual/multiwan.html"),
    "unifi": Profile(
        "Ubiquiti UniFi Gateway",
        "Use Policy-Based Routing with a single WAN and Kill Switch for each source. "
        "Only proceed if your release can match each source IP separately. Selecting the "
        "whole client would affect both probes and the management connection.",
        "https://help.ui.com/hc/en-us/articles/12566175125783-UniFi-Gateway-Policy-Based-Routing"),
}


def require_er605(profile):
    if profile != "er605":
        raise ValueError("This router profile supports independent WAN probes only. ER605 access is disabled.")
