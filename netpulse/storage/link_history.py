"""Bounded local link history, independent of desktop polling and dashboard visits."""
from contextlib import closing
from pathlib import Path
import sqlite3


def record(path, sample, router):
    """Return 48 half-hour buckets, oldest first. A gap remains unknown."""
    now = int(sample["checked"])
    cutoff = now - 86400
    db = Path(path).with_name("link-history.sqlite")
    replies = {d["key"]:{"reachable":100,"partial":50,"no_reply":0}.get(d["state"])
               for d in sample["devices"]}
    stamp = router.get("checked_at")
    ports = router.get("ethernet_ports") or []
    fresh = (router.get("ok") and type(stamp) in (int,float)
             and 0 <= now-stamp <= (router.get("links_max_age_seconds") or 600)
             and len(ports)==5)
    with closing(sqlite3.connect(db,timeout=1)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS lan(ts INTEGER PRIMARY KEY, sw INT, a INT, b INT)")
        conn.execute("CREATE TABLE IF NOT EXISTS links(ts INTEGER PRIMARY KEY, p1 INT,p2 INT,p3 INT,p4 INT,p5 INT)")
        conn.execute("INSERT OR REPLACE INTO lan VALUES(?,?,?,?)",
                     (now,replies.get("switch"),replies.get("a"),replies.get("b")))
        if fresh:
            speeds = [p.get("mbps") if p["up"] else 0 for p in ports]
            conn.execute("INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?)",(int(stamp),*speeds))
        result = {"end":now}
        for table, keys in (("lan",("sw","a","b")),("links",("p1","p2","p3","p4","p5"))):
            conn.execute(f"DELETE FROM {table} WHERE ts <= ? OR ts > ?",(cutoff,now))
            cols = ",".join(f"min({k})" for k in keys)
            for k in keys:
                result[k] = [None]*48
            for slot,*values in conn.execute(f"SELECT (?-ts)/1800,{cols} FROM {table} GROUP BY 1",(now,)):
                for key,value in zip(keys,values):
                    result[key][47-slot] = value
        return result
