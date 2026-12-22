"""Physical link evidence. Never infer a negotiated speed from ping or a lease."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

from netpulse.storage import link_history
from netpulse.storage.sqlite import known_device

SETTINGS = Path("/etc/netpulse/links.json")
SWITCH_FEED = Path("/run/wancompass-wired/es208g.json")


def router_ports(rows):
    """Whitelist operational fields only, and reject incomplete or ambiguous lists."""
    ports = {}
    if not isinstance(rows, list) or len(rows) != 5:
        return []
    for row in rows:
        if not isinstance(row, dict) or str(row.get("port")) not in ("1","2","3","4","5"):
            return []
        n = int(row["port"])
        state = row.get("state")
        if n in ports or state not in ("connected", "disconnected"):
            return []
        up = state == "connected"
        speed = str(row.get("speed", "")).upper()
        duplex = str(row.get("duplex", "")).lower()
        ports[n] = {"port": n, "up": up, "mbps": int(speed[:-1]) if up and speed in
                    ("10M","100M","1000M") else None, "duplex": duplex if up and
                    duplex in ("full","half") else None}
    return [ports[k] for k in sorted(ports)]


def switch_ports(record, now):
    """Accept only a complete, current ES208G operational snapshot."""
    if not isinstance(record, dict) or record.get("model") != "ES208G":
        return []
    ts = record.get("ts")
    if type(ts) not in (float, int) or not 0 <= now-ts <= 150:
        return []
    rows = record.get("ports")
    if not isinstance(rows, list) or len(rows) != 8:
        return []
    ports = {}
    for row in rows:
        if not isinstance(row, dict):
            return []
        n, up, rate = (row.get(k) for k in ("port","up","mbps"))
        if type(n) is not int or not 1 <= n <= 8 or n in ports or type(up) is not bool:
            return []
        if up and (type(rate) is not int or rate not in (10,100,1000)):
            return []
        duplex = str(row.get("duplex", "")).lower()
        ports[n] = {"port": n, "up": up, "mbps": rate if up else None,
                    "duplex": duplex if up and duplex in ("full","half") else None}
    return [ports[k] for k in sorted(ports)]


def read_object(path):
    try:
        if path.stat().st_size <= 16384:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                return obj
    except (OSError, ValueError):
        pass
    return {}


def probe(address, mac, interface):
    """One reviewed equipment lease at a time. Match it to the actual ARP reply."""
    result = subprocess.run(["ping", "-n", "-4", "-I", interface, "-c", "2", "-i", "0.4",
                             "-W", "1", "-w", "3", str(address)], capture_output=True,
                            text=True, timeout=5, env={**os.environ, "LC_ALL":"C"})
    times = [float(x) for x in re.findall(r"time[=<]([\d.]+) ms", result.stdout)]
    if not times:
        return {"state":"no_reply"}
    neighbors = [line.split() for line in Path("/proc/net/arp").read_text().splitlines()[1:]]
    if not any(len(row) >= 6 and row[0] == str(address) and row[5] == interface and
               row[3].lower() == mac.lower().replace("-",":") for row in neighbors):
        return {"state":"unconfirmed"}
    return {"state":"reachable" if len(times)==2 else "partial", "rtt":round(sum(times)/len(times),2)}


def pi_health(path):
    readings = {}
    try:
        mem = {k:int(v) for k,v in re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB",
               Path("/proc/meminfo").read_text(),re.M)}
        if 0 <= mem["MemAvailable"] <= mem["MemTotal"] and mem["MemTotal"]:
            readings.update(available_mib=mem["MemAvailable"]//1024,total_mib=mem["MemTotal"]//1024)
    except (OSError, KeyError, ValueError):
        pass
    try:
        readings["free_gib"] = round(shutil.disk_usage(Path(path).parent).free/2**30,1)
    except OSError:
        pass
    try:
        readings["temp_c"] = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())/1000,1)
    except (OSError,ValueError):
        pass
    return readings


class Equipment:
    def __init__(self, path, config):
        self.path = path
        self.config = config
        self.lan = ipaddress.IPv4Network(config["network"])
        if not self.lan.is_private or self.lan.prefixlen < 16:
            raise ValueError("Equipment needs a private LAN")
        self.nic = config.get("interface","eth0")
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,14}", self.nic):
            raise ValueError("Invalid interface")
        self.last = {}

    def sample(self):
        devices = []
        for key in ("switch","a","b"):
            mac = self.config.get(key)
            item = {"key":key, "state":"unconfirmed"}
            try:
                lease = known_device(self.path,mac) if mac else None
                if lease and lease.get("listed"):
                    address = ipaddress.IPv4Address(lease["ip"])
                    if address in self.lan and address not in (self.lan.network_address, self.lan.broadcast_address):
                        item.update(probe(address,mac,self.nic))
                        if item["state"] in ("reachable","partial"):
                            item["suffix"] = int(str(address).split(".")[-1])
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
            devices.append(item)
        try:
            rate = int((Path("/sys/class/net")/self.nic/"speed").read_text())
        except (OSError, ValueError):
            rate = None
        self.last = {"checked":time.time(), "devices":devices, "pi":pi_health(self.path),
                     "pi_mbps":rate if rate in (10,100,1000,2500) else None}

    def watch(self,board):
        while True:
            try:
                self.sample()
                try:
                    history = link_history.record(self.path,self.last,board.get().get("router") or {})
                    self.last = {**self.last,"history":history}
                except (OSError,sqlite3.Error):
                    self.last = {**self.last,"history_error":True}
            except Exception:
                self.last = {}
            time.sleep(55)

    def snapshot(self,now):
        sample = self.last
        if not 0 <= now-sample.get("checked",0) <= 115:
            return {}
        source = read_object(SWITCH_FEED)
        switch_up = any(d["key"]=="switch" and d["state"] in ("reachable","partial") for d in sample["devices"])
        ports = switch_ports(source,now) if switch_up else []
        mapping = self.config.get("ports",{})
        indices = [mapping.get(k) for k in ("a","b")] if isinstance(mapping,dict) else []
        host = self.config.get("host","ES208G")
        possible = range(3,6) if host=="ER605" else range(1,9)
        valid = (host in ("ER605","ES208G") and all(type(n) is int and n in possible for n in indices)
                 and len(set(indices))==2)
        snapshot = self.config.get("switch_snapshot",{})
        # Historical readings are NEVER eligible for current link or backhaul status.
        historical = switch_ports(snapshot,snapshot["ts"]) if (isinstance(snapshot,dict)
                     and type(snapshot.get("ts")) in (int,float) and 0<snapshot["ts"]<=now) else []
        uplink = self.config.get("router_uplink")
        labels = self.config.get("switch_labels")
        labels = labels if isinstance(labels,dict) else {}
        return {**sample,"switch_ports":ports,"switch_checked":source.get("ts") if ports else None,
                "host":host if valid else None,
                "historical_ports":historical,
                "historical_checked":snapshot.get("ts") if historical else None,
                "router_uplink":uplink if valid and host=="ER605" and type(uplink) is int
                                and uplink in possible and uplink not in indices else None,
                "switch_labels":{k:v for k,v in labels.items() if k in list("12345678")
                                 and v in ("ER605","Pi","PC")},
                "mapping":dict(zip(("a","b"),indices)) if valid else {},
                "satellite_report":self.config.get("satellite_report")}


def attach(board, path):
    config = read_object(SETTINGS)
    if config:
        equipment = Equipment(path,config)
        board.set_extra("link_equipment",equipment)
        threading.Thread(target=equipment.watch,args=(board,),name="equipment",daemon=True).start()
