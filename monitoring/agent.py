"""Single-user wired speed agent. Runs without elevation or stored router credentials."""
import datetime
import ipaddress
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

if __package__:
    from . import transfer
else:
    import transfer

ROOT = Path(__file__).resolve().parent
NAMES = ("WAN1", "WAN2")
LIMIT_MB = 48000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run(cmd, text="", timeout=35):
    result = subprocess.run(cmd, input=text.encode("utf-8"), capture_output=True,
                            timeout=timeout, creationflags=NO_WINDOW)
    if result.returncode:
        raise RuntimeError("Subprocess failed")
    return result.stdout.decode("utf-8").strip()


def atomic(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


def ethernet():
    # Require exactly one private, gigabit physical Ethernet connection.
    script = """
    $p=@(Get-NetAdapter -Physical | Where-Object {$_.Status -eq 'Up' -and $_.MediaType -eq '802.3' -and $_.ReceiveLinkSpeed -ge 1000000000})
    if ($p.Count -ne 1) { exit 1 }
    $i=$p[0].ifIndex
    if ((Get-NetConnectionProfile -InterfaceIndex $i).NetworkCategory -ne 'Private') { exit 2 }
    (Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $i | Where-Object AddressState -eq 'Preferred').IPAddress
    """
    return run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])


def ready(url):
    try:
        with OPENER.open(url, timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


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
    return "".join(lines)


def metrics(data):
    lines = []
    def add(key, value, name=None):
        if type(value) in (float, int) and math.isfinite(value):
            tag = '{wan="'+name+'"}' if name in NAMES else ''
            lines.append(f"wc_{key}{tag} {value}")
    add("agent_seen_seconds", data["now"])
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
        tests = [r for r in data["tests"] if r["wan"] == name and r["trigger"] == "wired_pc"]
        if tests:
            row = max(tests, key=lambda x:x["ts"])
            for key in ("down_mbps","up_mbps","idle_ms","loaded_ms"):
                add("wired_"+key, row.get(key), name)
            add("wired_timestamp_seconds", row["ts"], name)
    return "\n".join(lines)+"\n"+link_metrics(data)


def export(data):
    # Atomic replacement. Only these allowlisted numbers reach the metrics containers.
    run(["docker.exe","exec","-i","--user","0","wancompass-export-1","/bin/sh","-c",
         "cat > /data/wan.tmp && mv /data/wan.tmp /data/wan.prom"], metrics(data), timeout=10)


def permitted(data, name, remaining):
    if remaining < transfer.PAYLOAD_MB:
        return "budget"
    if data.get("pi_running"):
        return "busy"
    target = next((p for p in data["paths"] if p["name"] == name), None)
    if not target or not target["eligible"]:
        return "offline"
    if any(target.get(k) is None for k in ("down_mbps","up_mbps")):
        return "stale"
    if target["down_mbps"] > 10 or target["up_mbps"] > 5:
        return "busy"
    return "ready"


def verified_route(routes, name):
    value = routes.get(name)
    return value if value and list(routes.values()).count(value) == 1 else None


class Agent:
    def __init__(self):
        self.settings = json.loads((ROOT/"settings.json").read_text(encoding="utf-8-sig"))
        self.settings["sources"] = [str(ipaddress.IPv4Address(x)) for x in self.settings["sources"]]
        self.state_file = ROOT/"state.json"
        self.state = json.loads(self.state_file.read_text()) if self.state_file.exists() else {}
        self.source = (ROOT/".env").read_text().strip().split("=")[1]
        self.ssh = ["ssh.exe","-T","-o","ConnectTimeout=6","-o","BatchMode=yes","-o","IdentitiesOnly=yes",
                    "-o","StrictHostKeyChecking=yes","-i",self.settings["key"],self.settings["target"]]
        self.outcomes = self.state.get("outcomes", {})
        self.last = self.state.get("last", "ready")
        self.next_attempt = 0
        self.stack_check = 0
        self.lan = self.grafana = False

    def save(self):
        self.state.update(last=self.last, outcomes=self.outcomes)
        atomic(self.state_file, self.state)

    def exchange(self, **msg):
        raw = run(self.ssh+["cd /opt/netpulse && python3 -m netpulse.web.wired"], json.dumps(msg)+"\n")
        data = json.loads(raw)
        if "error" in data:
            raise RuntimeError("Bridge refused request")
        return data

    def poll(self, state):
        data = self.exchange(op="poll", state=state, lan=self.source, spent_mb=self.state["spent"],
                             budget_mb=LIMIT_MB, lan_ready=self.lan, grafana_ready=self.grafana,
                             outcomes=self.outcomes)
        if getattr(self, "local", None):
            self.local.update(data)
        return data

    def measure(self, name):
        if ethernet() != self.source:
            return "no_ethernet"
        expected = verified_route(self.exchange(op="verify"), name)
        if not expected:
            return "unverified"
        try:
            flows = transfer.open_flows(self.source, expected)
        except OSError:
            return "no_route"
        try:
            if self.state["spent"] + transfer.PAYLOAD_MB > LIMIT_MB:
                return "budget"
            self.state["spent"] += transfer.PAYLOAD_MB
            self.state["attempt_"+name] = str(datetime.date.today())
            self.save()  # reserve the whole transfer even if the PC stops halfway through
            result = transfer.transfer(flows, expected, name)
        finally:
            for conn in flows:
                conn.close()
        if verified_route(self.exchange(op="verify"), name) != expected:
            return "unverified"
        self.state["pending"] = result
        self.save()
        self.publish()
        return "done"

    def publish(self):
        if self.state.get("pending"):
            if self.state["pending"]["ts"] > time.time()-540:
                if not self.exchange(op="result", result=self.state["pending"]).get("accepted"):
                    raise RuntimeError("Publish failed")
            del self.state["pending"]
            self.save()

    def tick(self, manual=False):
        today = str(datetime.date.today())
        if self.state.get("month","") < today[:7]:
            self.state.update(month=today[:7], spent=0)
            self.save()
        if time.monotonic() >= self.stack_check:
            self.stack_check = time.monotonic()+120
            # Re-read the published address after DHCP changes and a LAN container refresh.
            configured = str(ipaddress.IPv4Address((ROOT/".env").read_text().strip().split("=")[1]))
            if configured != self.source and ethernet() == configured:
                self.source = configured
                self.next_attempt = 0
            self.lan = ready(f"http://{self.source}:8780/")
            self.grafana = ready("http://127.0.0.1:3270/api/dashboards/uid/home-wan")
        self.publish()
        data = self.poll(self.last)
        # The Pi retains verified results even if a Windows session had stale local state.
        month = datetime.date.today().replace(day=1)
        start = datetime.datetime.combine(month,datetime.time()).timestamp()
        completed = [r for r in data["tests"] if r["trigger"]=="wired_pc" and start <= r["ts"] <= data["now"]]
        minimum = len(completed)*transfer.PAYLOAD_MB
        if self.state["spent"] < minimum:
            self.state["spent"] = minimum
            self.save()
        manual = manual or data["agent"]["queued"]
        if manual:
            if time.time()-self.state.get("manual_at", 0) < 300:
                return data
            self.state["manual_at"] = time.time()
            self.save()
        if not manual and (datetime.datetime.now().hour < 4 or time.monotonic() < self.next_attempt):
            return data
        self.next_attempt = time.monotonic()+1800
        measured = {r["wan"] for r in completed if str(datetime.date.fromtimestamp(r["ts"])) == today}
        due = [name for name in NAMES if manual or
               (self.state.get("attempt_"+name) != today and name not in measured)]
        if not due:
            return data
        for name in due:
            status = permitted(data, name, LIMIT_MB-self.state["spent"])
            if status == "ready":
                data = self.poll("measuring")
                status = permitted(data, name, LIMIT_MB-self.state["spent"])
                if status == "ready":
                    try:
                        status = self.measure(name)
                    except Exception:
                        status = "failed"
            self.outcomes[name] = status
        values = set(self.outcomes.values())
        self.last = "partial" if "done" in values and len(values)>1 else self.outcomes[due[-1]]
        self.save()
        return self.poll(self.last)

    def loop(self):
        from desktop import Desktop, fallback
        self.local = Desktop(self)
        while True:
            status = {"time":int(time.time()),"bridge":False,"export":False}
            try:
                manual = self.local.manual.is_set()
                self.local.manual.clear()
                try:
                    data = self.tick(manual)
                    status.update(bridge=True, outcomes=self.outcomes)
                except (RuntimeError, subprocess.TimeoutExpired, ValueError):
                    data = fallback(self)
                    self.local.update(data)
                export(data)
                status["export"] = True
            except Exception as exc:
                status["error"] = type(exc).__name__
            atomic(ROOT/"heartbeat.json", status)
            time.sleep(30)


if __name__ == "__main__":
    # Windows releases this lock even if the process is terminated.
    import msvcrt
    with (ROOT/"agent.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        agent = Agent()
        if sys.argv[1:] == ["--test"]:
            export(agent.tick(True))
            print(agent.outcomes)
        elif not sys.argv[1:]:
            agent.loop()
