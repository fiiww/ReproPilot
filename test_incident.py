import unittest
from unittest.mock import patch
from incident import compile_plan, BASE
from live_flow import run,check


class IncidentTests(unittest.TestCase):
    def test_baseline(self):
        plan=compile_plan(BASE)
        self.assertEqual([s["total"] for s in plan],[2,2,2,3])
        self.assertEqual([s["status"] for s in plan],[200,200,409,200])

    def test_reverse_and_conflict(self):
        plan=compile_plan([["live",3,True],["live",4,False],["shop",2,False],["live",3,False]])
        self.assertEqual(plan[-1]["orders"],[("live",3),("shop",2)])
        self.assertEqual([s["total"] for s in plan],[3,3,5,5])
        self.assertEqual(plan[1]["status"],409)

    def test_check_second_channel_identity(self):
        plan=compile_plan([["live",2,False],["shop",2,False],["shop",2,False]])
        ui=dict(batch=1,ref="X",rows=2,boxes=6,minutes=60,receipt=dict(status=200,dropped=False))
        db=dict(pool=3,values=[4,4,60,4,4,1],orders=[[11,"live",2,1],[13,"shop",2,1]])
        self.assertIn("ID",check(3,ui,db,(1,"X",3),11,plan,{"live":11,"shop":12}))

    @patch("live_flow.connect")
    def test_invalid_plans_never_open_database(self,connect):
        for events in [[],BASE*2,[["shop",7,False],["live",2,False]],
                       BASE+[["sql",1,False]],BASE+[["shop",True,False]],
                       BASE+[["live",1,1]],BASE+[["live",1,False,"pay"]]]:
            with self.assertRaises(ValueError):
                run(events)
        connect.assert_not_called()
