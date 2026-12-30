"""A synthetic expired order still has net reservations. No live database reads."""
from contextlib import nullcontext
import unittest
import investigation as inv
import order_loop
from order_tools import Stock
import review_queue

CASE=dict(batch=10,ref="TEST-PRIVATE",channel="网店",qty=2)


class Expired:
    label="合成过期订单"
    def orders(self,batch,ref): return [(12,"shop",2,batch,"EXPIRED")]
    def movement(self,batch,oid): return 2,0
    def booking(self,batch,oid): return 2
    def stock(self,batch): return Stock(2,2,2,1,10,2,2)


def simulate(ask=None,opener=lambda _:nullcontext(Expired())):
    source,obs,steps,calls,count=order_loop.gather(CASE,True,ask,open_tools=opener)
    return inv.judge(source,CASE,obs,steps,calls,count)


class MultiStep(unittest.TestCase):
    def test_second_choice(self):
        def ask(prompt,flags):
            self.assertNotIn(CASE["ref"],str(flags))
            if "movement" in flags["completed"]:
                self.assertTrue(flags["net_held"])
                self.assertIn("booking",flags["allowed"])
                return {"action":"booking"},1
            return {"action":"movement"},1
        result=simulate(ask)
        self.assertEqual(result["trace"]["revalidated"],3)
        self.assertEqual([s["tool"] for s in result["trace"]["steps"]],["orders","movement","booking","stock"])
        self.assertEqual(review_queue.signature(result),review_queue.signature(simulate()))
        self.assertIn("终止订单仍有净流水",inv.render(result))

    def test_invalid_or_unknown(self):
        def timeout(*args): raise TimeoutError()
        for action in (timeout,lambda *_:({"action":"delete"},3),lambda *_:({"action":"movement","id":7},1)):
            r=simulate(action)
            self.assertEqual(len(r["trace"]["calls"]),1)
            self.assertEqual(r["trace"]["steps"][1]["origin"],"fallback")
            self.assertEqual(review_queue.signature(r),review_queue.signature(simulate()))

    def test_data_changed(self):
        class Changed(Expired):
            def orders(self,*_): return []
        snapshots=iter([Expired(),Changed()])
        with self.assertRaises(order_loop.EvidenceChanged):
            simulate(lambda *_:({"action":"movement"},2),lambda _:nullcontext(next(snapshots)))

    def test_ambiguous_order(self):
        class Multiple(Expired):
            def orders(self,*args): return super().orders(*args)*2
        r=simulate(self.fail,lambda _:nullcontext(Multiple()))
        self.assertEqual(r["actions"],["查询订单"])
        self.assertTrue(r["issues"])

    def test_forced(self):
        c=inv.extract("第19团网店单号 RP9ac80beb 2件，导入超时")
        r=inv.run(c,ask=self.fail)
        self.assertEqual([s["tool"] for s in r["trace"]["steps"]],["orders","receipts","stock"])
        self.assertEqual(r["trace"]["calls"],[])

    def test_preview(self):
        with self.assertRaises(ValueError):
            review_queue.create(inv.preflight(inv.extract(inv.EXAMPLES[0])),False)
