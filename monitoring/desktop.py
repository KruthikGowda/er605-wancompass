"""Local dashboard for the desktop. The Pi remains authoritative when available."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
if __package__:
    from .agent import ROOT, run, LIMIT_MB
else:
    from agent import ROOT, run, LIMIT_MB


def diagnostics(agent, op):
    cmd = "cd /opt/netpulse && LC_ALL=C python3 - " + " ".join(agent.settings["sources"]+[op])
    return json.loads(run(agent.ssh+[cmd], (ROOT/"probe.py").read_text(encoding="utf-8"), timeout=25))


def fallback(agent):
    data = diagnostics(agent, "poll")
    data.update(agent={"connected": False, "lan":agent.source, "lan_ready":agent.lan,
                       "grafana_ready":agent.grafana,"state":"offline","budget_mb":LIMIT_MB,
                       "spent_mb":agent.state["spent"]}, tests=agent.state.get("reference", []),
                isolated=True)
    for p in data["paths"]:
        p["plan"] = agent.settings.get("plans",{}).get(p["name"],0)
    return data


class Desktop:
    def __init__(self, agent):
        self.agent = agent
        self.data = {}
        self.points = []
        self.manual = threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, item, status=200, html=False):
                if self.headers.get("Host") != "127.0.0.1:3271":
                    self.send_error(403)
                    return
                payload = item if html else json.dumps(item, allow_nan=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", ("text/html" if html else "application/json")+"; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control","no-store")
                self.send_header("X-Frame-Options","DENY")
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                route = urlsplit(self.path).path
                if route in ("/","/performance"):
                    self.send((ROOT/"performance.html").read_bytes(), html=True)
                elif route == "/api/wired":
                    self.send({**owner.data,"desktop":True}, 200 if owner.data else 503)
                elif route == "/api/usage":
                    self.send({"points":owner.points,"bucket":60})
                else:
                    self.send({},404)

            def do_POST(self):
                base = "127.0.0.1:3271"
                if (self.path != "/api/wired" or self.headers.get("Origin") != "http://"+base
                        or self.headers.get("Host") != base or self.headers.get("X-WANCompass") != "wired"):
                    self.send({},403)
                    return
                if (not owner.data.get("agent",{}).get("connected") or owner.manual.is_set()
                        or owner.data.get("agent",{}).get("state") == "measuring"
                        or time.time()-owner.data.get("now",0)>90 or time.time()-agent.state.get("manual_at",0)<300):
                    self.send({"error":"PC test unavailable or cooling down."},409)
                    return
                owner.manual.set()
                self.send({"message":"Requested a wired test. Checking both routes."},202)
        self.server = ThreadingHTTPServer(("127.0.0.1",3271), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def update(self, data):
        for p in data["paths"]:
            if p.get("down_mbps") is not None or p.get("loss_pct") is not None:
                self.points.append({"wan":p["name"], "ts":data["now"],
                                    "down_mbps":p.get("down_mbps"), "up_mbps":p.get("up_mbps"),
                                    "loss_pct":p.get("loss_pct"), "rtt_ms":p.get("rtt_ms")})
        self.points = self.points[-5760:]
        self.data = data
