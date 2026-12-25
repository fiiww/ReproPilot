import unittest
from live_flow import check
from lookup import decide


class Acceptance(unittest.TestCase):
    def test_same_id_wrong_resource(self):
        ui=dict(batch=15,ref="A",rows=1,boxes=8,minutes=90,receipt=dict(status=200,dropped=False))
        db=dict(pool=10,values=[2,2,30,2,2,1],orders=[[31,"shop",2,1]])
        verify=lambda:check(2,ui,db,(15,"A",10),31)
        self.assertEqual(verify(),"")
        for i in range(6):
            db["values"][i]+=1
            self.assertTrue(verify())
            db["values"][i]-=1
        db["orders"][0][0]=32
        self.assertTrue(verify())
        db["orders"][0][0]=31
        ui["minutes"]=60
        self.assertTrue(verify())

    def test_uncertain_or_conflict(self):
        self.assertIn("不自动补发",decide([],15,2))
        row=(31,15,2,"EXPIRED")
        self.assertIn("冲突",decide([row],16,2))
        self.assertIn("冲突",decide([row],15,3))
        self.assertIn("EXPIRED",decide([row],15,2))
        self.assertIn("暂停",decide([row,row],15,2))
