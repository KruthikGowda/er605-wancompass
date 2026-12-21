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


# Shared with the Pi exporter.
try:
    from netpulse.metrics import link_metrics, metrics
except ModuleNotFoundError:
    from metric_format import link_metrics, metrics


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
        self.ethernet_ok = False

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
                             outcomes=self.outcomes, ethernet_ok=self.ethernet_ok)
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

    def refresh_ethernet(self):
        self.ethernet_ok = False
        try:
            current = str(ipaddress.IPv4Address(ethernet()))
            address = ipaddress.IPv4Address(current)
            if not address.is_private or address.is_loopback or address.is_link_local:
                return
        except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired):
            return
        changed = self.source != current
        configured = (ROOT/".env").read_text().strip().split("=")[1]
        if current != configured:
            (ROOT/".env").write_text("WIRED_IPV4="+current+"\n",encoding="utf-8")
        self.source = current
        self.ethernet_ok = True
        if changed or self.last == "no_ethernet":
            self.next_attempt = 0
            self.last = "ready"
            self.outcomes = {k:v for k,v in self.outcomes.items() if v!="no_ethernet"}
        if changed or current != configured:
            try:
                run(["docker.exe","compose","up","-d","--no-deps","--pull","never","lan"],timeout=25)
            except (OSError,RuntimeError,subprocess.TimeoutExpired):
                pass

    def tick(self, manual=False):
        today = str(datetime.date.today())
        if self.state.get("month","") < today[:7]:
            self.state.update(month=today[:7], spent=0)
            self.save()
        if time.monotonic() >= self.stack_check:
            self.stack_check = time.monotonic()+120
            self.refresh_ethernet()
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
        if not self.ethernet_ok:
            self.last = "no_ethernet"
            self.save()
            return self.poll(self.last)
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
