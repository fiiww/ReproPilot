import unittest
from unittest.mock import patch
import investigation as inv
from order_tools import Stock


class Fake:
    label="模拟"
    rows=[(38,"shop",2,19,"EXPIRED")]
    record=Stock(2,2,2,2,10,5,5)
    def orders(self,*_): return self.rows
    def stock(self,*_): return self.record
    def movement(self,*_): return 2,2


class TestInvestigation(unittest.TestCase):
    def setUp(self):
        self.c=inv.update({},inv.EXAMPLES[0])[0]
        self.t=Fake()

    def test_followup(self):
        context={}
        for msg in ["查库存","19团","RP9ac80beb","网店","两件"]:
            context,q=inv.update(context,msg)
        self.assertIsNone(q)
        self.assertEqual(context["qty"],2)
        self.assertIn("stock",context)
        with self.assertRaises(ValueError): inv.update(context,"改为20团")

    def test_ambiguous(self):
        for text in ["1件或2件","直播还是网店","第1团和第2团","1.5件","-2件"]:
            with self.assertRaises(ValueError): inv.extract(text)

    def test_auto_check_expired(self):
        r=inv.investigate(self.t,self.c)
        self.assertEqual(len(r["actions"]),3)
        self.assertIn("已过期",inv.render(r))
        self.assertIn("净占 0",inv.render(r))
        self.assertEqual(len(r["issues"]),2)

    def test_pool(self):
        self.t.record=Stock(2,3,3,2,10,4,6)
        r=inv.investigate(self.t,self.c)
        self.assertIn("共享池占用异常",inv.render(r))
        self.assertIn("流水不一致",inv.render(r))

    def test_missing(self):
        self.t.rows=[]
        self.assertIn("没有查到",inv.render(inv.investigate(self.t,self.c)))
        self.t.rows=[(38,"shop",2,22,"PAID")]
        self.assertIn("核对归属",inv.render(inv.investigate(self.t,self.c)))

    def test_demo(self):
        c,q=inv.update({},inv.EXAMPLES[1])
        self.assertIn("直播",q)
        r=inv.run(inv.update(c,"直播")[0])
        self.assertFalse(r["issues"])
        self.assertIn("其他渠道",inv.render(r))
        self.assertIn("页面与接口",inv.render(inv.run(inv.update({},inv.EXAMPLES[2])[0])))

    @patch("model_client.ask")
    def test_draft(self,ask):
        ask.return_value=({"ref":"XYZ","channel":"网店","batch":19,"qty":2,"stock":True},12)
        draft,tokens=inv.propose("XYZ")
        self.assertEqual(inv.extract(draft)["ref"],"XYZ")
        for bad in [{"ref":"abc"},{"qty":True},{"action":"write"},{"stock":"是"}]:
            ask.return_value=bad,5
            with self.assertRaises(ValueError): inv.propose("XYZ")

    def test_router(self):
        r=inv.preflight(inv.extract(inv.EXAMPLES[0]))
        def ask(prompt,data):
            self.assertNotIn(r["case"]["ref"],str(data))
            self.assertIn("check_stock",data["allowed"])
            return {"action":"check_stock"},100
        updated=inv.followup(r,False,ask)
        self.assertIsNotNone(updated["stock"])
        self.assertTrue(updated["issues"])
        for action in ["approve","write","check_stock"]:
            with self.assertRaises(ValueError):
                inv.followup(updated,False,lambda *_:({"action":action},5))
