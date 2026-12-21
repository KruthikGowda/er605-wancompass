"""Direct, sequential Wi-Fi tests for one owner-configured phone only."""
import json
from pathlib import Path
import secrets
import threading
import time

from netpulse.devices.identity import normalize_mac
from netpulse.router.control import observed_netpulse_route
from netpulse.storage import sqlite

PENDING = "wifi_pair_pending"
RESULT = "wifi_pair_result"
FIRMWARE = "2.4.10 Build 20260916 Rel.63334"
OTHER = {"WAN1": "WAN2", "WAN2": "WAN1"}
ACTIONS = {"WAN1": "prefer_wan1", "WAN2": "prefer_wan2", "AUTO": "auto"}


class Stop(Exception):
    pass


class Pair:
    def __init__(self, phone, actions, mac):
        self.phone, self.actions = phone, actions
        self.mac, self.ip = normalize_mac(mac), phone.host
        if not self.mac or not actions:
            raise ValueError("Missing phone or controller")
        self.store = phone.store
        self.review = None
        self.gate = threading.Lock()
        self.progress = ""
        self.started = 0
        self.deadline = 0

    def state(self):
        result = json.loads(self.store.get(RESULT) or "{}")
        return {"stage": self.progress, "previous": result,
                "recovery": bool(self.store.get(PENDING)) and not self.progress}

    def _identity(self):
        # The TLS peer and Wi-Fi address of the previously reviewed device must still agree.
        self.phone.check_peer()
        matches = [line.split()[3] for line in Path("/proc/net/arp").read_text().splitlines()
                   if len(line.split()) >= 6 and line.split()[0] == self.ip and line.split()[2] == "0x2"]
        if len(matches) != 1 or normalize_mac(matches[0]) != self.mac:
            raise Stop("Phone identity needs review")
        routes = self.actions.routes
        clients = self.actions.router.snap.raw.get("clients") or []
        pairs = [(routes._client_mac(c), routes._client_ip(c)) for c in clients if isinstance(c,dict)]
        if [t for t in pairs if self.mac == t[0] or self.ip == t[1]] != [(self.mac,self.ip)]:
            raise Stop("Phone lease changed")
        if any(self.mac in g["members"] for g in sqlite.device_groups(routes.db_path)):
            raise Stop("Phone is in a managed group")

    def _fresh(self):
        router = self.actions.router
        if not router.refresh_uptime() or not router.refresh_control_status():
            raise Stop("Router refresh failed")
        snap = router.snap
        state = self.actions.routes.state()
        if (snap.hardware_version != "ER605 v2.30" or snap.firmware_version != FIRMWARE
                or not state["enabled"] or state["accepted_firmware_version"] != FIRMWARE):
            raise Stop("Router controls or firmware need review")
        return observed_netpulse_route(snap.raw, self.mac)["route"]

    def _plan(self, actor, target, current):
        plan = self.actions.preview(macs=[self.mac], action=ACTIONS[target], actor=actor,
                                    duration_seconds=0 if target == "AUTO" else 3600)
        if len(plan["members"]) != 1:
            raise Stop("Expected a single phone")
        member = plan["members"][0]
        if (member["mac"],member["ip"],member["current"]) != (self.mac,self.ip,current):
            raise Stop("Phone or routing changed")
        return plan

    def _review(self, actor):
        if self.store.get(PENDING):
            raise Stop("Recovery required")
        if self._fresh() != "AUTO":
            raise Stop("Return the Vivo to automatic routing before testing")
        self._identity()
        saved = self.actions.routes.route_state().get(self.mac, {})
        if saved.get("route","AUTO") != "AUTO" or saved.get("expires_at"):
            raise Stop("Existing phone preference needs review")
        policy = "NP_R_"+self.mac.replace("-","")
        rows = [r for r in self.actions.router.snap.raw["policy_routes"] if r.get("name")==policy]
        if rows and (not str(saved.get("actor","")).startswith("vivo-pair-") or
                     rows[0].get("state")!="off" or rows[0].get("mode")!="Priority"):
            raise Stop("Existing phone rule needs review")
        plans = {w:self._plan(actor,w,"AUTO") for w in OTHER}
        return {w:p["fingerprint"] for w,p in plans.items()}, bool(plans["WAN1"]["reservation_count"])

    def preview(self, address):
        if self.phone.lock.locked():
            return {"error":"Another Vivo test is running."},409
        actor = "vivo-pair-"+secrets.token_hex(8)
        try:
            with self.actions.router.api_lock:
                fingerprints, reserve = self._review(actor)
            token = secrets.token_urlsafe(24)
            with self.gate:
                self.review = (token, address, time.monotonic()+120, actor, fingerprints)
            return {"token":token,"ip":self.ip,"mac":self.mac,"reserve":reserve},200
        except Stop as exc:
            return {"error":str(exc)},409
        except Exception:
            return {"error":"Could not verify the phone, router or current rules."},409

    def launch(self, address, body):
        with self.gate:
            r = self.review
            if (not r or r[0]!=body.get("token") or r[1]!=address or r[2]<time.monotonic()
                    or body.get("confirmed") is not True):
                return {"error":"Review the phone again before starting."},409
            self.review = None
        return self.begin(r[3],r[4])

    def scheduled(self):
        # The schedule is opt-in in the protected configuration. Never provision a new
        # reservation autonomously, even if the reviewed phone changes its address.
        if self.phone.lock.locked() or self.store.get("wifi_pair_validated") != self.mac+"@"+self.ip:
            return
        actor = "vivo-pair-"+secrets.token_hex(8)
        with self.actions.router.api_lock:
            plans, reserve = self._review(actor)
        if not reserve:
            self.begin(actor,plans)

    def begin(self, actor, fingerprints):
        if not self.phone.lock.acquire(blocking=False):
            return {"error":"Another test is running."},409
        self.started = int(time.time())
        self.progress = "Checking the Vivo"
        try:
            threading.Thread(target=self._run,args=(actor,fingerprints),daemon=True,name="vivo-pair").start()
        except Exception:
            self.progress = ""
            self.phone.lock.release()
            raise
        return {"started":True},202

    def _one(self):
        data = self.phone.bridge.data()
        sample,status = self.phone.once(data)
        if status!=200:
            raise Stop(sample["error"])
        return sample["wan"]

    def _switch(self, actor, expected, target):
        with self.actions.router.api_lock:
            if self._fresh()!="AUTO":
                raise Stop("The original route changed")
            self._identity()
            if self.actions.routes.route_state().get(self.mac,{}).get("route","AUTO")!="AUTO":
                raise Stop("A different route was saved")
            plan = self._plan(actor,target,"AUTO")
            if plan["fingerprint"] != expected:
                raise Stop("The reviewed settings changed")
            self.deadline = time.monotonic()+120
            self.store.set(PENDING,json.dumps(dict(actor=actor,mac=self.mac,ip=self.ip,target=target)))
            result = self.actions.apply(plan["token"],actor)
            if not result["applied"] or self._fresh()!=target:
                raise Stop("Could not verify phone preference")

    def restore(self):
        with self.actions.router.api_lock:
            saved = self.store.get(PENDING)
            if not saved:
                return
            record = json.loads(saved)
            if (record["ip"],record["mac"]) != (self.ip,self.mac) or record["target"] not in OTHER:
                raise Stop("Review recovery identity")
            current = self._fresh()
            actor = record["actor"]
            state = self.actions.routes.route_state().get(self.mac,{})
            if current!="AUTO":
                if current!=record["target"] or state.get("actor")!=actor or state.get("route")!=current:
                    raise Stop("Review unexpected phone preference")
                plan = self._plan(actor,"AUTO",current)
                if plan["reservation_count"]:
                    raise Stop("Missing phone reservation")
                self.actions.apply(plan["token"],actor)
                current = self._fresh()
            if current!="AUTO" or self.actions.routes.route_state().get(self.mac,{}).get("route","AUTO")!="AUTO":
                raise Stop("Automatic route not verified")
            self.store.set(PENDING,"")
            self.deadline = 0

    def _run(self, actor, fingerprints):
        reason, success = "Could not complete both tests",False
        try:
            if self.store.get(PENDING):
                raise Stop("Recovery required")
            self.progress = "Testing the current connection"
            first = self._one()
            if first not in OTHER:
                raise Stop("Could not identify the first connection")
            target = OTHER[first]
            self.progress = "First result verified · waiting one minute for the Vivo"
            time.sleep(61)
            if time.time()-self.started>155:
                raise Stop("Test window expired")
            self.progress = "Switching only the Vivo"
            self._switch(actor, fingerprints[target], target)
            time.sleep(4)
            self.progress = "Testing the second connection"
            if self._one()!=target:
                raise Stop("The second connection was not verified")
            success = True
            reason = "Both verified · automatic routing restored"
        except Stop as exc:
            reason = str(exc)
        except Exception:
            reason = "Router or phone verification failed"
        finally:
            self.progress = "Restoring automatic routing"
            try:
                self.restore()
            except Exception:
                success,reason = False,"Recovery pending · check the Vivo route"
            try:
                self.store.set(RESULT,json.dumps({"at":int(time.time()),"ok":success,"message":reason}))
                if success:
                    self.store.set("wifi_pair_validated",self.mac+"@"+self.ip)
            finally:
                self.progress = ""
                self.phone.lock.release()

    def monitor(self):
        # The journal survives service restarts. A timed router preference also has normal expiry.
        while True:
            time.sleep(10)
            try:
                if self.store.get(PENDING) and time.monotonic()>=self.deadline:
                    self.restore()
                    self.store.set(RESULT,json.dumps({"at":int(time.time()),"ok":False,
                                                      "message":"Interrupted test · automatic routing restored"}))
            except Exception:
                time.sleep(50)
