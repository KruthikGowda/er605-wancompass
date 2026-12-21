import json
import threading
import unittest
from unittest.mock import Mock, patch
from netpulse.web.phone_pair import Pair, PENDING, RESULT, Stop

MAC = "02-00-00-00-00-01"


class PhonePairTests(unittest.TestCase):
    def setUp(self):
        self.kv = {}
        phone = Mock(host="192.0.2.4")
        phone.store.get.side_effect = self.kv.get
        phone.store.set.side_effect = self.kv.__setitem__
        phone.lock = threading.Lock()
        actions = Mock()
        actions.router.api_lock = threading.RLock()
        actions.routes.route_state.return_value = {}
        self.p = Pair(phone, actions, MAC)
        self.p._identity = Mock()
        self.p._fresh = Mock(side_effect=self.read)
        self.target = "AUTO"
        self.p.actions.preview.side_effect = self.preview
        self.p.actions.apply.side_effect = self.apply
        self.moves = []

    def read(self):
        return self.target

    def preview(self, **kwargs):
        return {"members":[dict(mac=MAC,ip=self.p.ip,current=self.target)],"reservation_count":0,
                "token":kwargs["action"],"fingerprint":kwargs["action"]}

    def apply(self, token, actor):
        self.assertTrue(self.kv.get(PENDING))
        self.target = {"auto":"AUTO","prefer_wan1":"WAN1","prefer_wan2":"WAN2"}[token]
        self.moves.append(self.target)
        self.p.actions.routes.route_state.return_value = {MAC:dict(actor=actor,route=self.target)}
        return {"applied":True}

    def run_pair(self, outcomes):
        self.p._one = Mock(side_effect=outcomes)
        with patch("netpulse.web.phone_pair.time.sleep"),patch("netpulse.web.phone_pair.threading.Thread") as thread:
            self.p.begin("vivo-pair-synthetic",{"WAN1":"prefer_wan1","WAN2":"prefer_wan2"})
            kw=thread.call_args.kwargs
            kw["target"](*kw["args"])
        self.assertFalse(self.p.phone.lock.locked())
        return json.loads(self.kv[RESULT])

    def test_direct_pair_both_directions(self):
        for first,second in (("WAN1","WAN2"),("WAN2","WAN1")):
            self.moves.clear()
            self.assertTrue(self.run_pair([first,second])["ok"])
            self.assertEqual(self.moves,[second,"AUTO"])
            self.assertFalse(self.kv[PENDING])

    def test_ambiguous_first_path_or_identity_does_not_write(self):
        self.assertFalse(self.run_pair(["unverified"])["ok"])
        self.p._identity.side_effect = Stop("Phone moved")
        self.assertFalse(self.run_pair(["WAN1"])["ok"])
        self.assertEqual(self.moves,[])

    def test_abort_and_wrong_second_restore(self):
        for last in (OSError(), "WAN1","unverified"):
            self.moves.clear()
            self.assertFalse(self.run_pair(["WAN1",last])["ok"])
            self.assertEqual(self.moves,["WAN2","AUTO"])
            self.assertFalse(self.kv[PENDING])

    def test_recovery_after_restart_and_guard_against_external_edit(self):
        self.p._switch("vivo-pair-synthetic","prefer_wan2","WAN2")
        self.p.actions.routes.route_state.return_value[MAC]["actor"]="external"
        with self.assertRaises(Stop):
            self.p.restore()
        self.assertTrue(self.kv[PENDING])
        self.p.actions.routes.route_state.return_value[MAC]["actor"]="vivo-pair-synthetic"
        other=Pair(self.p.phone,self.p.actions,MAC)
        other._fresh=self.read
        other.restore()
        self.assertFalse(self.kv[PENDING])
        self.assertEqual(self.moves,["WAN2","AUTO"])

    def test_review_locked_to_peer_token_and_confirmation(self):
        self.p._review=Mock(return_value=({},False))
        self.p.begin=Mock(return_value=({},202))
        preview,status=self.p.preview("tablet")
        self.assertEqual(status,200)
        body={"token":preview["token"],"confirmed":True}
        self.assertEqual(self.p.launch("other",body)[1],409)
        self.assertEqual(self.p.launch("tablet",dict(body,confirmed=False))[1],409)
        self.assertEqual(self.p.launch("tablet",body)[1],202)
        self.assertEqual(self.p.launch("tablet",body)[1],409)

    def test_schedule_requires_validated_identity_and_reservation(self):
        self.p.begin=Mock()
        self.p._review=Mock(return_value=({},True))
        self.p.scheduled()
        self.p._review.assert_not_called()
        self.kv["wifi_pair_validated"]=MAC+"@"+self.p.ip
        self.p.scheduled()
        self.p.begin.assert_not_called()
        self.p._review.return_value=({},False)
        self.p.scheduled()
        self.p.begin.assert_called_once()
