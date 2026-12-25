import unittest
from unittest.mock import patch
from planner import GOAL,design,validate,recover
from live_flow import run

GOOD=[["shop",2,False],["shop",2,False],["shop",3,False]]


class Planning(unittest.TestCase):
    def test_missing_risk(self):
        with self.assertRaises(ValueError): validate(GOAL,GOOD[:2])
        with self.assertRaises(ValueError): validate("退款和重复支付",GOOD)
        with self.assertRaises(ValueError): validate("跨渠道",GOOD)

    @patch("planner.ask",side_effect=[({"events":GOOD[:2]},50),({"events":GOOD},60)])
    def test_correct_plan(self,ask):
        result=design(GOAL)
        self.assertEqual(result["tokens"],110)
        self.assertEqual(result["covered"],["改量","重复"])

    @patch("live_flow.connect")
    def test_changed(self,connect):
        with self.assertRaises(ValueError):
            run(GOOD,proposal=dict(events=GOOD[:2],goal=GOAL,tokens=10))
        connect.assert_not_called()

    def simulate(self,actions,matched=True):
        seq=iter(actions)
        def choose(prompt,data):
            return {"tool":next(seq)},40
        self.log=[]
        return recover({},dict(ledger=lambda:matched,refresh=lambda:True),self.log,choose)

    def test_order(self):
        self.assertTrue(self.simulate(["refresh","ledger"]))
        self.assertTrue(self.simulate(["ledger","refresh"]))

    def test_fail_closed(self):
        self.assertFalse(self.simulate(["ledger"],False))
        self.assertEqual(len(self.log),1)
        self.assertFalse(self.simulate(["stop"]))
        with self.assertRaises(ValueError): self.simulate(["refresh","refresh"])
        with self.assertRaises(ValueError): self.simulate(["submit"])
