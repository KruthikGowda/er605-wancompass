"""Short, verified, bounded IPv4 transfers on the wired NIC. No router configuration."""
import concurrent.futures as futures
import http.client
import ipaddress
import socket
import ssl
import statistics
import threading
import time

HOST = "speed.cloudflare.com"
PAYLOAD_MB = 640
STREAMS = 4


def identify(conn):
    conn.request("GET", "/cdn-cgi/trace", headers={"Cache-Control": "no-cache"})
    res = conn.getresponse()
    body = res.read(32768)
    if res.status != 200 or not res.isclosed() or not conn.sock:
        raise OSError("trace failed")
    data = dict(x.split("=", 1) for x in body.decode().splitlines() if "=" in x)
    return str(ipaddress.IPv4Address(data["ip"]))


def connect(source, context):
    conn = http.client.HTTPSConnection(HOST, timeout=8, context=context, source_address=(source, 0))
    def ipv4(address, timeout, source_address):
        for row in socket.getaddrinfo(*address, family=socket.AF_INET, type=socket.SOCK_STREAM):
            try:
                return socket.create_connection(row[4], timeout, source_address)
            except OSError:
                continue
        raise OSError("No IPv4 path")
    conn._create_connection = ipv4
    try:
        return conn, identify(conn)
    except Exception:
        conn.close()
        raise


def open_flows(source, expected):
    context = ssl.create_default_context()
    selected = []
    # Sample only existing routes. No network adapter, reservation or policy changes.
    try:
        with futures.ThreadPoolExecutor(6) as pool:
            for _ in range(4):
                jobs = [pool.submit(connect, source, context) for i in range(6)]
                for job in jobs:
                    try:
                        conn, address = job.result()
                    except (OSError, ValueError, KeyError, http.client.HTTPException):
                        continue
                    if address == expected and len(selected) < STREAMS + 1:
                        selected.append(conn)
                    else:
                        conn.close()
                if len(selected) == STREAMS + 1:
                    return selected
        raise OSError("Insufficient matching wired flows")
    except BaseException:
        for conn in selected:
            conn.close()
        raise


def transfer(conns, expected, name):
    start = time.monotonic()
    sockets = [c.sock for c in conns]
    sample = conns[-1]

    def check(c, original):
        if original is None or c.sock is not original or identify(c) != expected or c.sock is not original:
            raise OSError("Changed route or connection")

    def rtt():
        then = time.perf_counter()
        check(sample, sockets[-1])
        return (time.perf_counter() - then) * 1000

    idle = statistics.median(rtt() for _ in range(3))
    loaded = []
    out = {"wan": name, "idle_ms": idle}
    for down in (True, False):
        barrier = threading.Barrier(STREAMS, timeout=10)
        block = bytes(4000000) if not down else None

        def run(index):
            conn = conns[index]
            try:
                check(conn, sockets[index])
                barrier.wait()
                began = time.perf_counter()
                for _ in range(12 if down else 16):
                    if time.monotonic()-start > 85 or conn.sock is not sockets[index]:
                        raise OSError("Connection expired")
                    if down:
                        conn.request("GET", "/__down?bytes=8000000", headers={"Cache-Control":"no-cache"})
                    else:
                        conn.request("POST", "/__up", block, {"Content-Type":"application/octet-stream"})
                    res = conn.getresponse()
                    if res.status != 200:
                        raise OSError("Transfer rejected")
                    body = res.read(8000001 if down else 65536)
                    if not res.isclosed() or (down and len(body) != 8000000):
                        raise OSError("Incomplete transfer")
                ended = time.perf_counter()
                check(conn, sockets[index])
                return began, ended
            except BaseException:
                barrier.abort()
                raise

        with futures.ThreadPoolExecutor(STREAMS) as pool:
            jobs = [pool.submit(run, i) for i in range(STREAMS)]
            while futures.wait(jobs, timeout=.25).not_done:
                if down and barrier.n_waiting == 0:
                    loaded.append(rtt())
            times = [job.result() for job in jobs]
        seconds = max(t[1] for t in times) - min(t[0] for t in times)
        direction = "down" if down else "up"
        size = 384000000 if down else 256000000
        out["bytes_"+direction] = size
        out[direction+"_mbps"] = size*8/seconds/1e6
        if not 0 < out[direction+"_mbps"] <= 1100:
            raise OSError("Invalid speed")
    out.update(ts=int(time.time()), verified=True, loaded_ms=statistics.median(loaded) if loaded else None)
    return out
