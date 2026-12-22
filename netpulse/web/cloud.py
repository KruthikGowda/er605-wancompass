"""Optional loopback exporter, independent of Windows and dashboard credentials."""
import logging
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

from netpulse.metrics import metrics

ENABLED = Path("/etc/netpulse/cloud-metrics.enabled")
log = logging.getLogger(__name__)


def dashboard_link():
    try:
        config = json.loads(Path("/etc/netpulse/cloud.json").read_text())
        url = config["dashboard_url"]
        parsed = urlsplit(url)
        if (parsed.scheme=="https" and parsed.hostname and parsed.hostname.endswith(".grafana.net")
                and not parsed.username and not parsed.password and not parsed.port
                and parsed.path.startswith("/d/") and not parsed.query and not parsed.fragment):
            return {"url":url,"active":config.get("active") is True}
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return {}


def create_server(board, bridge, port=9186):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            try:
                stamp = board.get().get("updated")
                now = time.time()
                ok = type(stamp) in (float,int) and 0 <= now-stamp <= 45
                body = "wc_monitor_export_ok "+str(int(ok))+"\n"
                if ok:
                    data = bridge.data()
                    data["now"] = stamp
                    body += metrics(data)
                payload = body.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type","text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Length",str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except Exception:
                self.send_error(503,"Metrics unavailable")

    server = ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.daemon_threads = True
    return server


def attach(board, bridge):
    if not ENABLED.is_file():
        return
    try:
        server = create_server(board,bridge)
    except OSError:
        log.error("Cloud metrics listener unavailable")
        return
    board.set_extra("cloud_metrics_server",server)
    threading.Thread(target=server.serve_forever,name="cloud-metrics",daemon=True).start()
