"""Generate the private, read-only Grafana view from reviewed metrics."""
import json
from pathlib import Path

SOURCE = {"type": "prometheus", "uid": "wancompass"}


def dashboard(datasource="wancompass", cloud=False):
    source = {"type":"prometheus","uid":datasource}
    panels = []
    age = "(time() - wc_agent_seen_seconds < 100)"

    def panel(title, unit, series, x, y, width=12, height=8, stat=False, decimals=1):
        targets = []
        for i, (query, label) in enumerate(series):
            targets.append({"refId": chr(65 + i), "datasource": source,
                            "expr": query + " and on() " + age, "legendFormat": label,
                            "instant": stat, "range": not stat})
        defaults = {"unit": unit, "decimals": decimals, "min": 0, "noValue": "No sample",
                    "color": {"mode": "palette-classic"}}
        if stat:
            options = {"textMode": "auto", "graphMode": "none", "colorMode": "value",
                       "reduceOptions": {"calcs": ["lastNotNull"], "values": False}}
        else:
            defaults["custom"] = {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 12,
                                  "showPoints": "auto", "spanNulls": False}
            options = {"tooltip": {"mode": "multi", "sort": "desc"},
                       "legend": {"displayMode": "list", "placement": "bottom",
                                  "showLegend": True, "calcs": ["lastNotNull", "max"]}}
        panels.append({"id": len(panels)+1, "type": "stat" if stat else "timeseries",
                       "title": title, "datasource": source, "targets": targets,
                       "gridPos": {"x": x, "y": y, "w": width, "h": height},
                       "fieldConfig": {"defaults": defaults, "overrides": []}, "options": options})

    panel("Web checks passed", "short", [('wc_web_passes', "{{wan}} / 2")], 0, 0, 8, 4, True, 0)
    panel("Downloaded today", "decbytes", [('wc_today_down_bytes', "{{wan}}")], 8, 0, 8, 4, True)
    panel("Uploaded today", "decbytes", [('wc_today_up_bytes', "{{wan}}")], 16, 0, 8, 4, True)
    for i, name in enumerate(("WAN1", "WAN2")):
        panel(name + "  /  Internet traffic", "Mbps",
              [('wc_rate_'+key+'_mbps{wan="'+name+'"}', label)
               for key, label in (("down", "Download"), ("up", "Upload"))], i*12, 4)
    panel("Round-trip latency", "ms", [("wc_rtt_ms", "{{wan}}")], 0, 12)
    panel("Packet loss", "percent", [("wc_loss_pct", "{{wan}}")], 12, 12)
    panel("Wired PC  /  Last verified transfer", "Mbps",
          [("wc_wired_down_mbps", "{{wan}} down"), ("wc_wired_up_mbps", "{{wan}} up")], 0, 20, 16, 5, True)
    panel("Age of wired result", "s", [("time() - wc_wired_timestamp_seconds", "{{wan}}")], 16, 20, 8, 5, True)
    panel("Jitter", "ms", [("wc_jitter_ms", "{{wan}}")], 0, 25)
    panel("Router utilisation", "percent", [("wc_cpu_pct","CPU"), ("wc_mem_pct","Memory")], 12, 25)
    lan = " and on() (time() - wc_lan_checked_seconds < 120)"
    router = " and on() (time() - wc_er605_checked_seconds < 1200)"
    panel("ER605  /  Negotiated link speed", "Mbps",
          [("wc_er605_link_mbps"+router, "{{port}}")], 0, 33, 16, 5, True, 0)
    panel("Router reading age", "s", [("time() - wc_er605_checked_seconds", "Age")], 16, 33, 8, 5, True, 0)
    panel("LAN  /  Round-trip latency", "ms", [("wc_lan_rtt_ms"+lan, "{{device}}")], 0, 38, 12, 6, decimals=2)
    panel("LAN  /  Replies to Pi probes", "percent", [("wc_lan_replies_pct"+lan, "{{device}}")], 12, 38, 12, 6)
    switch = " and on() (time() - wc_es208g_checked_seconds < 150)"
    panel("ES208G  /  Negotiated link speed", "Mbps",
          [("wc_es208g_link_mbps"+switch, "{{port}}")], 0, 44, 16, 5, True, 0)
    panel("ES208G  /  Port link state", "short",
          [("wc_es208g_port_up"+switch, "{{port}}")], 16, 44, 8, 5, True, 0)
    panels[-1]["fieldConfig"]["defaults"].update(
        mappings=[{"type":"value","options":{"0":{"text":"Down","color":"orange"},
                                           "1":{"text":"Up","color":"green"}}}])
    panel("ES208G reading age", "s", [("time() - wc_es208g_checked_seconds", "Age")], 0, 49, 8, 4, True, 0)
    for i,(key,title,unit) in enumerate((("available_mib","Available memory","MiB"),
                                        ("free_gib","Disk free","GiB"),("temp_c","Temperature","celsius"))):
        panel("Pi  /  "+title,unit,[("wc_pi_"+key+lan,title)],i*8,53,8,6)
    panel("PC speed agent", "short", [("wc_wired_pc_connected","Agent")],0,59,12,4,True,0)
    panels[-1]["fieldConfig"]["defaults"].update(
        mappings=[{"type":"value","options":{"0":{"text":"Offline","color":"orange"},
                                           "1":{"text":"Connected","color":"green"}}}])
    panel("PC last connected", "s", [("time() - wc_wired_pc_seen_seconds","Last heartbeat")],
          12,59,12,4,True,0)
    for i,(source_name,caption) in enumerate((("pi","Pi checks"),("wifi","Verified Wi-Fi"))):
        metric = "wc_"+source_name+"_test_"
        panel(caption+"  /  Last result", "Mbps",
              [(metric+"down_mbps","{{wan}} down"),(metric+"up_mbps","{{wan}} up")],0,63+5*i,16,5,True)
        panel(caption+"  /  Age","s",[("time() - "+metric+"timestamp_seconds","{{wan}}")],16,63+5*i,8,5,True)
    return {"uid":"wancompass-pi" if cloud else "home-wan",
            "title":"WANCompass / Home network" if cloud else "WANCompass / Internet performance",
            "editable":cloud,
            "schemaVersion":39, "version":1, "refresh":"30s", "time":{"from":"now-6h","to":"now"},
            "timezone":"browser", "panels":panels}


if __name__ == "__main__":
    dest = Path(__file__).with_name("dashboards") / "home.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(dashboard(), indent=2), encoding="utf-8")
