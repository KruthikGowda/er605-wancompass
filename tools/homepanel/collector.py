"""Forward allowlisted numeric loopback metrics to the private tablet API."""
import argparse
import json
import math
from pathlib import Path
import re
import signal
import ssl
import time
import urllib.request

FAMILIES = set('monitor_export_ok agent_seen_seconds wired_pc_connected wired_pc_seen_seconds '
               'wired_pc_ethernet_ready cpu_pct mem_pct web_passes loss_pct rtt_ms jitter_ms '
               'rate_down_mbps rate_up_mbps today_down_bytes today_up_bytes wired_down_mbps '
               'wired_up_mbps wired_idle_ms wired_loaded_ms wired_timestamp_seconds er605_link_mbps '
               'er605_checked_seconds lan_checked_seconds lan_replies_pct lan_rtt_ms '
               'es208g_port_up es208g_link_mbps es208g_checked_seconds '
               'pi_available_mib pi_free_gib pi_temp_c'.split())
LABELS = {'','WAN1','WAN2','P1','P2','P3','P4','P5','P6','P7','P8','Deco A','Deco B','ES208G'}
LINE = re.compile(r'^(wc_[a-z0-9_]+)(?:\{(wan|port|device)="([^"]+)"\})? ([0-9.eE+\-]+)$')


def parse_metrics(text):
    result=[]
    for line in text.splitlines():
        match=LINE.fullmatch(line)
        if not match or match[1][3:] not in FAMILIES or (match[3] or '') not in LABELS:
            continue
        try:value=float(match[4])
        except ValueError:continue
        if math.isfinite(value) and 0<=value<=1e18:
            result.append(dict(name=match[1],label=match[3] or '',value=value))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    c=json.loads(args.config.read_text())
    if not c['url'].startswith('https://'):raise ValueError('HTTPS required')
    ctx=ssl.create_default_context(cafile=c['certificate'])
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx))
    stop=False
    def finish(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,finish);signal.signal(signal.SIGINT,finish)
    previous=None
    while not stop:
        started=time.monotonic()
        try:
            with opener.open('http://127.0.0.1:9186/metrics',timeout=5) as response:
                body=response.read(65536).decode()
            metrics=parse_metrics(body)
            if not metrics:raise ValueError('No numeric metrics')
            req=urllib.request.Request(c['url'],data=json.dumps({'metrics':metrics}).encode(),
                headers={'Content-Type':'application/json','Authorization':'Bearer '+c['writeToken']})
            with opener.open(req,timeout=8) as response:assert response.status==200
            status='healthy'
        except Exception as error:status='unavailable:'+type(error).__name__
        # Log state changes, not credentials, device inventories or every sample.
        if status!=previous:print(time.strftime('%Y-%m-%dT%H:%M:%S%z'),status,flush=True);previous=status
        if args.once:
            if status!='healthy':raise SystemExit(1)
            return
        time.sleep(max(0,10-(time.monotonic()-started)))


if __name__=='__main__':main()
