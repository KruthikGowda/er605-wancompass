"""Run on the Pi as an unprivileged operator until the integrated bridge is online."""
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
from netpulse.speedtest import trace


def check(item):
    name, src = item
    def web(url, expected):
        cmd = ["curl","--noproxy","*","-4","--interface",src,"--max-time","5","-s",
               "-w","%{http_code}","-o",os.devnull,url]
        return subprocess.run(cmd, capture_output=True, text=True).stdout == expected
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(web, "https://www.google.com/robots.txt", "200"),
                pool.submit(web, "https://www.cloudflare.com/cdn-cgi/trace", "200")]
        ping = subprocess.run(["ping","-4","-n","-I",src,"-c","4","-w","5","1.1.1.1"],
                              capture_output=True,text=True).stdout
        count = sum(job.result() for job in jobs)
    ms = re.search(r"= [0-9.]+/([0-9.]+)/[0-9.]+/([0-9.]+)",ping)
    loss = re.search(r"([0-9.]+)% packet loss",ping)
    return {"name":name, "label":name, "reason": "Two HTTPS downloads passed" if count == 2
            else "Gateway reported network unreachable" if "Net Unreachable" in ping
            else "Partial web access" if count else "No HTTPS response from either provider",
            "eligible": False, "web_passes":count, "web_total":2, "router_online":None,
            "rtt_ms":float(ms[1]) if ms else None, "loss_pct":float(loss[1]) if loss else None,
            "jitter_ms":float(ms[2]) if ms else None}


def identify(item):
    try:
        return trace(item[1], 4)["ip"]
    except Exception:
        return None


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        bind = {"WAN1":sys.argv[1],"WAN2":sys.argv[2]}
        if sys.argv[3] == "verify":
            print(json.dumps(dict(zip(bind, pool.map(identify, bind.items())))))
        else:
            print(json.dumps({"paths":list(pool.map(check, bind.items())), "now":time.time()}))
