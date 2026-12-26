"""Numeric monitoring metrics with fixed labels and no device identifiers."""
import math

NAMES = ("WAN1","WAN2")

def link_metrics(data):
    """Include only fresh observations. No lease information or archived switch data."""
    links = data.get("ethernet") or {}
    now = data["now"]
    lines = []
    def recent(ts, limit):
        return type(ts) in (int,float) and 0 <= now-ts <= limit
    def add(key, value):
        if type(value) in (int,float) and math.isfinite(value):
            lines.append(f"wc_{key} {value}\n")
    if recent(links.get("router_checked"),1200):
        for port in links.get("router_ports",[]):
            n = port.get("port")
            if type(n) is int and 1 <= n <= 5:
                add(f'er605_link_mbps{{port="P{n}"}}',port.get("mbps") if port["up"] else 0)
        add("er605_checked_seconds",links["router_checked"])
    if recent(links.get("checked"),115):
        add("lan_checked_seconds",links["checked"])
        for item in links.get("devices",[]):
            label = {"a":"Deco A","b":"Deco B","switch":"ES208G"}.get(item.get("key"))
            score = {"reachable":100,"partial":50,"no_reply":0}.get(item.get("state"))
            if label and score is not None:
                add(f'lan_replies_pct{{device="{label}"}}',score)
                if score:
                    add(f'lan_rtt_ms{{device="{label}"}}',item.get("rtt"))
        for key in ("available_mib","free_gib","temp_c"):
            add("pi_"+key,links.get("pi",{}).get(key))
    if recent(links.get("switch_checked"),150):
        for port in links.get("switch_ports",[]):
            n=port.get("port")
            if type(n) is int and 1 <= n <= 8 and type(port.get("up")) is bool:
                label=f'port="P{n}"'
                add(f'es208g_port_up{{{label}}}',int(port["up"]))
                if port["up"]:
                    add(f'es208g_link_mbps{{{label}}}',port.get("mbps"))
        add("es208g_checked_seconds",links["switch_checked"])
    return "".join(lines)


def metrics(data):
    lines = []
    def add(key, value, name=None):
        if type(value) in (float, int) and math.isfinite(value):
            tag = '{wan="'+name+'"}' if name in NAMES else ''
            lines.append(f"wc_{key}{tag} {value}")
    add("agent_seen_seconds", data["now"])
    pc = data.get("agent",{})
    add("wired_pc_connected",int(pc.get("connected") is True))
    if pc.get("seen"):
        add("wired_pc_seen_seconds",pc["seen"])
    if pc.get("connected") and type(pc.get("ethernet_ok")) is bool:
        add("wired_pc_ethernet_ready",int(pc["ethernet_ok"]))
    for key in ("cpu_pct", "mem_pct"):
        add(key, data.get("router", {}).get(key))
    for path in data["paths"]:
        name = path["name"]
        if name not in NAMES:
            continue
        for k in ("web_passes", "loss_pct", "rtt_ms", "jitter_ms"):
            add(k, path.get(k), name)
        for direction in ("down", "up"):
            add("rate_"+direction+"_mbps", path.get(direction+"_mbps"), name)
            add("today_"+direction+"_bytes", path.get(direction+"_bytes"), name)
        pi = path.get("pi_test") or {}
        wifi = ((data.get("phone") or {}).get("paths") or {}).get(name, [])
        if pi:
            for k in ("down_mbps","up_mbps"):
                add("pi_test_"+k, pi.get(k), name)
            add("pi_test_timestamp_seconds", pi.get("ts"), name)
        if wifi and wifi[-1].get("wan")==name:
            for k in ("down","up"):
                add("wifi_test_"+k+"_mbps", wifi[-1].get(k), name)
            add("wifi_test_timestamp_seconds", wifi[-1].get("at"), name)
        tests = [r for r in data["tests"] if r["wan"] == name and r["trigger"] == "wired_pc"]
        if tests:
            row = max(tests, key=lambda x:x["ts"])
            for key in ("down_mbps","up_mbps","idle_ms","loaded_ms"):
                add("wired_"+key, row.get(key), name)
            add("wired_timestamp_seconds", row["ts"], name)
    return "\n".join(lines)+"\n"+link_metrics(data)
