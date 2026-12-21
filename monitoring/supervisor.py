"""Start the desktop monitor at sign-in and recover a failed or hung child."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def publish(**values):
    p=ROOT/"supervisor.json"
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"time":int(time.time()),**values}),encoding="utf-8")
    os.replace(tmp,p)


def supervise():
    while True:
        launched=time.time()
        child=subprocess.Popen([sys.executable,str(ROOT/"agent.py")],cwd=ROOT,
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            while child.poll() is None:
                publish(state="running",worker=child.pid)
                try:
                    heartbeat=json.loads((ROOT/"heartbeat.json").read_text())
                    stamp=max(launched,heartbeat.get("time",0))
                except (OSError,ValueError,TypeError):
                    stamp=launched
                if time.time()-stamp>600:
                    child.terminate()
                    child.wait(timeout=10)
                    break
                time.sleep(10)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)
        publish(state="restarting",exit_code=child.returncode)
        time.sleep(20)


if __name__=="__main__":
    import msvcrt
    with (ROOT/"supervisor.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            sys.exit(0)
        supervise()
